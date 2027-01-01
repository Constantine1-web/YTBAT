"""EPIC 2 multi-format output profile tests: versioned immutable snapshots, 180-1800s envelope, and 1920x1080 render."""

import copy
import shutil

import pytest

from app.core.formats import (
    FORMAT_PROFILE_VERSION,
    LONGFORM_16X9,
    SHORTS_9X16,
    clamp_duration_for_format,
    get_format_profile,
    normalize_output_format,
    resolve_production_format,
    serialize_format_snapshot,
    validate_duration_for_format,
)
from app.db.models import ContentIdea, Production
from app.workers.audio_worker import AudioWorker
from app.workers.caption_worker import CaptionWorker, build_ass_from_segments
from app.workers.editing_worker import EditingWorker
from app.workers.qa_worker import QualityAssuranceWorker
from app.workers.research_worker import ResearchWorker
from app.workers.scriptwriter import ScriptwriterWorker
from app.workers.video_worker import VideoGenerationWorker
from app.workers.visual_director import VisualDirectorWorker
from tests.conftest import OWNER_ID


def test_format_profiles_and_validation():
    assert get_format_profile(None) == SHORTS_9X16
    assert get_format_profile("shorts_9x16").width == 1080
    assert get_format_profile("shorts_9x16").height == 1920
    assert get_format_profile("longform_16x9") == LONGFORM_16X9
    assert get_format_profile("longform_16x9").width == 1920
    assert get_format_profile("longform_16x9").height == 1080
    assert get_format_profile("longform_16x9").max_duration_sec == 1800
    assert normalize_output_format("longform_16x9") == "longform_16x9"
    assert clamp_duration_for_format(999, "shorts_9x16") == 180
    assert clamp_duration_for_format(60, "longform_16x9") == 180
    assert clamp_duration_for_format(1800, "longform_16x9") == 1800
    assert clamp_duration_for_format(3600, "longform_16x9") == 1800
    assert validate_duration_for_format(1800, "longform_16x9") == 1800
    with pytest.raises(ValueError):
        validate_duration_for_format(1801, "longform_16x9")
    with pytest.raises(ValueError):
        validate_duration_for_format(179, "longform_16x9")
    with pytest.raises(ValueError):
        validate_duration_for_format(181, "shorts_9x16")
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


def test_autopilot_pitch_enforces_duration_and_freezes_snapshot(client, owner_headers, seeded_channel):
    # Invalid long-form duration (>1800s or <180s) and invalid short (>180s) rejected with 422
    bad_lf = client.post(
        "/api/v1/autopilot/pitch",
        headers=owner_headers,
        json={"seed_theme": "Too long", "output_format": "longform_16x9", "target_duration_sec": 1801, "use_mock": True},
    )
    assert bad_lf.status_code == 422

    bad_short = client.post(
        "/api/v1/autopilot/pitch",
        headers=owner_headers,
        json={"seed_theme": "Too long short", "output_format": "shorts_9x16", "target_duration_sec": 240, "use_mock": True},
    )
    assert bad_short.status_code == 422

    resp = client.post(
        "/api/v1/autopilot/pitch",
        headers=owner_headers,
        json={
            "seed_theme": "History of Underwater Cables",
            "output_format": "longform_16x9",
            "target_duration_sec": 1800,
            "use_mock": True,
        },
    )
    assert resp.status_code == 201
    prod_id = resp.json()["production_id"]
    detail = client.get(f"/api/v1/productions/{prod_id}", headers=owner_headers)
    assert detail.status_code == 200
    prod_data = detail.json()["production"]
    assert prod_data["output_format"] == "longform_16x9"
    assert prod_data["target_duration_sec"] == 1800
    assert prod_data["format_profile_version"] == FORMAT_PROFILE_VERSION
    assert prod_data["format_config_snapshot"]["width"] == 1920
    assert prod_data["format_config_snapshot"]["max_duration_sec"] == 1800
    assert prod_data["renderer_metadata"] == {}


def test_channel_default_change_does_not_mutate_existing_snapshot(client, db_session, owner_headers, seeded_channel):
    # Create an existing Short while channel default is shorts_9x16
    r_old = client.post(
        "/api/v1/autopilot/pitch",
        headers=owner_headers,
        json={"seed_theme": "Frozen Short", "output_format": "shorts_9x16", "use_mock": True},
    )
    assert r_old.status_code == 201
    old_id = r_old.json()["production_id"]

    # Switch channel default to longform_16x9 / 600s
    put_ch = client.put(
        "/api/v1/channel",
        headers=owner_headers,
        json={
            "channel_name": seeded_channel.channel_name,
            "niche": seeded_channel.niche,
            "target_audience": seeded_channel.target_audience,
            "editorial_direction": seeded_channel.editorial_direction,
            "default_output_format": "longform_16x9",
            "default_duration_target_sec": 600,
        },
    )
    assert put_ch.status_code == 200

    # Existing production snapshot MUST stay frozen at shorts_9x16
    old_det = client.get(f"/api/v1/productions/{old_id}", headers=owner_headers).json()["production"]
    assert old_det["output_format"] == "shorts_9x16"
    assert old_det["format_config_snapshot"]["width"] == 1080
    assert old_det["format_config_snapshot"]["max_duration_sec"] == 180

    # New production started from an idea inherits the new channel default
    idea = ContentIdea(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        title="Long-Form Idea",
        topic="Deep sea fiber optics",
        status="draft",
    )
    db_session.add(idea)
    db_session.commit()
    r_new = client.post(f"/api/v1/ideas/{idea.id}/start-production?use_mock=true", headers=owner_headers)
    assert r_new.status_code == 201
    new_det = client.get(f"/api/v1/productions/{r_new.json()['production_id']}", headers=owner_headers).json()["production"]
    assert new_det["output_format"] == "longform_16x9"
    assert new_det["target_duration_sec"] == 600
    assert new_det["format_config_snapshot"]["width"] == 1920


def test_custom_snapshot_reproducibility():
    snap = serialize_format_snapshot("longform_16x9")
    snap["profile_version"] = "0.9.0"
    snap["ass_font_size"] = 44
    prod = type("P", (), {"output_format": "shorts_9x16", "format_config_snapshot": snap})()
    resolved = resolve_production_format(prod)
    assert resolved.profile_version == "0.9.0"
    assert resolved.width == 1920
    assert resolved.ass_font_size == 44


def test_longform_16x9_full_ffmpeg_render_and_qa(db_session, seeded_channel, test_settings):
    if shutil.which(test_settings.ffmpeg_bin) is None:
        pytest.skip("FFmpeg binary not installed on host PATH")

    frozen_snap = serialize_format_snapshot("longform_16x9")
    snap_before = copy.deepcopy(frozen_snap)
    prod = Production(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        title="Long-Form 16:9 Render Test",
        working_topic="Widescreen documentary assembly",
        output_format="longform_16x9",
        format_profile_version=FORMAT_PROFILE_VERSION,
        format_config_snapshot=frozen_snap,
        renderer_metadata={},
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

    # format_config_snapshot stays untouched while renderer_metadata captures per-render facts
    db_session.refresh(prod)
    assert prod.format_config_snapshot == snap_before
    assert prod.renderer_metadata["last_render_mode"] == "full_render"
    assert prod.renderer_metadata["width"] == 1920
    assert prod.renderer_metadata["height"] == 1080

    report = QualityAssuranceWorker(db_session, settings=test_settings).inspect(prod)
    assert report.technical_checks["dimensions_match_format"] is True
    assert report.technical_checks["target_dimensions"] == "1920x1080"
    assert report.technical_checks["output_format"] == "longform_16x9"
    assert report.technical_checks["format_profile_version"] == FORMAT_PROFILE_VERSION
