"""Verification tests for YTBAT 3.1 Real-Time Progress Bar / ETA & Niche Blueprint Analyzer."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from app.core.state_machine import ProductionState
from app.db.models import ChannelProfile, Production, ProductionScene, Storyboard
from app.workers.editing_worker import build_ken_burns_filter, resolve_scene_sfx_cue
from app.workers.music_fetcher import derive_music_mood_query
from app.workers.niche_blueprint import (
    NicheBlueprintAnalyzer,
    apply_blueprint_to_channel,
    get_channel_niche_blueprint,
)
from app.workers.progress import compute_pipeline_progress
from tests.conftest import OWNER_ID


def test_compute_pipeline_progress_states_and_scene_ratio():
    """Progress accurately computes % / ETA across active, partial-scene media gen, completed, and failed states."""
    now = datetime(2026, 12, 28, 12, 0, 0, tzinfo=timezone.utc)

    # 1. IDEA_CREATED
    p_start = SimpleNamespace(
        state="IDEA_CREATED",
        previous_state=None,
        created_at=now - timedelta(seconds=2),
        updated_at=now - timedelta(seconds=2),
    )
    prog_start = compute_pipeline_progress(p_start, now=now)
    assert prog_start["is_active"] is True
    assert 2 <= prog_start["percent"] <= 15
    # Without DB history (<5 warm runs), ETA honestly reports "Estimating…" instead of a fabricated number
    assert prog_start["estimated_remaining_sec"] is None
    assert prog_start["eta_label"] == "Estimating…"
    assert prog_start["eta_range"]["basis"] == "estimating"
    assert prog_start["current_step_index"] == 1
    assert prog_start["next_stage_label"] == "Researching Facts"

    # 2. MEDIA_GENERATION with 3/6 scenes complete
    p_media = SimpleNamespace(
        state="MEDIA_GENERATION",
        previous_state="STORYBOARD_GENERATION",
        created_at=now - timedelta(seconds=45),
        updated_at=now - timedelta(seconds=15),
    )
    scenes = [
        SimpleNamespace(selected_asset_id="asset-1"),
        SimpleNamespace(selected_asset_id="asset-2"),
        SimpleNamespace(selected_asset_id="asset-3"),
        SimpleNamespace(selected_asset_id=None),
        SimpleNamespace(selected_asset_id=None),
        SimpleNamespace(selected_asset_id=None),
    ]
    prog_media = compute_pipeline_progress(p_media, scenes=scenes, now=now)
    assert prog_media["is_active"] is True
    assert prog_media["scene_progress"] == {"completed": 3, "total": 6}
    assert 15 <= prog_media["percent"] <= 45
    assert prog_media["eta_range"]["basis"] == "estimating"
    assert prog_media["current_stage_key"] == "MEDIA_GENERATION"

    # 3. Completed (AWAITING_PRODUCTION_APPROVAL)
    p_done = SimpleNamespace(
        state="AWAITING_PRODUCTION_APPROVAL",
        previous_state="QUALITY_ASSURANCE",
        created_at=now - timedelta(seconds=95),
        updated_at=now - timedelta(seconds=5),
    )
    prog_done = compute_pipeline_progress(p_done, scenes=scenes, now=now)
    assert prog_done["is_active"] is False
    assert prog_done["percent"] == 100
    assert prog_done["estimated_remaining_sec"] == 0

    # 4. Failed retains step position and is_active=False
    p_fail = SimpleNamespace(
        state="FAILED",
        previous_state="VIDEO_EDITING",
        created_at=now - timedelta(seconds=70),
        updated_at=now - timedelta(seconds=10),
    )
    prog_fail = compute_pipeline_progress(p_fail, now=now)
    assert prog_fail["is_active"] is False
    assert prog_fail["current_stage_label"] == "Needs retry"
    assert prog_fail["current_step_index"] == 9  # VIDEO_EDITING follows separate CAPTIONING step (8)


def test_niche_blueprint_distinguishes_archetypes():
    """Analyzer produces distinct voice, cuts, grading, music mood & SFX blueprints per niche."""
    analyzer = NicheBlueprintAnalyzer(use_mock=True)

    voxel_bp = analyzer.analyze("3D voxel medieval castle battles")
    assert voxel_bp["archetype"] == "voxel_3d"
    assert voxel_bp["visual_style"]["is_voxel"] is True
    assert voxel_bp["audio_and_sfx"]["sfx_palette"] == "voxel_pop"
    assert voxel_bp["voice_profile"]["voice_name"] == "en-US-AndrewMultilingualNeural"

    crime_bp = analyzer.analyze("Dark true crime cold case investigations")
    assert crime_bp["archetype"] == "true_crime_forensic"
    assert crime_bp["visual_style"]["is_voxel"] is False
    assert crime_bp["voice_profile"]["voice_name"] == "en-US-ChristopherNeural"
    assert crime_bp["audio_and_sfx"]["sfx_palette"] == "cinematic_riser"
    assert crime_bp["pacing_profile"]["avg_scene_duration_sec"] > voxel_bp["pacing_profile"]["avg_scene_duration_sec"]

    fin_bp = analyzer.analyze("High-energy personal finance and investing breakdowns")
    assert fin_bp["archetype"] == "finance_business"
    assert fin_bp["voice_profile"]["voice_name"] == "en-US-GuyNeural"
    assert fin_bp["pacing_profile"]["cut_style"] == "snappy_hard_cuts"
    assert fin_bp["audio_and_sfx"]["sfx_palette"] == "subtle_click"


def test_channel_analyze_and_switch_niche_persists_blueprint_and_drives_workers(
    db_session, client, owner_headers, seeded_channel
):
    """POST /channel/analyze-niche and /switch-niche apply blueprint consumed by Editing, Music & API."""
    a_resp = client.post(
        "/api/v1/channel/analyze-niche",
        json={"niche": "3D voxel space mysteries", "use_mock": True},
        headers=owner_headers,
    )
    assert a_resp.status_code == 200
    bp = a_resp.json()["blueprint"]
    assert bp["visual_style"]["is_voxel"] is True

    sw_resp = client.post(
        "/api/v1/channel/switch-niche",
        json={
            "niche": "3D voxel space mysteries",
            "auto_apply_blueprint": True,
            "niche_blueprint": bp,
            "use_mock": True,
        },
        headers=owner_headers,
    )
    assert sw_resp.status_code == 200
    body = sw_resp.json()
    assert body["niche_blueprint"]["archetype"] == "voxel_3d"

    db_session.refresh(seeded_channel)
    stored = get_channel_niche_blueprint(seeded_channel)
    assert stored["archetype"] == "voxel_3d"

    # Music fetcher reads stored blueprint mood
    prod = Production(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        title="Rogue Planet Inside a Voxel Box",
        working_topic="Rogue planets",
        state=ProductionState.MEDIA_GENERATION.value,
    )
    db_session.add(prod)
    db_session.flush()
    mood = derive_music_mood_query(seeded_channel, prod)
    assert mood == stored["audio_and_sfx"]["music_mood_query"]

    # EditingWorker consumes zoom_intensity & sfx_palette
    kb = build_ken_burns_filter("zoom_in", 120, zoom_intensity=0.14)
    assert "0.140" in kb
    assert "1.14" in kb

    sc = SimpleNamespace(
        visual_type="ai_image",
        transition="slide_left",
        generation_prompt="Miniature planet",
        visual_description="Diorama",
        on_screen_text="",
    )
    assert resolve_scene_sfx_cue(sc, 0, sfx_palette="voxel_pop") == "voxel_pop"
    assert resolve_scene_sfx_cue(sc, 0, sfx_palette="cinematic_riser") == "riser"
    assert resolve_scene_sfx_cue(sc, 0, sfx_palette="subtle_click") == "shutter"

    # API exposes pipeline_progress on list and detail endpoints
    sb = Storyboard(
        owner_user_id=OWNER_ID,
        production_id=prod.id,
        version_number=1,
        creative_treatment="Voxel",
    )
    db_session.add(sb)
    db_session.flush()
    db_session.add_all(
        [
            ProductionScene(
                owner_user_id=OWNER_ID,
                storyboard_id=sb.id,
                production_id=prod.id,
                scene_number=1,
                duration_sec=4.0,
                narrative_purpose="hook",
                visual_description="Scene 1",
                generation_prompt="Voxel scene 1",
                narration_segment="Segment 1",
                visual_type="ai_image",
                status="completed",
            ),
            ProductionScene(
                owner_user_id=OWNER_ID,
                storyboard_id=sb.id,
                production_id=prod.id,
                scene_number=2,
                duration_sec=4.0,
                narrative_purpose="body",
                visual_description="Scene 2",
                generation_prompt="Voxel scene 2",
                narration_segment="Segment 2",
                visual_type="ai_image",
                status="pending",
            ),
        ]
    )
    db_session.commit()

    list_resp = client.get("/api/v1/productions", headers=owner_headers)
    assert list_resp.status_code == 200
    found = next(p for p in list_resp.json() if p["id"] == str(prod.id))
    assert found["pipeline_progress"]["is_active"] is True
    assert found["pipeline_progress"]["scene_progress"] == {"completed": 0, "total": 2}

    det_resp = client.get(f"/api/v1/productions/{prod.id}", headers=owner_headers)
    assert det_resp.status_code == 200
    det = det_resp.json()
    assert det["pipeline_progress"]["current_stage_key"] == "MEDIA_GENERATION"
    assert det["production"]["pipeline_progress"]["eta_range"]["basis"] == "estimating"
    assert det["production"]["pipeline_progress"]["eta_label"] == "Estimating…"
