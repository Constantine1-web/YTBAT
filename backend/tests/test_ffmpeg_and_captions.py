"""Caption synchronization and FFmpeg 9:16 video assembly tests."""

import shutil
import pytest

from app.db.models import Production
from app.workers.audio_worker import AudioWorker
from app.workers.caption_worker import CaptionWorker, build_srt_from_segments
from app.workers.editing_worker import EditingWorker
from app.workers.research_worker import ResearchWorker
from app.workers.scriptwriter import ScriptwriterWorker
from app.workers.video_worker import VideoGenerationWorker
from app.workers.visual_director import VisualDirectorWorker
from tests.conftest import OWNER_ID


def test_caption_generation_and_owner_edits(db_session, seeded_channel, test_settings):
    prod = Production(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        title="Caption Sync Test",
        working_topic="Caption synchronization",
    )
    db_session.add(prod)
    db_session.commit()

    ResearchWorker(db_session, use_mock=True).run(prod)
    script = ScriptwriterWorker(db_session, use_mock=True).generate_script(prod, seeded_channel)
    audio_asset = AudioWorker(db_session, settings=test_settings, use_mock=True).generate_narration(
        prod, seeded_channel, script
    )

    cap_worker = CaptionWorker(db_session, settings=test_settings)
    cap_asset, segments = cap_worker.generate_captions(prod, script, audio_asset, use_faster_whisper=False)
    assert len(segments) >= 2
    assert cap_asset.id == prod.captions_asset_id

    # Edit captions and confirm persistence
    segments[0]["text"] = "Edited Hook Text"
    updated = cap_worker.update_captions_text(prod, segments)
    srt_content = cap_worker.storage.read_bytes(updated.storage_key).decode("utf-8")
    assert "Edited Hook Text" in srt_content
    assert "00:00:00,000 -->" in build_srt_from_segments(segments)


def test_caption_and_music_library_api_endpoints(client, owner_headers, db_session, seeded_channel, test_settings):
    prod = Production(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        title="Caption API Test",
        working_topic="Caption API",
        state="AWAITING_PRODUCTION_APPROVAL",
    )
    db_session.add(prod)
    db_session.commit()

    ResearchWorker(db_session, use_mock=True).run(prod)
    script = ScriptwriterWorker(db_session, use_mock=True).generate_script(prod, seeded_channel)
    audio_asset = AudioWorker(db_session, settings=test_settings, use_mock=True).generate_narration(
        prod, seeded_channel, script
    )
    CaptionWorker(db_session, settings=test_settings).generate_captions(
        prod, script, audio_asset, use_faster_whisper=False
    )

    get_resp = client.get(f"/api/v1/productions/{prod.id}/captions", headers=owner_headers)
    assert get_resp.status_code == 200
    segs = get_resp.json()["segments"]
    assert len(segs) >= 2

    segs[0]["text"] = "API Updated Hook"
    put_resp = client.put(
        f"/api/v1/productions/{prod.id}/captions",
        headers=owner_headers,
        json={"segments": segs},
    )
    assert put_resp.status_code == 200

    get_resp2 = client.get(f"/api/v1/productions/{prod.id}/captions", headers=owner_headers)
    assert get_resp2.json()["segments"][0]["text"] == "API Updated Hook"

    rebuild_resp = client.post(f"/api/v1/productions/{prod.id}/rebuild-edit?use_mock=true", headers=owner_headers)
    assert rebuild_resp.status_code == 200
    assert rebuild_resp.json()["state"] == "VIDEO_EDITING"

    from app.providers.mocks import build_silent_wav

    music_resp = client.post(
        "/api/v1/assets/music-library",
        headers=owner_headers,
        files={"file": ("ambient.wav", build_silent_wav(duration_sec=0.5), "audio/wav")},
        data={
            "source_type": "youtube_audio_library",
            "license_name": "YouTube Audio Library Free License",
            "licensor_name": "Studio Library",
            "commercial_use_allowed": "true",
        },
    )
    assert music_resp.status_code == 200
    uploaded_id = music_resp.json()["id"]
    list_resp = client.get("/api/v1/assets/music-library", headers=owner_headers)
    tracks = list_resp.json()
    assert uploaded_id in {t["id"] for t in tracks}
    # AudioWorker also auto-fetched one cleared Openverse royalty-free track when library was empty
    assert any(t["storage_key"].startswith("music_library/openverse/") for t in tracks)


def test_ffmpeg_9x16_assembly_when_available(db_session, seeded_channel, test_settings):
    if shutil.which(test_settings.ffmpeg_bin) is None:
        pytest.skip("FFmpeg binary not installed on host PATH")

    prod = Production(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        title="FFmpeg Render Test",
        working_topic="Automated vertical editing",
    )
    db_session.add(prod)
    db_session.commit()

    ResearchWorker(db_session, use_mock=True).run(prod)
    script = ScriptwriterWorker(db_session, use_mock=True).generate_script(prod, seeded_channel)
    storyboard, _ = VisualDirectorWorker(db_session, use_mock=True).create_storyboard(prod, seeded_channel, script)
    VideoGenerationWorker(db_session, settings=test_settings, use_mock=True).run_for_production(prod, storyboard.id)
    audio_asset = AudioWorker(db_session, settings=test_settings, use_mock=True).generate_narration(
        prod, seeded_channel, script
    )
    cap_asset, _ = CaptionWorker(db_session, settings=test_settings).generate_captions(
        prod, script, audio_asset, use_faster_whisper=False
    )

    final_asset, thumb_asset = EditingWorker(db_session, settings=test_settings).assemble_production(
        prod, storyboard.id, audio_asset, cap_asset
    )
    assert cap_asset.asset_type == "captions_ass"
    assert prod.music_asset_id is not None
    assert final_asset.width == 1080
    assert final_asset.height == 1920
    assert final_asset.codec_video == "h264"
    assert final_asset.codec_audio == "aac"
    assert thumb_asset.asset_type == "thumbnail"
    from app.db.models import MediaAsset

    all_thumbs = db_session.query(MediaAsset).filter_by(production_id=prod.id, asset_type="thumbnail").all()
    assert len(all_thumbs) == 4
