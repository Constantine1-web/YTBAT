"""Epic 2 multi-format output profile tests: shorts_9x16 regression + real 1920x1080 longform_16x9 render."""

import shutil

import pytest

from app.core.formats import (
    LONGFORM_16X9,
    SHORTS_9X16,
    clamp_duration_for_format,
    get_format_profile,
    normalize_output_format,
)
from app.db.models import Production
from app.workers.audio_worker import AudioWorker
from app.workers.caption_worker import CaptionWorker, build_ass_from_segments
from app.workers.editing_worker import EditingWorker
from app.workers.qa_worker import QualityAssuranceWorker
from app.workers.research_worker import ResearchWorker
from app.workers.scriptwriter import ScriptwriterWorker
from app.workers.video_worker import VideoGenerationWorker
from app.workers.visual_director import VisualDirectorWorker
from tests.conftest import OWNER_ID


def test_format_profiles_and_clamping():
    assert get_format_profile(None) == SHORTS_9X16
    assert get_format_profile("shorts_9x16").width == 1080
    assert get_format_profile("shorts_9x16").height == 1920
    assert get_format_profile("longform_16x9") == LONGFORM_16X9
    assert get_format_profile("longform_16x9").width == 1920
    assert get_format_profile("longform_16x9").height == 1080
    assert normalize_output_format("longform_16x9") == "longform_16x9"
    assert clamp_duration_for_format(999, "shorts_9x16") == 180
    assert clamp_duration_for_format(60, "longform_16x9") == 180
    assert clamp_duration_for_format(360, "longform_16x9") == 360
    with pytest.raises(ValueError):
        normalize_output_format("square_1x1")


def test_ass_captions_adapt_resolution_and_margins():
    segs = [{"start": 0.0, "end": 2.0, "text": "Testing aspect aware captions"}]
    short_ass = build_ass_from_segments(segs, play_res_x=1080, play_res_y=1920, margin_v=340, font_size=72)
    wide_ass = build_ass_from_segments(segs, play_res_x=1920, play_res_y=1080, margin_v=68, font_size=50)
    assert "PlayResX: 1080" in short_ass and "PlayResY: 1920" in short_ass
    assert "PlayResX: 1920" in wide_ass and "PlayResY: 1080" in wide_ass
    assert ",340,1" in short_ass
    assert ",68,1" in wide_ass


def test_autopilot_pitch_accepts_longform_output_format(client, owner_headers, seeded_channel):
    resp = client.post(
        "/api/v1/autopilot/pitch",
        headers=owner_headers,
        json={
            "seed_theme": "History of Underwater Cables",
            "output_format": "longform_16x9",
            "target_duration_sec": 300,
            "use_mock": True,
        },
    )
    assert resp.status_code == 201
    prod_id = resp.json()["production_id"]
    detail = client.get(f"/api/v1/productions/{prod_id}", headers=owner_headers)
    assert detail.status_code == 200
    prod_data = detail.json()["production"]
    assert prod_data["output_format"] == "longform_16x9"
    assert prod_data["target_duration_sec"] == 300


def test_longform_16x9_full_ffmpeg_render_and_qa(db_session, seeded_channel, test_settings):
    if shutil.which(test_settings.ffmpeg_bin) is None:
        pytest.skip("FFmpeg binary not installed on host PATH")

    prod = Production(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        title="Long-Form 16:9 Render Test",
        working_topic="Widescreen documentary assembly",
        output_format="longform_16x9",
        target_duration_sec=180,
    )
    db_session.add(prod)
    db_session.commit()

    ResearchWorker(db_session, use_mock=True).run(prod)
    script = ScriptwriterWorker(db_session, use_mock=True).generate_script(prod, seeded_channel)
    sb, scenes = VisualDirectorWorker(db_session, use_mock=True).create_storyboard(prod, seeded_channel, script)
    assert all(s.aspect_ratio == "16:9" for s in scenes)

    VideoGenerationWorker(db_session, settings=test_settings, use_mock=True).run_for_production(prod, sb.id)
    audio = AudioWorker(db_session, settings=test_settings, use_mock=True).generate_narration(prod, seeded_channel, script)
    cap_asset, _ = CaptionWorker(db_session, settings=test_settings).generate_captions(
        prod, script, audio, use_faster_whisper=False
    )
    ass_text = CaptionWorker(db_session, settings=test_settings).storage.read_bytes(cap_asset.storage_key).decode("utf-8")
    assert "PlayResX: 1920" in ass_text and "PlayResY: 1080" in ass_text

    final_asset, thumb_asset = EditingWorker(db_session, settings=test_settings).assemble_production(
        prod, sb.id, audio, cap_asset
    )
    assert final_asset.width == 1920 and final_asset.height == 1080
    assert thumb_asset.width == 1920 and thumb_asset.height == 1080

    report = QualityAssuranceWorker(db_session, settings=test_settings).inspect(prod)
    assert report.technical_checks["dimensions_match_format"] is True
    assert report.technical_checks["target_dimensions"] == "1920x1080"
    assert report.technical_checks["output_format"] == "longform_16x9"
