"""Epic 3 tests: script-guided Whisper alignment, fast caption re-burn, two-lane queue, and webhook alerts."""

import shutil
import socket

import httpx
import pytest

from app.config import Settings
from app.core.notifications import send_alert_webhook, validate_webhook_url
from app.db.models import MediaAsset, Production
from app.queue.postgres_queue import PostgresJobQueue, resolve_job_lane
from app.workers.audio_worker import AudioWorker
from app.workers.caption_worker import CaptionWorker, align_whisper_words_to_script
from app.workers.editing_worker import EditingWorker
from app.workers.research_worker import ResearchWorker
from app.workers.scriptwriter import ScriptwriterWorker
from app.workers.video_worker import VideoGenerationWorker
from app.workers.visual_director import VisualDirectorWorker
from tests.conftest import OWNER_ID


def test_script_guided_whisper_alignment_fixes_phonetic_slips():
    whisper_words = [
        {"word": "The", "start": 0.0, "end": 0.2},
        {"word": "wailing", "start": 0.2, "end": 0.65},
        {"word": "ship", "start": 0.65, "end": 0.95},
        {"word": "vanished", "start": 0.95, "end": 1.4},
        {"word": "near", "start": 1.4, "end": 1.6},
        {"word": "Sandy", "start": 1.6, "end": 1.9},
        {"word": "Ireland.", "start": 1.9, "end": 2.3},
    ]
    script_text = "The whaling ship vanished near Sandy Island."
    aligned = align_whisper_words_to_script(whisper_words, script_text)
    assert [w["word"] for w in aligned] == ["The", "whaling", "ship", "vanished", "near", "Sandy", "Island."]
    assert aligned[1]["start"] == 0.2 and aligned[1]["end"] == 0.65


def test_two_lane_queue_routes_and_prioritizes_fast_lane(db_session, seeded_channel):
    assert resolve_job_lane("poll_youtube_processing") == "fast"
    assert resolve_job_lane("rebuild_captions") == "fast"
    assert resolve_job_lane("regenerate_scene") == "fast"
    assert resolve_job_lane("run_pipeline") == "render"
    assert resolve_job_lane("rebuild_edit") == "render"

    prod = Production(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        title="Lane Test",
        working_topic="Two-lane queue",
    )
    db_session.add(prod)
    db_session.commit()

    q = PostgresJobQueue(db_session)
    render_job = q.enqueue(OWNER_ID, "run_pipeline", {}, production_id=prod.id)
    fast_job = q.enqueue(OWNER_ID, "rebuild_captions", {}, production_id=prod.id)
    assert render_job.lane == "render"
    assert fast_job.lane == "fast"

    # Unfiltered worker claims fast lane FIRST ahead of older render job
    claimed1 = q.claim_next("worker-1")
    assert claimed1 is not None and claimed1.id == fast_job.id

    # Dedicated render worker skips fast and picks render
    claimed2 = q.claim_next("worker-2", lane="render")
    assert claimed2 is not None and claimed2.id == render_job.id


def test_fast_caption_only_reburn_uses_cached_clean_master(db_session, seeded_channel, test_settings):
    if shutil.which(test_settings.ffmpeg_bin) is None:
        pytest.skip("FFmpeg binary not installed on host PATH")

    prod = Production(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        title="Fast Reburn Test",
        working_topic="Cached clean master",
    )
    db_session.add(prod)
    db_session.commit()

    ResearchWorker(db_session, use_mock=True).run(prod)
    script = ScriptwriterWorker(db_session, use_mock=True).generate_script(prod, seeded_channel)
    sb, _ = VisualDirectorWorker(db_session, use_mock=True).create_storyboard(prod, seeded_channel, script)
    VideoGenerationWorker(db_session, settings=test_settings, use_mock=True).run_for_production(prod, sb.id)
    audio = AudioWorker(db_session, settings=test_settings, use_mock=True).generate_narration(prod, seeded_channel, script)
    cap_worker = CaptionWorker(db_session, settings=test_settings)
    cap_asset, segs = cap_worker.generate_captions(prod, script, audio, use_faster_whisper=False)

    editor = EditingWorker(db_session, settings=test_settings)
    first_final, _ = editor.assemble_production(prod, sb.id, audio, cap_asset)
    clean_masters = (
        db_session.query(MediaAsset).filter_by(production_id=prod.id, asset_type="clean_master").all()
    )
    assert len(clean_masters) == 1

    # Update captions & re-burn ONLY onto cached clean master
    segs[0]["text"] = "FAST UPDATED HOOK"
    updated_cap = cap_worker.update_captions_text(prod, segs)
    rebuilt_final = editor.rebuild_captions_only(prod, updated_cap)
    assert rebuilt_final is not None
    assert rebuilt_final.id != first_final.id
    assert rebuilt_final.width == first_final.width and rebuilt_final.height == first_final.height
    assert prod.final_video_asset_id == rebuilt_final.id


def test_webhook_blocks_private_and_posts_valid_https(monkeypatch):
    with pytest.raises(ValueError):
        validate_webhook_url("http://hooks.example.com/alert")
    with pytest.raises(ValueError):
        validate_webhook_url("https://127.0.0.1/alert")

    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda host, port, proto=0: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))],
    )
    captured = {}

    class _FakeResp:
        status_code = 200

    def _fake_post(url, json=None, timeout=5.0, follow_redirects=False):
        captured["url"] = url
        captured["json"] = json
        captured["follow_redirects"] = follow_redirects
        return _FakeResp()

    monkeypatch.setattr(httpx, "post", _fake_post)
    cfg = Settings(alert_webhook_url="https://hooks.example.com/ytbat")
    ok = send_alert_webhook("render_ready", "Short Ready", "Check review queue", settings=cfg)
    assert ok is True
    assert captured["follow_redirects"] is False
    assert captured["json"]["event"] == "render_ready"
    assert "Short Ready" in captured["json"]["content"]
