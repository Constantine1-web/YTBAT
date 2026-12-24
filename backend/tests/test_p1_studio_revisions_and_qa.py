"""Phase 2 P1 Integration Tests: Stage 1 Revisions, Editorial Hold, Scene/Music Controls, QA Transparency, & Auto-Poll."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select

from app.core.state_machine import ProductionState
from app.db.models import (
    ApprovalEvent,
    AssetRights,
    AuditLog,
    ContentIdea,
    MediaAsset,
    Production,
    ProductionJob,
    ProductionScene,
    ResearchSource,
    ScriptVersion,
    Storyboard,
)
from app.providers.mocks import build_minimal_png, build_silent_wav
from app.providers.storage_local import LocalStorageProvider
from app.workers.orchestrator import ProductionOrchestrator
from app.workers.qa_worker import QualityAssuranceWorker
from app.workers.research_worker import ResearchWorker
from app.workers.scriptwriter import ScriptwriterWorker
from app.workers.visual_director import VisualDirectorWorker
from tests.conftest import OWNER_ID


def test_stage_one_revision_enqueues_job_and_forwards_notes(
    client, owner_headers, db_session, seeded_channel, monkeypatch
):
    prod = Production(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        title="Revision Pipeline Test",
        working_topic="Subsea engineering",
        state=ProductionState.AWAITING_PRODUCTION_APPROVAL.value,
    )
    db_session.add(prod)
    db_session.commit()

    # 1) Request script revisions -> MUST enqueue run_pipeline with revision_notes
    r1 = client.post(
        f"/api/v1/reviews/{prod.id}/stage-one",
        headers=owner_headers,
        json={
            "decision": "revision_requested",
            "revision_target_stage": "SCRIPT_DEVELOPMENT",
            "notes": "Tighten the opening hook to 10 words and emphasize 1934 testimony.",
            "use_mock": True,
        },
    )
    assert r1.status_code == 200
    body1 = r1.json()
    assert body1["state"] == "SCRIPT_DEVELOPMENT"
    assert body1["job_id"] is not None

    job = db_session.get(ProductionJob, UUID(body1["job_id"]))
    assert job is not None
    assert job.job_type == "run_pipeline"
    assert "Tighten the opening hook" in job.payload["revision_notes"]

    # Verify orchestrator forwards revision_notes to ScriptwriterWorker.generate_script
    captured_notes: list[str] = []
    orig_gen = ScriptwriterWorker.generate_script

    def _spy_gen(self, production, channel, revision_notes=""):
        captured_notes.append(revision_notes)
        return orig_gen(self, production, channel, revision_notes=revision_notes)

    monkeypatch.setattr(ScriptwriterWorker, "generate_script", _spy_gen)
    ResearchWorker(db_session, use_mock=True).run(prod)
    seeded_channel.require_storyboard_approval = True
    db_session.commit()
    ProductionOrchestrator(db_session).execute_job(job.id)
    assert captured_notes == ["Tighten the opening hook to 10 words and emphasize 1934 testimony."]

    # 2) Request audio replacement -> MUST enqueue rebuild_edit
    prod.state = ProductionState.AWAITING_PRODUCTION_APPROVAL.value
    db_session.commit()
    r2 = client.post(
        f"/api/v1/reviews/{prod.id}/stage-one",
        headers=owner_headers,
        json={
            "decision": "revision_requested",
            "revision_target_stage": "AUDIO_PRODUCTION",
            "notes": "Re-mix narration with softer music.",
            "use_mock": True,
        },
    )
    assert r2.status_code == 200
    job2 = db_session.get(ProductionJob, UUID(r2.json()["job_id"]))
    assert job2 is not None and job2.job_type == "rebuild_edit"


def test_editorial_hold_revise_override_cancel_and_queue_flags(
    client, owner_headers, db_session, seeded_channel
):
    idea = ContentIdea(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        title="Held Editorial Topic",
        topic="Initial weak topic",
        editorial_angle="Generic summary",
        status="in_production",
    )
    db_session.add(idea)
    db_session.flush()

    prod = Production(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        idea_id=idea.id,
        title=idea.title,
        working_topic=idea.topic,
        state=ProductionState.AWAITING_OWNER_ACTION.value,
        originality_score=Decimal("74.0"),
        editorial_verdict="requires_improvement",
        paused_reason="Editorial originality score 74.0/100 (requires_improvement). Review required.",
    )
    db_session.add(prod)
    db_session.commit()

    # Queue reports has_storyboard=False + paused_reason
    q_resp = client.get("/api/v1/reviews/queue", headers=owner_headers)
    assert q_resp.status_code == 200
    q_item = next(x for x in q_resp.json() if x["id"] == str(prod.id))
    assert q_item["has_storyboard"] is False
    assert "74.0/100" in (q_item["paused_reason"] or "")

    # 1) Revise editorial angle -> updates idea & topic and enqueues run_pipeline
    rev_resp = client.post(
        f"/api/v1/productions/{prod.id}/revise-editorial",
        headers=owner_headers,
        json={
            "working_topic": "Declassified 1962 Operation Northwoods Memo",
            "editorial_angle": "Compare Joint Chiefs draft proposals directly against JFK's written rejection.",
            "rerun_research": True,
            "use_mock": True,
        },
    )
    assert rev_resp.status_code == 200
    assert rev_resp.json()["state"] == "RESEARCHING"
    db_session.refresh(idea)
    assert "Joint Chiefs" in idea.editorial_angle

    # 2) Simulate hold again -> Owner explicitly overrides -> transitions to SCRIPT_DEVELOPMENT + AuditLog
    prod.state = ProductionState.AWAITING_OWNER_ACTION.value
    db_session.commit()
    ov_resp = client.post(
        f"/api/v1/productions/{prod.id}/override-editorial",
        headers=owner_headers,
        json={"notes": "Owner approved angle manually.", "use_mock": True},
    )
    assert ov_resp.status_code == 200
    assert ov_resp.json()["state"] == "SCRIPT_DEVELOPMENT"
    audit = db_session.scalar(
        select(AuditLog).where(
            AuditLog.resource_id == str(prod.id),
            AuditLog.action == "editorial_hold_overridden",
        )
    )
    assert audit is not None

    # 3) Cancel production cleanly
    can_resp = client.post(
        f"/api/v1/productions/{prod.id}/cancel",
        headers=owner_headers,
        json={"reason": "Decided to cover another topic"},
    )
    assert can_resp.status_code == 200
    assert can_resp.json()["state"] == "CANCELLED"


def test_scene_inspector_music_selector_and_stale_render_summary(
    client, owner_headers, db_session, seeded_channel, test_settings
):
    storage = LocalStorageProvider(test_settings.local_media_directory, test_settings)
    prod = Production(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        title="Studio Workbench Test",
        working_topic="Archival engineering",
    )
    db_session.add(prod)
    db_session.commit()

    ResearchWorker(db_session, use_mock=True).run(prod)
    script = ScriptwriterWorker(db_session, use_mock=True).generate_script(prod, seeded_channel)
    sb, scenes = VisualDirectorWorker(db_session, use_mock=True).create_storyboard(prod, seeded_channel, script)

    # Update scene via expanded PATCH /scenes/{scene_id}
    patch_resp = client.patch(
        f"/api/v1/productions/{prod.id}/scenes/{scenes[0].id}",
        headers=owner_headers,
        json={
            "generation_prompt": "Updated archival 9:16 photo prompt",
            "camera_direction": "pan_left",
            "transition": "slide_left",
            "on_screen_text": "DECLASSIFIED 1962",
            "duration_sec": 6.5,
        },
    )
    assert patch_resp.status_code == 200
    db_session.refresh(scenes[0])
    assert scenes[0].camera_direction == "pan_left"
    assert scenes[0].transition == "slide_left"
    assert scenes[0].on_screen_text == "DECLASSIFIED 1962"

    # Create a licensed music track & link via PATCH /productions/{id}/music
    music_rights = AssetRights(
        owner_user_id=OWNER_ID,
        source_type="public_domain",
        licensor_name="Openverse CC0",
        license_name="CC0-1.0",
        commercial_use_allowed=True,
    )
    db_session.add(music_rights)
    db_session.flush()
    storage.save_bytes("music_library/test_track.wav", build_silent_wav(3.0), "audio/wav")
    music_asset = MediaAsset(
        owner_user_id=OWNER_ID,
        rights_id=music_rights.id,
        asset_type="music_track",
        storage_backend="local",
        storage_key="music_library/test_track.wav",
        mime_type="audio/wav",
        provider="openverse",
    )
    db_session.add(music_asset)
    db_session.commit()

    m_resp = client.patch(
        f"/api/v1/productions/{prod.id}/music",
        headers=owner_headers,
        json={"music_asset_id": str(music_asset.id)},
    )
    assert m_resp.status_code == 200
    assert m_resp.json()["music_asset_id"] == str(music_asset.id)

    # Create older final_video + newer fallback scene asset -> render_is_stale MUST be True & tier == degraded_fallback_card
    card_rights = AssetRights(
        owner_user_id=OWNER_ID,
        source_type="channel_owned",
        license_name="Card",
        commercial_use_allowed=True,
    )
    db_session.add(card_rights)
    db_session.flush()
    now = datetime.now(timezone.utc)
    final_vid = MediaAsset(
        owner_user_id=OWNER_ID,
        production_id=prod.id,
        rights_id=card_rights.id,
        asset_type="final_video",
        storage_backend="local",
        storage_key="finals/old.mp4",
        mime_type="video/mp4",
        created_at=now - timedelta(minutes=10),
    )
    fallback_scene_asset = MediaAsset(
        owner_user_id=OWNER_ID,
        production_id=prod.id,
        scene_id=scenes[0].id,
        rights_id=card_rights.id,
        asset_type="scene_image",
        storage_backend="local",
        storage_key="scenes/card.png",
        mime_type="image/png",
        provider="ffmpeg_editorial",
        model="editorial-card-1080x1920",
        created_at=now,
    )
    db_session.add_all([final_vid, fallback_scene_asset])
    db_session.flush()
    prod.final_video_asset_id = final_vid.id
    scenes[0].selected_asset_id = fallback_scene_asset.id
    scenes[0].status = "ready"
    db_session.commit()

    det = client.get(f"/api/v1/productions/{prod.id}", headers=owner_headers).json()
    assert det["media_summary"]["render_is_stale"] is True
    assert det["media_summary"]["counts"]["degraded_fallback_card"] == 1
    assert det["media_summary"]["music_track"]["license_name"] == "CC0-1.0"
    assert det["storyboard"]["scenes"][0]["visual_source_tier"] == "degraded_fallback_card"


def test_qa_worker_transparency_fallback_cards_and_url_validation(db_session, seeded_channel, test_settings):
    storage = LocalStorageProvider(test_settings.local_media_directory, test_settings)
    prod = Production(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        title="QA Transparency Test",
        working_topic="Testing QA transparency",
        originality_score=Decimal("88.0"),
        editorial_verdict="approved",
        contains_synthetic_media=False,
    )
    db_session.add(prod)
    db_session.flush()

    # Add a malformed source URL -> MUST trigger fabricated_sources_detected = True
    bad_src = ResearchSource(
        owner_user_id=OWNER_ID,
        production_id=prod.id,
        title="Broken Citation",
        url="not-a-valid-url",
        source_tier="secondary",
        summary="Test",
    )
    script = ScriptVersion(
        owner_user_id=OWNER_ID,
        production_id=prod.id,
        version_number=1,
        hook="Hook",
        context="Context",
        development="Dev",
        supporting_facts="Facts",
        conclusion="End",
        full_narration="Hook Context Dev Facts End",
        estimated_duration_sec=Decimal("20.0"),
        is_active=True,
    )
    sb = Storyboard(
        owner_user_id=OWNER_ID,
        production_id=prod.id,
        script_version_id=script.id,
        version_number=1,
        creative_treatment="Test",
        pacing_notes="Test",
    )
    db_session.add_all([bad_src, script])
    db_session.flush()
    sb.script_version_id = script.id
    db_session.add(sb)
    db_session.flush()

    rights = AssetRights(
        owner_user_id=OWNER_ID,
        source_type="channel_owned",
        license_name="Channel card",
        commercial_use_allowed=True,
    )
    db_session.add(rights)
    db_session.flush()

    storage.save_bytes("qa/card.png", build_minimal_png(), "image/png")
    card_asset = MediaAsset(
        owner_user_id=OWNER_ID,
        production_id=prod.id,
        rights_id=rights.id,
        asset_type="scene_image",
        storage_backend="local",
        storage_key="qa/card.png",
        mime_type="image/png",
        provider="ffmpeg_editorial",
        model="editorial-card-1080x1920",
    )
    final_vid = MediaAsset(
        owner_user_id=OWNER_ID,
        production_id=prod.id,
        rights_id=rights.id,
        asset_type="final_video",
        storage_backend="local",
        storage_key="qa/nonexistent_skip_ffmpeg.mp4",
        mime_type="video/mp4",
        width=1080,
        height=1920,
        duration_sec=Decimal("20.0"),
        codec_video="h264",
        codec_audio="aac",
    )
    db_session.add_all([card_asset, final_vid])
    db_session.flush()
    prod.final_video_asset_id = final_vid.id

    sc = ProductionScene(
        owner_user_id=OWNER_ID,
        production_id=prod.id,
        storyboard_id=sb.id,
        scene_number=1,
        duration_sec=Decimal("20.0"),
        narrative_purpose="Main",
        visual_description="Card",
        generation_prompt="Card",
        narration_segment="Hook",
        visual_type="motion_graphic",
        status="ready",
        selected_asset_id=card_asset.id,
    )
    db_session.add(sc)
    db_session.commit()

    report = QualityAssuranceWorker(db_session, settings=test_settings).inspect(prod)
    assert report.overall_passed is False
    assert report.editorial_checks["fabricated_sources_detected"] is True
    assert report.technical_checks["visual_breakdown"]["degraded_fallback_card"] == 1
    assert report.compliance_checks["made_for_kids_reviewed"] is False
    assert report.synthetic_media_recommended is False
    assert any("Degraded fallback visuals" in w for w in report.warnings)
    assert any("No licensed background music" in w for w in report.warnings)


def test_upload_private_auto_enqueues_poll_processing_job(
    client, owner_headers, db_session, seeded_channel, test_settings
):
    storage = LocalStorageProvider(test_settings.local_media_directory, test_settings)
    rights = AssetRights(
        owner_user_id=OWNER_ID,
        source_type="channel_owned",
        license_name="Final",
        commercial_use_allowed=True,
    )
    db_session.add(rights)
    db_session.flush()
    storage.save_bytes("finals/poll_test.mp4", b"MOCK_MP4", "video/mp4")
    vid = MediaAsset(
        owner_user_id=OWNER_ID,
        rights_id=rights.id,
        asset_type="final_video",
        storage_backend="local",
        storage_key="finals/poll_test.mp4",
        mime_type="video/mp4",
    )
    db_session.add(vid)
    db_session.flush()

    prod = Production(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        title="Auto Poll Upload Short",
        working_topic="Auto poll",
        state=ProductionState.APPROVED_FOR_UPLOAD.value,
        final_video_asset_id=vid.id,
    )
    db_session.add(prod)
    db_session.flush()
    db_session.add(
        ApprovalEvent(
            owner_user_id=OWNER_ID,
            production_id=prod.id,
            stage="production",
            decision="approved",
        )
    )
    db_session.commit()

    resp = client.post(
        f"/api/v1/youtube/productions/{prod.id}/upload-private?use_mock=true",
        headers=owner_headers,
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["poll_job_id"] is not None
    assert "studio.youtube.com/video/" in data["studio_url"]

    poll_job = db_session.get(ProductionJob, UUID(data["poll_job_id"]))
    assert poll_job is not None and poll_job.job_type == "poll_youtube_processing"
