"""Focused zero-cost tests for Step 1 AI video generation sharpening fixes."""

from pathlib import Path
import threading
from unittest.mock import patch

from sqlalchemy.exc import OperationalError

from app.providers.original_visuals import (
    ANIMATED_SVG_DIRECTOR_SYSTEM,
    build_procedural_vox_svg,
    resolve_locked_palette_theme,
)
from app.workers.editing_worker import pick_safe_thumbnail_timestamps
from app.workers.research_worker import filter_relevant_sources
from app.workers.scriptwriter import compute_script_word_budget
from app.workers.visual_matcher import detect_visual_rubric, evaluate_clip_narration_alignment


def test_thumbnail_timestamps_avoid_xfade_cuts():
    # Simulate 66.3s video where fixed 20% (13.26s) lands dead-center on a cut at 13.10s (xfade 0.30s)
    picks = pick_safe_thumbnail_timestamps(
        duration_val=66.3,
        cut_offsets=[6.6, 13.1, 20.0, 33.15, 49.7, 58.0],
        xfade_duration_sec=0.30,
        guard_pad_sec=0.55,
    )
    assert len(picks) == 3
    for label, ts in picks:
        for cut in (6.6, 13.1, 20.0, 33.15, 49.7, 58.0):
            assert not (cut - 0.55 <= ts <= cut + 0.30 + 0.55), (
                f"{label} timestamp {ts} landed inside xfade window around {cut}"
            )


def test_locked_palette_theme_never_alternates_across_scenes():
    pal = {"bg": "#EFECE4", "bg_alt": "#13161E", "ink": "#18181B", "ink_alt": "#F3F1F8", "accent": "#FACC15"}
    theme0, bg0, *_ = resolve_locked_palette_theme(pal, style_notes="dark investigative Vox")
    assert theme0 == "dark"
    assert bg0 == "#13161E"

    light_theme, light_bg, *_ = resolve_locked_palette_theme(pal, style_notes="warm paper collage")
    assert light_theme == "light"
    assert light_bg == "#EFECE4"

    # Procedural SVG must keep exact same backdrop across even and odd scene indices
    svg_even = build_procedural_vox_svg(visual_type="data_viz", scene_index=0, narration_segment="Test one", palette_colors={"bg": "#13161E", "accent": "#FACC15"})
    svg_odd = build_procedural_vox_svg(visual_type="data_viz", scene_index=1, narration_segment="Test two", palette_colors={"bg": "#13161E", "accent": "#FACC15"})
    assert 'fill="#13161E"' in svg_even
    assert 'fill="#13161E"' in svg_odd

    # System prompt explicitly forbids invented stats and overlapping rules
    assert "NEVER invent unverified statistics" in ANIMATED_SVG_DIRECTOR_SYSTEM
    assert "NEVER draw horizontal divider lines" in ANIMATED_SVG_DIRECTOR_SYSTEM


def test_research_filter_drops_tangential_distractors():
    raw = [
        {"title": "Ship camouflage", "summary": "Naval dazzle patterns confuse submarines.", "credibility_score": 78.0},
        {"title": "Dazzle camouflage", "summary": "World War I warship stripe patterns.", "credibility_score": 78.0},
        {"title": "Viking ship", "summary": "Clinker-built wooden vessels.", "credibility_score": 78.0},
        {"title": "Anti-fouling paint", "summary": "Red copper oxide paint applied underneath ship hulls stops barnacles.", "credibility_score": 78.0},
    ]
    kept = filter_relevant_sources("Why ship hulls are painted red underneath", raw, limit=4)
    titles = [s["title"] for s in kept]
    assert titles[0] == "Anti-fouling paint"
    assert "Viking ship" not in titles
    assert "Dazzle camouflage" not in titles


def test_script_word_budget_calibrated_for_kokoro():
    lo, target, hi = compute_script_word_budget(40)
    assert 75 <= target <= 92
    assert hi <= 98  # Prevents 143-word 66s overruns on a 40s Short!
    assert lo < target < hi


def test_visual_matcher_niche_rubric_and_mock_fields():
    rubric = detect_visual_rubric("Vox-style investigative animation", "Clean annotated diagrams")
    assert rubric["key"] == "vox_editorial"
    assert "domino" in rubric["guidance"].lower()

    res = evaluate_clip_narration_alignment(
        image_bytes=b"fake",
        narration_segment="Copper oxide paint stops barnacles.",
        provider_name="gemini_vox_svg",
        channel_niche="Vox-style investigative animation",
        expected_palette_theme="dark",
        use_mock=True,
    )
    assert res["niche_rubric"] == "vox_editorial"
    assert res["style_consistent"] is True
    assert res["visual_defects"] == []

    fb = evaluate_clip_narration_alignment(
        image_bytes=None,
        narration_segment="Copper oxide paint stops barnacles.",
        provider_name="ffmpeg_editorial",
        channel_niche="3D Voxel Studio",
    )
    assert fb["aligned"] is False
    assert fb["style_consistent"] is False
    assert "fallback_text_card" in fb["visual_defects"]


def test_worker_loop_survives_transient_operational_error():
    from app.queue import runner

    stop = threading.Event()
    calls = {"claim": 0}

    class _FakeDB:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    class _FakeQueue:
        def __init__(self, _db):
            pass

        def recover_abandoned(self):
            return 0

        def claim_next(self, *_args, **_kwargs):
            calls["claim"] += 1
            if calls["claim"] == 1:
                raise OperationalError("SELECT 1", {}, Exception("SSL error: unexpected eof while reading"))
            stop.set()
            return None

    with (
        patch.object(runner, "init_db_for_dev"),
        patch.object(runner, "get_session_factory", return_value=lambda: _FakeDB()),
        patch.object(runner, "PostgresJobQueue", _FakeQueue),
        patch.object(runner.time, "sleep"),
    ):
        runner.run_worker_loop(stop_event=stop)

    assert calls["claim"] == 2
