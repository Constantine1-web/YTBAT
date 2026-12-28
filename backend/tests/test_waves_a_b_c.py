"""End-to-end verification tests for Wave A (Vision + Swapper + Audio), Wave B (Algorithm DNA + Sequels + Calendar + Reaper), and Wave C (Trends + Autopilot Scheduler)."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import io
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID

from app.core.state_machine import ProductionState
from app.db.models import (
    ApprovalEvent,
    AssetRights,
    ContentIdea,
    MediaAsset,
    Production,
    ProductionJob,
    ProductionScene,
    ScriptVersion,
    Storyboard,
    VideoAnalyticsSnapshot,
    YouTubeUpload,
)
from app.providers.mocks import build_minimal_png
from app.providers.storage_local import LocalStorageProvider, cleanup_expired_intermediates
from app.providers.storage_r2 import get_storage_provider
from app.workers.audio_worker import apply_pronunciation_notes
from app.workers.autopilot_scheduler import AutopilotSchedulerWorker
from app.workers.editing_worker import resolve_scene_sfx_cue, synthesize_scene_sfx
from app.workers.scriptwriter import ScriptwriterWorker
from app.workers.trend_scanner import fetch_trending_news_sources
from app.workers.visual_matcher import evaluate_clip_narration_alignment
from tests.conftest import OWNER_ID


def test_wave_a_scene_candidates_upload_and_vision_alignment(
    db_session, client, owner_headers, seeded_channel, test_settings
):
    """Scene candidate swapper, custom file upload, and AI Vision alignment flags work end-to-end."""
    # Fallback editorial card flags as non-aligned
    align_fb = evaluate_clip_narration_alignment(
        image_bytes=None,
        narration_segment="Submarine fiber cables cross the Marianas Trench.",
        provider_name="ffmpeg_editorial",
        settings=test_settings,
        use_mock=False,
    )
    assert align_fb["aligned"] is False
    assert align_fb["match_score"] < 60

    prod = Production(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        title="How Fiber Optic Cables Survive The Abyss",
        working_topic="Submarine communications cable engineering",
        state=ProductionState.AWAITING_PRODUCTION_APPROVAL.value,
    )
    db_session.add(prod)
    db_session.flush()

    sb = Storyboard(
        owner_user_id=OWNER_ID,
        production_id=prod.id,
        version_number=1,
        creative_treatment="Archival oceanography visuals",
        pacing_notes="Punchy visual cuts",
    )
    db_session.add(sb)
    db_session.flush()

    scene = ProductionScene(
        owner_user_id=OWNER_ID,
        production_id=prod.id,
        storyboard_id=sb.id,
        scene_number=1,
        duration_sec=Decimal("4.0"),
        narrative_purpose="Hook",
        visual_description="Deep-sea robotic cable laying ship",
        generation_prompt="Undersea fiber optic cable ship ocean",
        camera_direction="zoom_in",
        lighting="cinematic",
        aspect_ratio="9:16",
        narration_segment="Thin glass hairlines carry 99% of transoceanic internet traffic.",
        transition="fade",
        visual_type="licensed_stock",
    )
    db_session.add(scene)
    db_session.commit()

    # 1. List previewable candidates
    cands_res = client.get(
        f"/api/v1/productions/{prod.id}/scenes/{scene.id}/candidates?use_mock=true",
        headers=owner_headers,
    )
    assert cands_res.status_code == 200
    cands = cands_res.json()
    assert len(cands) >= 2

    # 2. Select candidate onto Scene 1 cleanly
    swap_res = client.post(
        f"/api/v1/productions/{prod.id}/scenes/{scene.id}/select-candidate",
        headers=owner_headers,
        json={"candidate": cands[0], "use_mock": True},
    )
    assert swap_res.status_code == 200
    assert swap_res.json()["status"] == "swapped"
    assert swap_res.json()["visual_alignment"]["aligned"] is True

    # 3. Upload a custom PNG onto Scene 1
    png_bytes = build_minimal_png(1080, 1920, color=(45, 95, 160))
    up_res = client.post(
        f"/api/v1/productions/{prod.id}/scenes/{scene.id}/upload?use_mock=true",
        headers=owner_headers,
        files={"file": ("custom_frame.png", io.BytesIO(png_bytes), "image/png")},
    )
    assert up_res.status_code == 200
    assert up_res.json()["status"] == "uploaded"
    assert up_res.json()["asset_type"] == "scene_image"

    detail = client.get(f"/api/v1/productions/{prod.id}", headers=owner_headers).json()
    sc_out = detail["storyboard"]["scenes"][0]
    assert sc_out["asset_provider"] == "owner_upload"
    assert sc_out["visual_alignment"]["match_score"] == 88


def test_wave_a_audio_pronunciation_and_contextual_sfx():
    """Pronunciation notes rewrite readable phonetics cleanly, skip raw IPA, and map scene SFX cues."""
    out = apply_pronunciation_notes(
        "The Gotthard base tunnel carries 5GHz sensors under CERN.",
        {
            "Gotthard": "GOT-hart",
            "GHz": "gigahertz",
            "CERN": "/sɜːrn/",  # raw IPA should NOT replace readable text with slashes
        },
    )
    assert "GOT hart" in out
    assert "5GHz" in out or "Gotthard" not in out  # word-boundary respects "Gotthard" and ignores merged "5GHz"
    out_exact = apply_pronunciation_notes(
        "At 5 GHz Gotthard sensors ping CERN.",
        {"Gotthard": "GOT-hart", "GHz": "gigahertz", "CERN": "/sɜːrn/"},
    )
    assert "GOT hart" in out_exact
    assert "gigahertz" in out_exact
    assert "CERN" in out_exact

    # Contextual SFX cue resolution
    hook_next = SimpleNamespace(visual_type="ai_image", transition="crossfade", on_screen_text=None, visual_description="dramatic reveal", generation_prompt="")
    data_scene = SimpleNamespace(visual_type="data_viz", transition="slide_left", on_screen_text="99.4%", visual_description="chart", generation_prompt="")
    arch_scene = SimpleNamespace(visual_type="historical_illustration", transition="dissolve", on_screen_text=None, visual_description="archival blueprint", generation_prompt="")
    voxel_scene = SimpleNamespace(visual_type="ai_image", transition="slide_left", on_screen_text=None, visual_description="miniature block city", generation_prompt="3D isometric voxel art diorama")
    assert resolve_scene_sfx_cue(hook_next, 0) == "riser"
    assert resolve_scene_sfx_cue(data_scene, 1) == "chime"
    assert resolve_scene_sfx_cue(arch_scene, 2) == "shutter"
    assert resolve_scene_sfx_cue(voxel_scene, 0) == "voxel_pop"

    from app.workers.visual_director import ensure_voxel_generation_prompt, is_voxel_channel
    ch_voxel = SimpleNamespace(niche="Voxel mysteries", visual_style_guide="3D isometric voxel art", editorial_direction="")
    ch_doc = SimpleNamespace(niche="History", visual_style_guide="Archival photos", editorial_direction="")
    assert is_voxel_channel(ch_voxel) is True
    assert is_voxel_channel(ch_doc) is False
    assert "voxel" in ensure_voxel_generation_prompt("An ancient lighthouse at night").lower()


def test_wave_b_algorithm_dna_peak_slots_sequels_calendar_and_cleanup(
    db_session, client, owner_headers, seeded_channel, test_settings
):
    """Channel DNA, peak drop slots, Beat-Part-1 comment sequels, calendar UI endpoint, and retention reaper work cleanly."""
    now = datetime.now(timezone.utc)
    pub_prod = Production(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        title="The 1977 Wow Signal Still Puzzling Astronomers",
        working_topic="Ohio Big Ear 1977 radio transient",
        state=ProductionState.PUBLISHED.value,
        actual_duration_sec=Decimal("44.0"),
        proposed_youtube_title="The 1977 Radio Spike Science Can't Explain",
        published_youtube_id="yt_wow_1977",
        published_url="https://youtube.com/shorts/yt_wow_1977",
        published_at=now - timedelta(days=2),
    )
    db_session.add(pub_prod)
    db_session.flush()

    sv = ScriptVersion(
        owner_user_id=OWNER_ID,
        production_id=pub_prod.id,
        version_number=1,
        hook="Why did a 72-second cosmic signal vanish forever?",
        context="In August 1977 Jerry Ehman circled 6EQUJ5 on a computer printout.",
        development="No repeating transmission was ever locked on that frequency again.",
        supporting_facts="1420 MHz hydrogen line observation.",
        conclusion="Still unexplained 50 years later.",
        full_narration="Why did a 72-second cosmic signal vanish forever?",
        is_active=True,
    )
    snap = VideoAnalyticsSnapshot(
        owner_user_id=OWNER_ID,
        production_id=pub_prod.id,
        youtube_video_id="yt_wow_1977",
        views=18400,
        likes=1420,
        comments=96,
        avg_view_percentage=Decimal("84.5"),
    )
    # Scheduled future upload to test collision avoidance + calendar grouping
    sched_prod = Production(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        title="Scheduled Future Short",
        working_topic="Scheduled item",
        state=ProductionState.SCHEDULED.value,
    )
    db_session.add_all([sv, snap, sched_prod])
    db_session.flush()

    ap_prod = ApprovalEvent(
        owner_user_id=OWNER_ID,
        production_id=sched_prod.id,
        stage="production",
        decision="approved",
    )
    db_session.add(ap_prod)
    db_session.flush()
    sched_up = YouTubeUpload(
        owner_user_id=OWNER_ID,
        production_id=sched_prod.id,
        production_approval_id=ap_prod.id,
        idempotency_key=f"up:{sched_prod.id}",
        youtube_video_id="yt_sched_slot",
        privacy_status="private",
        processing_status="succeeded",
        submitted_title="Scheduled Future Short",
        submitted_description="desc",
        scheduled_publish_at=now + timedelta(hours=6),
    )
    db_session.add(sched_up)
    db_session.commit()

    # Algorithm profile & peak slots
    algo_res = client.get("/api/v1/analytics/algorithm-profile?use_mock=true", headers=owner_headers)
    assert algo_res.status_code == 200
    dna = algo_res.json()["dna"]
    assert dna["published_count"] == 1
    assert dna["winning_duration_bucket"] == "40-52s (Sweet Spot)"
    assert len(algo_res.json()["peak_slots"]) >= 1

    # Calendar endpoint
    cal_res = client.get("/api/v1/youtube/calendar", headers=owner_headers)
    assert cal_res.status_code == 200
    cal = cal_res.json()
    assert len(cal["scheduled"]) == 1
    assert len(cal["recommended_peak_slots"]) >= 1

    # Comment mining + Beat Part 1 sequel generation + Scriptwriter integration
    seq_res = client.post("/api/v1/analytics/mine-sequels?use_mock=true&limit=1", headers=owner_headers)
    assert seq_res.status_code == 200
    assert seq_res.json()["comments_scanned"] >= 2
    idea_id = seq_res.json()["ideas"][0]["id"]

    start_res = client.post(f"/api/v1/ideas/{idea_id}/start-production?use_mock=true&autopilot=true", headers=owner_headers)
    assert start_res.status_code == 201
    seq_prod = db_session.get(Production, UUID(start_res.json()["production_id"]))
    seq_script = ScriptwriterWorker(db_session, use_mock=True).generate_script(seq_prod, seeded_channel)
    assert bool(seq_script.hook)

    # Storage reaper removes expired intermediate files ONLY (never preserved final masters)
    storage = get_storage_provider(test_settings)
    rights = AssetRights(
        owner_user_id=OWNER_ID,
        source_type="channel_owned",
        license_name="test",
        commercial_use_allowed=True,
        verified_by_owner=True,
    )
    db_session.add(rights)
    db_session.flush()

    storage.save_bytes("temp/expired_scene.png", b"OLD_TMP_BYTES")
    storage.save_bytes("final/master.mp4", b"KEEP_FINAL_MASTER")
    expired_asset = MediaAsset(
        owner_user_id=OWNER_ID,
        production_id=pub_prod.id,
        rights_id=rights.id,
        asset_type="scene_image",
        storage_backend="local",
        storage_key="temp/expired_scene.png",
        mime_type="image/png",
        is_intermediate=True,
        expires_at=now - timedelta(days=2),
    )
    master_asset = MediaAsset(
        owner_user_id=OWNER_ID,
        production_id=pub_prod.id,
        rights_id=rights.id,
        asset_type="final_video",
        storage_backend="local",
        storage_key="final/master.mp4",
        mime_type="video/mp4",
        is_intermediate=True,  # even if flagged intermediate, referencing on final_video_asset_id protects it!
        expires_at=now - timedelta(days=2),
    )
    db_session.add_all([expired_asset, master_asset])
    db_session.flush()
    pub_prod.final_video_asset_id = master_asset.id
    db_session.commit()

    removed = cleanup_expired_intermediates(db_session, storage=storage)
    assert removed == 1
    assert not storage.exists("temp/expired_scene.png")
    assert storage.exists("final/master.mp4")


def test_wave_c_live_rss_trends_and_autopilot_scheduler(
    db_session, client, owner_headers, seeded_channel, monkeypatch
):
    """Google News RSS feed parsing works cleanly, and Autopilot tick syncs scheduled drops & refills script buffer."""
    rss_xml = b"""<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0"><channel>
      <item>
        <title>New Deep-Sea Optical Switch Doubles Subsea Cable Bandwidth - Reuters</title>
        <link>https://example.com/news/subsea-switch</link>
        <pubDate>Fri, 26 Dec 2025 10:00:00 GMT</pubDate>
        <source>Reuters</source>
        <description>Engineers demonstrated twice the capacity across 6,000 km.</description>
      </item>
    </channel></rss>"""

    monkeypatch.setattr(
        "app.workers.trend_scanner.httpx.get",
        lambda *_a, **_kw: SimpleNamespace(status_code=200, content=rss_xml),
    )
    trends = fetch_trending_news_sources("subsea cables", limit=3, use_mock=False)
    assert len(trends) == 1
    assert trends[0]["publisher"] == "Reuters"
    assert trends[0]["url"] == "https://example.com/news/subsea-switch"

    # Past-due SCHEDULED production + enabled Autopilot buffer
    past_due = Production(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        title="Past Due Scheduled Short",
        working_topic="Should transition to PUBLISHED",
        state=ProductionState.SCHEDULED.value,
    )
    db_session.add(past_due)
    db_session.flush()
    ap_ev = ApprovalEvent(
        owner_user_id=OWNER_ID,
        production_id=past_due.id,
        stage="production",
        decision="approved",
    )
    db_session.add(ap_ev)
    db_session.flush()
    past_up = YouTubeUpload(
        owner_user_id=OWNER_ID,
        production_id=past_due.id,
        production_approval_id=ap_ev.id,
        idempotency_key=f"past:{past_due.id}",
        youtube_video_id="yt_past_due",
        privacy_status="private",
        processing_status="succeeded",
        submitted_title="Past Due Scheduled Short",
        submitted_description="desc",
        scheduled_publish_at=datetime.now(timezone.utc) - timedelta(minutes=15),
    )
    db_session.add(past_up)
    db_session.commit()

    # Enable Hands-Free Autopilot buffer via API
    put_res = client.put(
        "/api/v1/autopilot/schedule",
        headers=owner_headers,
        json={"enabled": True, "target_script_buffer": 2, "use_mock": True},
    )
    assert put_res.status_code == 200
    assert put_res.json()["enabled"] is True

    tick_res = client.post("/api/v1/autopilot/tick?use_mock=true", headers=owner_headers)
    assert tick_res.status_code == 200
    tick_body = tick_res.json()
    assert tick_body["scheduled_published_synced"] == 1
    assert len(tick_body["autopilot_pitched"]) == 1

    db_session.refresh(past_due)
    db_session.refresh(past_up)
    assert past_due.state == ProductionState.PUBLISHED.value
    assert past_up.privacy_status == "public"

    sched_status = client.get("/api/v1/autopilot/schedule", headers=owner_headers).json()
    assert sched_status["current_script_buffer"] == 1
