"""CRITICAL SECURITY TESTS: Server-enforced Two-Stage Supervised Publishing Gate."""

import pytest

from app.core.exceptions import ApprovalRequiredError
from app.db.models import AssetRights, MediaAsset, Production
from app.providers.storage_local import LocalStorageProvider
from app.youtube.client import MockYouTubeAPIClient, YouTubeService
from tests.conftest import OWNER_ID


def _create_rendered_production(db_session, seeded_channel, test_settings, state: str) -> Production:
    storage = LocalStorageProvider(test_settings.local_media_directory, test_settings)
    rights = AssetRights(
        owner_user_id=OWNER_ID,
        source_type="channel_owned",
        license_name="Channel master",
        commercial_use_allowed=True,
    )
    db_session.add(rights)
    db_session.flush()

    storage.save_bytes("finals/test.mp4", b"FAKE_VALID_MP4_FOR_GATE_TEST", "video/mp4")
    final_vid = MediaAsset(
        owner_user_id=OWNER_ID,
        rights_id=rights.id,
        asset_type="final_video",
        storage_backend="local",
        storage_key="finals/test.mp4",
        mime_type="video/mp4",
        width=1080,
        height=1920,
        codec_video="h264",
        codec_audio="aac",
        is_intermediate=False,
    )
    db_session.add(final_vid)
    db_session.flush()

    prod = Production(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        title="Gate Security Short",
        working_topic="Gate security",
        state=state,
        final_video_asset_id=final_vid.id,
        contains_synthetic_media=True,
        made_for_kids=False,
    )
    db_session.add(prod)
    db_session.commit()
    db_session.refresh(prod)
    return prod


def test_cannot_upload_or_publish_without_approvals_via_api(client, owner_headers, db_session, seeded_channel, test_settings):
    prod = _create_rendered_production(db_session, seeded_channel, test_settings, state="AWAITING_PRODUCTION_APPROVAL")

    # Direct call to private upload before Stage 1 approval MUST fail
    r1 = client.post(f"/api/v1/youtube/productions/{prod.id}/upload-private?use_mock=true", headers=owner_headers)
    assert r1.status_code == 403

    # Direct call to public publish before Stage 1 & Stage 2 approvals MUST fail
    r2 = client.post(f"/api/v1/youtube/productions/{prod.id}/publish?use_mock=true", headers=owner_headers)
    assert r2.status_code == 403


def test_full_two_stage_supervised_publishing_gate_and_synthetic_disclosure(
    client, owner_headers, db_session, seeded_channel, test_settings
):
    prod = _create_rendered_production(db_session, seeded_channel, test_settings, state="AWAITING_PRODUCTION_APPROVAL")

    # Stage 1: Owner approves production for PRIVATE upload
    s1 = client.post(
        f"/api/v1/reviews/{prod.id}/stage-one",
        headers=owner_headers,
        json={"decision": "approved", "notes": "Looks sharp", "contains_synthetic_media": True},
    )
    assert s1.status_code == 200
    assert s1.json()["state"] == "APPROVED_FOR_UPLOAD"

    # Attempt to skip Stage 2 and publish directly MUST fail
    skip_r = client.post(f"/api/v1/youtube/productions/{prod.id}/publish?use_mock=true", headers=owner_headers)
    assert skip_r.status_code == 403

    # Execute private upload using mocked YouTube client
    mock_yt = MockYouTubeAPIClient()
    yt_service = YouTubeService(db_session, settings=test_settings, api_client=mock_yt)
    upload_rec = yt_service.upload_private(prod.id, OWNER_ID)
    assert upload_rec.privacy_status == "private"
    assert mock_yt.uploads[0]["status"]["privacyStatus"] == "private"
    assert mock_yt.uploads[0]["status"]["containsSyntheticMedia"] is True

    # Poll YouTube processing -> moves to AWAITING_PUBLICATION_APPROVAL
    polled = yt_service.poll_processing_status(prod.id)
    assert polled.processing_status == "succeeded"
    db_session.refresh(prod)
    assert prod.state == "AWAITING_PUBLICATION_APPROVAL"

    # Attempt direct publish BEFORE Stage 2 approval still fails
    with pytest.raises(ApprovalRequiredError):
        yt_service.publish_public(prod.id, OWNER_ID)

    # Stage 2: Explicit owner publication approval
    s2 = client.post(
        f"/api/v1/reviews/{prod.id}/stage-two",
        headers=owner_headers,
        json={"decision": "approved", "notes": "Inspected private YouTube video; publish now."},
    )
    assert s2.status_code == 200
    assert s2.json()["state"] == "PUBLICATION_APPROVED"

    # Now public publish succeeds and preserves containsSyntheticMedia on videos.update
    pub = yt_service.publish_public(prod.id, OWNER_ID)
    assert pub.privacy_status == "public"
    assert mock_yt.status_updates[0]["status"]["privacyStatus"] == "public"
    assert mock_yt.status_updates[0]["status"]["containsSyntheticMedia"] is True
    db_session.refresh(prod)
    assert prod.state == "PUBLISHED"
