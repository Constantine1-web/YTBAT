"""Idempotency test ensuring retried YouTube uploads never create duplicate videos."""

from app.db.models import ApprovalEvent, AssetRights, MediaAsset, Production
from app.providers.storage_local import LocalStorageProvider
from app.youtube.client import MockYouTubeAPIClient, YouTubeService
from tests.conftest import OWNER_ID


def test_duplicate_upload_prevented_by_idempotency_key(db_session, seeded_channel, test_settings):
    storage = LocalStorageProvider(test_settings.local_media_directory, test_settings)
    storage.save_bytes("finals/idem.mp4", b"FAKE_MP4", "video/mp4")
    rights = AssetRights(
        owner_user_id=OWNER_ID,
        source_type="channel_owned",
        license_name="Owned",
        commercial_use_allowed=True,
    )
    db_session.add(rights)
    db_session.flush()

    final_vid = MediaAsset(
        owner_user_id=OWNER_ID,
        rights_id=rights.id,
        asset_type="final_video",
        storage_backend="local",
        storage_key="finals/idem.mp4",
        mime_type="video/mp4",
        is_intermediate=False,
    )
    db_session.add(final_vid)
    db_session.flush()

    prod = Production(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        title="Idempotent Upload",
        working_topic="Idempotency",
        state="APPROVED_FOR_UPLOAD",
        final_video_asset_id=final_vid.id,
    )
    db_session.add(prod)
    db_session.flush()

    approval = ApprovalEvent(
        owner_user_id=OWNER_ID,
        production_id=prod.id,
        stage="production",
        decision="approved",
    )
    db_session.add(approval)
    db_session.commit()

    mock_yt = MockYouTubeAPIClient()
    svc = YouTubeService(db_session, settings=test_settings, api_client=mock_yt)
    first = svc.upload_private(prod.id, OWNER_ID)
    second = svc.upload_private(prod.id, OWNER_ID)

    assert first.id == second.id
    assert first.youtube_video_id == second.youtube_video_id
    assert len(mock_yt.uploads) == 1
