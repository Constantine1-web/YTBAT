"""End-to-end API + Orchestrator workflow test covering onboarding through analytics."""

from uuid import UUID

from app.core.state_machine import ProductionState
from app.db.models import AssetRights, MediaAsset, Production
from app.providers.storage_local import LocalStorageProvider
from app.queue.postgres_queue import PostgresJobQueue
from app.workers.orchestrator import ProductionOrchestrator
from app.youtube.client import MockYouTubeAPIClient, YouTubeService
from tests.conftest import OWNER_ID


def test_full_end_to_end_supervised_workflow_with_mocked_ffmpeg_and_providers(
    client, owner_headers, db_session, test_settings, monkeypatch
):
    # 1. Owner configures channel via onboarding API
    ch_resp = client.put(
        "/api/v1/channel",
        headers=owner_headers,
        json={
            "channel_name": "Signal & Steel",
            "niche": "Engineering History",
            "target_audience": "Curious builders",
            "editorial_direction": "Primary-source verified micro-documentaries.",
            "require_storyboard_approval": True,
        },
    )
    assert ch_resp.status_code == 200

    # 2. Owner creates a manual idea & starts production
    idea_resp = client.post(
        "/api/v1/ideas",
        headers=owner_headers,
        json={
            "title": "Why Deep-Sea Cables Survive",
            "topic": "Submarine fiber-optic cable engineering",
        },
    )
    assert idea_resp.status_code == 201
    idea_id = idea_resp.json()["id"]

    start_resp = client.post(
        f"/api/v1/ideas/{idea_id}/start-production?use_mock=true",
        headers=owner_headers,
    )
    assert start_resp.status_code == 201
    prod_id = start_resp.json()["production_id"]
    job_id = start_resp.json()["job_id"]

    # 3. Worker runs up to storyboard inspection checkpoint
    q = PostgresJobQueue(db_session)
    claimed = q.claim_next("test-worker")
    assert str(claimed.id) == job_id
    ProductionOrchestrator(db_session).execute_job(claimed.id)
    q.complete(claimed.id, "test-worker")

    detail = client.get(f"/api/v1/productions/{prod_id}", headers=owner_headers).json()
    assert detail["production"]["state"] == ProductionState.AWAITING_OWNER_ACTION.value
    assert detail["storyboard"] is not None
    assert len(detail["storyboard"]["scenes"]) >= 3

    # 4. Owner approves storyboard -> queues resume_after_storyboard
    sb_resp = client.post(
        f"/api/v1/productions/{prod_id}/approve-storyboard?use_mock=true",
        headers=owner_headers,
    )
    assert sb_resp.status_code == 200

    # Mock FFmpeg assemble_production so this test verifies full state flow even without host FFmpeg binary
    def _mock_assemble(self, production, storyboard_id, audio_asset, captions_asset=None):
        storage = LocalStorageProvider(test_settings.local_media_directory, test_settings)
        rights = AssetRights(
            owner_user_id=OWNER_ID,
            source_type="channel_owned",
            license_name="Final render",
            commercial_use_allowed=True,
        )
        self.db.add(rights)
        self.db.flush()
        storage.save_bytes(f"productions/{production.id}/final/short.mp4", b"VALID_MOCK_MP4", "video/mp4")
        storage.save_bytes(f"productions/{production.id}/final/thumb.png", b"VALID_MOCK_PNG", "image/png")
        vid = MediaAsset(
            owner_user_id=OWNER_ID,
            production_id=production.id,
            rights_id=rights.id,
            asset_type="final_video",
            storage_backend="local",
            storage_key=f"productions/{production.id}/final/short.mp4",
            mime_type="video/mp4",
            width=1080,
            height=1920,
            codec_video="h264",
            codec_audio="aac",
            duration_sec=48,
            is_intermediate=False,
        )
        thumb = MediaAsset(
            owner_user_id=OWNER_ID,
            production_id=production.id,
            rights_id=rights.id,
            asset_type="thumbnail",
            storage_backend="local",
            storage_key=f"productions/{production.id}/final/thumb.png",
            mime_type="image/png",
            is_intermediate=False,
        )
        self.db.add_all([vid, thumb])
        self.db.flush()
        production.final_video_asset_id = vid.id
        production.thumbnail_asset_id = thumb.id
        production.actual_duration_sec = 48
        self.db.commit()
        return vid, thumb

    monkeypatch.setattr("app.workers.editing_worker.EditingWorker.assemble_production", _mock_assemble)

    claimed2 = q.claim_next("test-worker")
    ProductionOrchestrator(db_session).execute_job(claimed2.id)
    q.complete(claimed2.id, "test-worker")

    detail2 = client.get(f"/api/v1/productions/{prod_id}", headers=owner_headers).json()
    assert detail2["production"]["state"] == ProductionState.AWAITING_PRODUCTION_APPROVAL.value
    assert detail2["quality_reports"][0]["overall_passed"] is True

    # 5. Stage 1 Production Approval -> Private Upload -> Processing -> Stage 2 Public Publish
    s1 = client.post(
        f"/api/v1/reviews/{prod_id}/stage-one",
        headers=owner_headers,
        json={"decision": "approved", "contains_synthetic_media": True},
    )
    assert s1.status_code == 200

    prod_obj = db_session.get(Production, UUID(detail2["production"]["id"]))
    yt = YouTubeService(db_session, settings=test_settings, api_client=MockYouTubeAPIClient())
    yt.upload_private(prod_obj.id, OWNER_ID)
    yt.poll_processing_status(prod_obj.id)

    s2 = client.post(
        f"/api/v1/reviews/{prod_obj.id}/stage-two",
        headers=owner_headers,
        json={"decision": "approved"},
    )
    assert s2.status_code == 200
    yt.publish_public(prod_obj.id, OWNER_ID)

    # 6. Analytics sync on published Short
    sync_resp = client.post("/api/v1/analytics/sync?use_mock=true", headers=owner_headers)
    assert sync_resp.status_code == 200
    assert sync_resp.json()["synced_count"] == 1

    analytics = client.get("/api/v1/analytics", headers=owner_headers).json()
    assert analytics["videos"][0]["state"] == "PUBLISHED"
    assert analytics["videos"][0]["views"] == 1200
