"""Comprehensive zero-cost tests for all 5 production upgrades, strict schemas, and bug fixes."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
from types import SimpleNamespace

import pytest

from app.core.state_machine import ProductionState, validate_transition
from app.db.models import (
    AssetRights,
    ChannelProfile,
    ContentIdea,
    MediaAsset,
    Production,
    ScriptVersion,
    VideoAnalyticsSnapshot,
)
from app.providers.interfaces import LLMResult
from app.providers.mocks import MockLLMProvider
from app.providers.storage_local import LocalStorageProvider
from app.schemas.llm_outputs import (
    OriginalityScorecardOutput,
    ScriptOutput,
    StoryboardOutput,
    TopicSuggestionsOutput,
)
from app.workers.audio_worker import AudioWorker, build_sidechain_mix_filter
from app.workers.caption_worker import (
    DEFAULT_ASS_MARGIN_V,
    CaptionWorker,
    build_ass_from_segments,
    build_word_beats,
    parse_captions_to_segments,
    synthesize_word_timings,
)
from app.workers.content_director import ContentDirectorWorker
from app.workers.editing_worker import (
    build_ken_burns_filter,
    build_xfade_filtergraph,
    compute_synced_scene_durations,
    resolve_motion_preset,
)
from app.workers.editorial_worker import EditorialIntelligenceWorker
from app.workers.music_fetcher import derive_music_mood_query
from app.workers.policy_scanner import scan_production_policy_risk
from app.workers.research_worker import ResearchWorker, extract_search_queries
from app.workers.scriptwriter import ScriptwriterWorker
from app.workers.visual_director import VisualDirectorWorker
from app.youtube.analytics import YouTubeAnalyticsService
from app.youtube.client import MockYouTubeAPIClient, YouTubeService
from tests.conftest import OWNER_ID


def test_ass_word_beats_karaoke_safe_zone_and_roundtrip():
    words = synthesize_word_timings("Declassified Pentagon memos revealed a shocking 1962 proposal.", 0.0, 4.0)
    beats = build_word_beats(words, max_words=3, max_chars=24)
    assert len(beats) >= 2
    assert all(1 <= len(b["words"]) <= 4 for b in beats)

    ass_text = build_ass_from_segments(beats)
    assert "PlayResX: 1080" in ass_text
    assert "PlayResY: 1920" in ass_text
    assert f",{DEFAULT_ASS_MARGIN_V},1" in ass_text
    assert "&H0015CCFF&" in ass_text  # active-word highlight tag
    assert "Comment: 0," in ass_text
    assert ",BEAT," in ass_text

    # Lossless round-trip returns beat count (NOT duplicated per-word Dialogue lines)
    parsed = parse_captions_to_segments(ass_text)
    assert len(parsed) == len(beats)
    assert parsed[0]["text"] == beats[0]["text"]


def test_synced_scene_durations_ken_burns_xfade_and_sidechain_filter():
    planned = [6.0, 7.0, 7.0, 7.0]
    audio_dur = 42.5
    xfade = 0.30
    synced = compute_synced_scene_durations(planned, audio_duration_sec=audio_dur, xfade_duration_sec=xfade)
    assert len(synced) == 4
    stitched_dur = sum(synced) - (len(synced) - 1) * xfade
    # Must cover full narration + tail pad without clipping
    assert stitched_dur >= audio_dur + 0.30

    assert resolve_motion_preset("zoom_out", 0) == "zoom_out"
    assert resolve_motion_preset("pan across ridge", 1) == "pan_right"
    assert resolve_motion_preset("vertical tilt reveal", 2) == "tilt_up"
    assert resolve_motion_preset("", 0) != resolve_motion_preset("", 1)

    kb_zoom = build_ken_burns_filter("zoom_in", 150)
    kb_pan = build_ken_burns_filter("pan_left", 150)
    assert "scale=1152:2048" in kb_zoom and "s=1080x1920:fps=30" in kb_zoom
    assert "(1-on/" in kb_pan

    xf = build_xfade_filtergraph(synced, ["crossfade", "slide_left", "fade_black"], xfade_duration_sec=0.30)
    assert "fps=30,settb=1/30000,format=yuv420p" in xf
    assert "xfade=transition=fade:" in xf
    assert "xfade=transition=slideleft:" in xf
    assert "xfade=transition=fadeblack:" in xf
    assert "[vout]" in xf

    mix = build_sidechain_mix_filter(42.5)
    assert "asplit=2[vo][sc]" in mix
    assert "afade=t=in:" in mix
    assert "afade=t=out:" in mix
    assert "sidechaincompress=" in mix
    assert "loudnorm=I=-14:TP=-1.5:LRA=11" in mix


def test_policy_scanner_inspects_reusable_library_music_via_production_music_asset_id(
    client, owner_headers, db_session, seeded_channel
):
    """Regression test: reusable library music (production_id=None) linked via production.music_asset_id MUST be scanned."""
    rights = AssetRights(
        owner_user_id=OWNER_ID,
        source_type="explicitly_licensed",
        licensor_name="Freesound Composer",
        license_name="CC-BY-4.0",
        attribution_required=True,
        attribution_text='"Covert Drone" by Freesound Composer (CC-BY 4.0)',
        commercial_use_allowed=True,
        evidence_metadata={"provider": "openverse", "source": "freesound", "content_id_risk": "medium"},
    )
    db_session.add(rights)
    db_session.flush()

    library_track = MediaAsset(
        owner_user_id=OWNER_ID,
        production_id=None,  # Reusable channel library asset!
        rights_id=rights.id,
        asset_type="music_track",
        storage_backend="local",
        storage_key="music_library/openverse/reusable_ccby.mp3",
        mime_type="audio/mpeg",
    )
    db_session.add(library_track)
    db_session.flush()

    prod = Production(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        title="Reusable Track Scan Test",
        working_topic="Historical archive documentary",
        proposed_youtube_title="Historical Archive Documentary",
        proposed_youtube_description="No music credit included in this description.",
        music_asset_id=library_track.id,
    )
    db_session.add(prod)
    db_session.commit()

    report = scan_production_policy_risk(db_session, prod)
    assert report["music_risk"] == "medium"
    assert len(report["missing_attributions"]) == 1
    assert any("Content-ID" in f["message"] for f in report["music_flags"])

    # Also verify GET /api/v1/productions/{id} includes the reusable library track & rights for /review display
    detail = client.get(f"/api/v1/productions/{prod.id}", headers=owner_headers).json()
    assert detail["production"]["music_asset_id"] == str(library_track.id)
    assert any(a["id"] == str(library_track.id) and a["rights"]["license_name"] == "CC-BY-4.0" for a in detail["assets"])


def test_dynamic_music_mood_query_adapts_to_channel_script_and_brief(db_session):
    conspiracy_ch = ChannelProfile(
        owner_user_id=OWNER_ID,
        channel_name="Hidden Files",
        niche="Declassified mysteries and conspiracy theories",
        target_audience="Adults",
        editorial_direction="Documentary analysis",
        brand_voice_tone="suspenseful, investigative",
    )
    science_ch = ChannelProfile(
        owner_user_id=OWNER_ID,
        channel_name="Quantum Pulse",
        niche="Space and quantum computing science",
        target_audience="Tech fans",
        editorial_direction="Clear explainers",
        brand_voice_tone="curious, energetic",
    )
    prod_c = Production(
        owner_user_id=OWNER_ID,
        channel_id=conspiracy_ch.id,
        title="Classified 1962 Memo",
        working_topic="Declassified secret covert operation",
    )
    prod_s = Production(
        owner_user_id=OWNER_ID,
        channel_id=science_ch.id,
        title="Quantum Satellites",
        working_topic="Space quantum entanglement satellite links",
    )
    idea_with_hint = ContentIdea(
        owner_user_id=OWNER_ID,
        channel_id=science_ch.id,
        title="Custom Mood",
        topic="Custom",
        brief={"music_mood_query": "cinematic cello"},
    )

    assert derive_music_mood_query(conspiracy_ch, prod_c) == "dark suspense"
    assert derive_music_mood_query(science_ch, prod_s) == "electronic ambient"
    assert derive_music_mood_query(science_ch, prod_s, idea=idea_with_hint) == "cinematic cello"


def test_analytics_feedback_loop_and_strict_schema_forwarding(db_session, seeded_channel, monkeypatch):
    # Seed 2 published productions with distinct analytics performance
    p_high = Production(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        title="Top Performing Short",
        working_topic="High retention hook topic",
        state="PUBLISHED",
        published_youtube_id="yt_high_1",
    )
    p_low = Production(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        title="Low Performing Short",
        working_topic="Slow opening topic",
        state="PUBLISHED",
        published_youtube_id="yt_low_1",
    )
    db_session.add_all([p_high, p_low])
    db_session.flush()

    db_session.add_all(
        [
            ScriptVersion(
                owner_user_id=OWNER_ID,
                production_id=p_high.id,
                version_number=1,
                hook="In 1962, three words in a Pentagon memo almost changed history.",
                context="c",
                development="d",
                supporting_facts="f",
                conclusion="e",
                full_narration="In 1962, three words in a Pentagon memo almost changed history.",
                is_active=True,
            ),
            ScriptVersion(
                owner_user_id=OWNER_ID,
                production_id=p_low.id,
                version_number=1,
                hook="Let us examine an overview of maritime logistics.",
                context="c",
                development="d",
                supporting_facts="f",
                conclusion="e",
                full_narration="Let us examine an overview of maritime logistics.",
                is_active=True,
            ),
            VideoAnalyticsSnapshot(
                owner_user_id=OWNER_ID,
                production_id=p_high.id,
                youtube_video_id="yt_high_1",
                views=18500,
                likes=1420,
                comments=140,
                avg_view_duration_sec=Decimal("44.2"),
                avg_view_percentage=Decimal("88.5"),
            ),
            VideoAnalyticsSnapshot(
                owner_user_id=OWNER_ID,
                production_id=p_low.id,
                youtube_video_id="yt_low_1",
                views=420,
                likes=11,
                comments=1,
                avg_view_duration_sec=Decimal("18.0"),
                avg_view_percentage=Decimal("36.0"),
            ),
        ]
    )
    db_session.commit()

    summary = YouTubeAnalyticsService(db_session).get_channel_performance_summary(OWNER_ID)
    assert summary["has_data"] is True
    assert summary["top_performers"][0]["title"] == "Top Performing Short"
    assert summary["top_performers"][0]["avg_view_percentage"] == 88.5
    assert summary["underperformers"][0]["title"] == "Low Performing Short"

    # Spy on LLM calls across all 4 workers to verify analytics injection & strict Pydantic schemas
    captured: list[tuple[str, object]] = []
    real_mock = MockLLMProvider()

    class SpyLLMProvider:
        provider_name = "mock_gemini"
        model_name = "mock-gemini-flash"
        is_mock = True

        def generate(self, prompt: str, system_instruction: str = "", response_schema=None) -> LLMResult:
            captured.append((prompt, response_schema))
            return real_mock.generate(prompt, system_instruction, response_schema)

    monkeypatch.setattr("app.workers.content_director.get_llm_provider", lambda use_mock=False, **_kw: SpyLLMProvider())
    monkeypatch.setattr("app.workers.editorial_worker.get_llm_provider", lambda use_mock=False, **_kw: SpyLLMProvider())
    monkeypatch.setattr("app.workers.scriptwriter.get_llm_provider", lambda use_mock=False, **_kw: SpyLLMProvider())
    monkeypatch.setattr("app.workers.visual_director.get_llm_provider", lambda use_mock=False, **_kw: SpyLLMProvider())

    ideas = ContentDirectorWorker(db_session, use_mock=True).suggest_topics(OWNER_ID, seeded_channel, count=2)
    assert len(ideas) == 2
    assert "Top Performing Short" in captured[0][0]
    assert "NEVER clone" in captured[0][0]
    assert captured[0][1] is TopicSuggestionsOutput

    prod = Production(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        idea_id=ideas[0].id,
        title=ideas[0].title,
        working_topic=ideas[0].topic,
        target_duration_sec=55,
    )
    db_session.add(prod)
    db_session.commit()

    ResearchWorker(db_session, use_mock=True).run(prod)
    EditorialIntelligenceWorker(db_session, use_mock=True).evaluate(prod, seeded_channel)
    assert captured[1][1] is OriginalityScorecardOutput
    assert "Extracted Factual Claims" in captured[1][0]

    script = ScriptwriterWorker(db_session, use_mock=True).generate_script(prod, seeded_channel)
    assert captured[2][1] is ScriptOutput
    assert "STRICT WORD BUDGET" in captured[2][0]
    assert "Top Performing Short" in captured[2][0]
    assert prod.proposed_youtube_title is not None
    assert len(prod.proposed_tags) >= 3

    VisualDirectorWorker(db_session, use_mock=True).create_storyboard(prod, seeded_channel, script)
    assert captured[3][1] is StoryboardOutput
    assert "CENTER VERTICAL THIRD" in captured[3][0]
    assert "Planned Scene Allocations" in captured[3][0]


def test_research_query_extraction():
    queries = extract_search_queries("Why did Operation Northwoods happen in 1962?")
    assert len(queries) >= 2
    assert any("Operation Northwoods" in q for q in queries)


def test_scheduled_publish_at_enforces_stage_two_gate_and_private_status(
    client, owner_headers, db_session, seeded_channel, test_settings
):
    storage = LocalStorageProvider(test_settings.local_media_directory, test_settings)
    rights = AssetRights(
        owner_user_id=OWNER_ID,
        source_type="channel_owned",
        license_name="Channel master",
        commercial_use_allowed=True,
    )
    db_session.add(rights)
    db_session.flush()
    storage.save_bytes("finals/sched.mp4", b"VALID_MP4_SCHED", "video/mp4")
    vid = MediaAsset(
        owner_user_id=OWNER_ID,
        rights_id=rights.id,
        asset_type="final_video",
        storage_backend="local",
        storage_key="finals/sched.mp4",
        mime_type="video/mp4",
        is_intermediate=False,
    )
    db_session.add(vid)
    db_session.flush()

    prod = Production(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        title="Scheduled Slot Short",
        working_topic="Peak time scheduling",
        state="AWAITING_PRODUCTION_APPROVAL",
        final_video_asset_id=vid.id,
        contains_synthetic_media=True,
    )
    db_session.add(prod)
    db_session.commit()

    future_slot = datetime.now(timezone.utc) + timedelta(hours=6)

    # Cannot schedule before Stage 1 & Stage 2 approvals
    blocked = client.post(
        f"/api/v1/youtube/productions/{prod.id}/publish?use_mock=true",
        headers=owner_headers,
        json={"publish_at": future_slot.isoformat()},
    )
    assert blocked.status_code == 403

    # Stage 1 -> Private upload -> Poll -> Stage 2
    assert (
        client.post(
            f"/api/v1/reviews/{prod.id}/stage-one",
            headers=owner_headers,
            json={"decision": "approved", "contains_synthetic_media": True},
        ).status_code
        == 200
    )
    mock_yt = MockYouTubeAPIClient()
    yt = YouTubeService(db_session, settings=test_settings, api_client=mock_yt)
    yt.upload_private(prod.id, OWNER_ID)
    yt.poll_processing_status(prod.id)

    assert (
        client.post(
            f"/api/v1/reviews/{prod.id}/stage-two",
            headers=owner_headers,
            json={"decision": "approved"},
        ).status_code
        == 200
    )

    # Past timestamp must be rejected (422)
    past_slot = datetime.now(timezone.utc) - timedelta(hours=1)
    bad = client.post(
        f"/api/v1/youtube/productions/{prod.id}/publish?use_mock=true",
        headers=owner_headers,
        json={"publish_at": past_slot.isoformat()},
    )
    assert bad.status_code == 422

    # Valid future publishAt succeeds, keeps privacyStatus="private" per YouTube v3 spec, and moves to SCHEDULED
    sched = yt.publish_public(prod.id, OWNER_ID, publish_at=future_slot)
    assert sched.privacy_status == "private"
    assert sched.scheduled_publish_at is not None
    assert mock_yt.status_updates[0]["status"]["privacyStatus"] == "private"
    assert mock_yt.status_updates[0]["status"]["publishAt"].endswith("Z")
    assert mock_yt.status_updates[0]["status"]["containsSyntheticMedia"] is True

    db_session.refresh(prod)
    assert prod.state == ProductionState.SCHEDULED.value
    assert validate_transition(ProductionState.SCHEDULED, ProductionState.PUBLISHED) == ProductionState.PUBLISHED


def test_smart_thumbnail_picker_endpoint(client, owner_headers, db_session, seeded_channel):
    prod = Production(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        title="Thumbnail Picker Short",
        working_topic="Thumbnails",
    )
    db_session.add(prod)
    db_session.flush()

    rights = AssetRights(
        owner_user_id=OWNER_ID,
        source_type="channel_owned",
        license_name="Generated thumbnails",
        commercial_use_allowed=True,
    )
    db_session.add(rights)
    db_session.flush()

    thumbs: list[MediaAsset] = []
    for label in ("bold_cover_variant", "frame_20pct", "frame_50pct", "frame_75pct"):
        t = MediaAsset(
            owner_user_id=OWNER_ID,
            production_id=prod.id,
            rights_id=rights.id,
            asset_type="thumbnail",
            storage_backend="local",
            storage_key=f"productions/{prod.id}/final/{label}.png",
            mime_type="image/png",
            width=1080,
            height=1920,
            model=label,
            is_intermediate=False,
        )
        db_session.add(t)
        thumbs.append(t)
    db_session.flush()
    prod.thumbnail_asset_id = thumbs[0].id
    db_session.commit()

    detail = client.get(f"/api/v1/productions/{prod.id}", headers=owner_headers).json()
    assert len(detail["candidate_thumbnails"]) == 4
    assert detail["candidate_thumbnails"][0]["model"] == "bold_cover_variant"
    assert detail["candidate_thumbnails"][0]["is_selected"] is True

    # Switch active thumbnail to 50% frame
    pick = client.patch(
        f"/api/v1/productions/{prod.id}/thumbnail",
        headers=owner_headers,
        json={"thumbnail_asset_id": str(thumbs[2].id)},
    )
    assert pick.status_code == 200
    assert pick.json()["thumbnail_asset_id"] == str(thumbs[2].id)

    detail2 = client.get(f"/api/v1/productions/{prod.id}", headers=owner_headers).json()
    selected = [c for c in detail2["candidate_thumbnails"] if c["is_selected"]]
    assert len(selected) == 1 and selected[0]["model"] == "frame_50pct"
