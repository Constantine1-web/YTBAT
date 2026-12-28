"""Verification tests for YTBAT 3.2 Vox-Style Investigative Animation & Zero Blank / Zero Lazy-Text Scenes."""

from pathlib import Path
import shutil
import subprocess
import tempfile
from types import SimpleNamespace

from app.providers.free_media import build_escalating_queries, extract_visual_keywords, render_editorial_card_png
from app.providers.mocks import build_minimal_png
from app.workers.editing_worker import (
    EditingWorker,
    _find_bold_font,
    build_vox_callout_filter,
    build_vox_paper_cutout_command,
    resolve_scene_sfx_cue,
)
from app.workers.niche_blueprint import NicheBlueprintAnalyzer
from app.workers.visual_director import is_vox_channel, is_voxel_channel


def test_vox_vs_voxel_detection_zero_collision():
    """'vox animation' routes to vox_editorial (is_vox=True, is_voxel=False) while 'voxel' stays voxel_3d."""
    analyzer = NicheBlueprintAnalyzer(use_mock=True)

    vox_bp = analyzer.analyze("Vox animation investigative explainers")
    assert vox_bp["archetype"] == "vox_editorial"
    assert vox_bp["visual_style"]["is_vox"] is True
    assert vox_bp["visual_style"]["is_voxel"] is False
    assert vox_bp["visual_style"]["progress_bar_hex"] == "#FACC15"
    assert vox_bp["audio_and_sfx"]["sfx_palette"] == "vox_editorial"

    voxel_bp = analyzer.analyze("3D voxel medieval battles")
    assert voxel_bp["archetype"] == "voxel_3d"
    assert voxel_bp["visual_style"]["is_voxel"] is True
    assert voxel_bp["visual_style"]["is_vox"] is False

    ch_vox = SimpleNamespace(
        niche="Vox-style borders & maps",
        visual_style_guide="Archival photo cutouts",
        editorial_direction="Visual journalism",
    )
    assert is_vox_channel(ch_vox) is True
    assert is_voxel_channel(ch_vox) is False

    ch_voxel = SimpleNamespace(
        niche="3D voxel block stories",
        visual_style_guide="Isometric blocks",
        editorial_direction="Dioramas",
    )
    assert is_vox_channel(ch_voxel) is False
    assert is_voxel_channel(ch_voxel) is True


def test_keyword_stripping_and_escalating_queries():
    """Style jargon is stripped so stock/archive APIs only search concrete subjects, escalating to evergreen anchors."""
    kw = extract_visual_keywords(
        "Vox-style animated infographic cutout collage with yellow highlighter showing Panama Canal locks"
    )
    for banned in ("vox", "animated", "infographic", "cutout", "collage", "yellow", "highlighter"):
        assert banned not in kw.lower()
    assert "panama" in kw.lower() or "canal" in kw.lower()

    queries = build_escalating_queries(
        prompt="Vox investigative explainer showing Panama Canal locks",
        narration_segment="Every ship lifting through Gatun Lake relies on gravity alone.",
        fallback_topic="How the Panama Canal Works",
        entity_queries=["Gatun Lake", "Panama Railroad"],
        scene_index=1,
    )
    assert len(queries) >= 5
    # Includes concrete topic/entity and evergreen visual anchor at tail
    assert any("panama" in q.lower() or "gatun" in q.lower() for q in queries[:4])
    assert queries[-1] != queries[0]


def test_vox_sfx_palette_and_real_ffmpeg_paper_cutout_render(db_session, test_settings):
    """Vox SFX cues select shutter/chime/whoosh and real FFmpeg renders a valid 1080x1920 Vox paper cutout clip."""
    sc_with_text = SimpleNamespace(
        visual_type="animated_map",
        transition="slide_left",
        generation_prompt="Panama Canal map",
        visual_description="Archival map",
        on_screen_text="1914 OPENING",
    )
    sc_plain = SimpleNamespace(
        visual_type="licensed_stock",
        transition="wipe_left",
        generation_prompt="Container ship",
        visual_description="Ship crossing",
        on_screen_text="",
    )
    assert resolve_scene_sfx_cue(sc_with_text, 0, sfx_palette="vox_editorial") == "chime"
    assert resolve_scene_sfx_cue(sc_with_text, 1, sfx_palette="vox_editorial") == "shutter"
    assert resolve_scene_sfx_cue(sc_plain, 0, sfx_palette="vox_editorial") == "shutter"
    assert resolve_scene_sfx_cue(sc_plain, 1, sfx_palette="vox_editorial") == "whoosh"

    font_file = _find_bold_font()
    if font_file:
        vf = build_vox_callout_filter("1914 OPENING", font_file)
        assert "#FACC15" in vf
        assert "1914 OPENING" in vf

    ffmpeg_bin = test_settings.ffmpeg_bin
    if shutil.which(ffmpeg_bin) is None:
        return

    with tempfile.TemporaryDirectory(prefix="ytbat_vox_test_") as tmp:
        src_img = Path(tmp) / "archival.png"
        src_img.write_bytes(build_minimal_png(1080, 1080))
        out_mp4 = Path(tmp) / "vox_cutout.mp4"

        cmd = build_vox_paper_cutout_command(
            ffmpeg_bin=ffmpeg_bin,
            src_path=src_img,
            clip_out=out_mp4,
            dur=1.5,
            frames=45,
            preset="zoom_in",
            zoom_intensity=0.13,
            headline="1914 OPENING",
            font_file=font_file,
            warm_paper=True,
        )
        subprocess.run(cmd, check=True, capture_output=True, text=True)
        assert out_mp4.exists() and out_mp4.stat().st_size > 2048

        probe = EditingWorker(db_session, test_settings).probe_media(out_mp4)
        v_stream = next(s for s in probe["streams"] if s["codec_type"] == "video")
        assert int(v_stream["width"]) == 1080
        assert int(v_stream["height"]) == 1920
        assert v_stream["codec_name"] == "h264"


def test_drawtext_handles_apostrophes_and_punctuation_without_ffmpeg_crash(db_session, test_settings):
    """Titles like 'Rome's 100% Secret: 1914's Key, Explained' must never trigger FFmpeg exit 234."""
    ffmpeg_bin = test_settings.ffmpeg_bin
    if shutil.which(ffmpeg_bin) is None:
        return

    tricky = "Rome's 100% Secret: 1914's Key, Explained"
    card_bytes = render_editorial_card_png(
        ffmpeg_bin=ffmpeg_bin,
        headline=tricky,
        subtitle="CIA's 1953 File: Monument's Design",
        palette_idx=0,
    )
    assert len(card_bytes) > 2048

    font_file = _find_bold_font()
    with tempfile.TemporaryDirectory(prefix="ytbat_esc_test_") as tmp:
        src_img = Path(tmp) / "src.png"
        src_img.write_bytes(build_minimal_png(1080, 1080))
        out_mp4 = Path(tmp) / "vox_tricky.mp4"
        cmd = build_vox_paper_cutout_command(
            ffmpeg_bin=ffmpeg_bin,
            src_path=src_img,
            clip_out=out_mp4,
            dur=1.2,
            frames=36,
            preset="zoom_in",
            zoom_intensity=0.12,
            headline=tricky,
            font_file=font_file,
            warm_paper=False,
        )
        subprocess.run(cmd, check=True, capture_output=True, text=True)
        assert out_mp4.exists() and out_mp4.stat().st_size > 2048
