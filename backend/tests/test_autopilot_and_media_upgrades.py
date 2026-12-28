"""Tests for 2-step Autopilot workflow, Gemini free-tier fallback cascade, Editorial draft filtering, & SFX/Audio."""

from decimal import Decimal
import shutil
from types import SimpleNamespace
from uuid import UUID

from sqlalchemy import select

from app.core.state_machine import ProductionState
from app.db.models import (
    AssetRights,
    AuditLog,
    ContentIdea,
    MediaAsset,
    Production,
    ProductionJob,
    ScriptVersion,
)
from app.providers.free_media import FreeMediaProvider
from app.providers.gemini_llm import GeminiLLMProvider
from app.workers.editing_worker import EditingWorker, compute_transition_cut_offsets
from app.workers.editorial_worker import EditorialIntelligenceWorker
from app.workers.music_fetcher import RoyaltyFreeMusicFetcher
from app.workers.orchestrator import ProductionOrchestrator
from app.workers.research_worker import ResearchWorker
from tests.conftest import OWNER_ID


def test_gemini_llm_cascades_to_fallback_model_on_daily_quota_429(test_settings, monkeypatch):
    """When primary model hits daily RPD quota 429, GeminiLLMProvider cascades without hanging on retries."""
    test_settings.google_api_key = "test-fake-key"
    test_settings.gemini_text_model = "gemini-3.5-flash"
    test_settings.gemini_fallback_models = "gemini-3.5-flash-lite,gemini-2.5-flash"
    called_models: list[str] = []

    class _FakeModels:
        def generate_content(self, model, **kwargs):
            called_models.append(model)
            if model == "gemini-3.5-flash":
                raise RuntimeError(
                    "429 RESOURCE_EXHAUSTED: generativelanguage.googleapis.com/generate_content_free_tier_requests, limit: 20, per day"
                )
            return SimpleNamespace(
                text='{"ok": true}',
                usage_metadata=SimpleNamespace(prompt_token_count=90, candidates_token_count=45),
            )

    monkeypatch.setattr(
        "app.providers.gemini_llm.build_genai_client",
        lambda _cfg: SimpleNamespace(models=_FakeModels()),
    )

    provider = GeminiLLMProvider(settings=test_settings, max_retries=3, base_backoff_sec=5.0)
    res = provider.generate(prompt="hello", response_schema={"properties": {"ok": {"type": "boolean"}}})
    assert called_models == ["gemini-3.5-flash", "gemini-3.5-flash-lite"]
    assert res.model == "gemini-3.5-flash-lite"
    assert res.parsed_json == {"ok": True}


def test_editorial_worker_ignores_failed_and_cancelled_drafts(db_session, seeded_channel):
    """Retrying a failed/cancelled topic must NOT trigger overlap self-sabotage against dead runs."""
    dead_failed = Production(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        title="The 1933 Plot to Overthrow the American President",
        working_topic="The 1933 Business Plot congressional testimony by Smedley Butler",
        state=ProductionState.FAILED.value,
    )
    dead_cancelled = Production(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        title="The 1933 Plot to Overthrow the American President",
        working_topic="The 1933 Business Plot congressional testimony by Smedley Butler",
        state=ProductionState.CANCELLED.value,
    )
    new_prod = Production(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        title="The 1933 Plot to Overthrow the American President",
        working_topic="The 1933 Business Plot congressional testimony by Smedley Butler",
        state=ProductionState.EDITORIAL_EVALUATION.value,
    )
    db_session.add_all([dead_failed, dead_cancelled, new_prod])
    db_session.commit()

    ResearchWorker(db_session, use_mock=True).run(new_prod)
    assessment = EditorialIntelligenceWorker(db_session, use_mock=True).evaluate(new_prod, seeded_channel)
    assert "overlap" not in assessment.rationale.lower()
    assert assessment.breakdown["distinction_from_previous"] > 2.0


def test_two_step_autopilot_pitch_and_approve_script_skips_storyboard_pause(
    client, owner_headers, db_session, seeded_channel, monkeypatch
):
    """Autopilot pauses ONCE after Script for owner approval, then approve-script completes autonomously to AWAITING_PRODUCTION_APPROVAL."""
    if shutil.which("ffmpeg") is None:
        # On hosts without FFmpeg binary (Linux Docker runs the real FFmpeg render), simulate assembled outputs
        def _fake_assemble(self, prod_obj, sb_id, audio_asset, cap_asset=None):
            r = AssetRights(
                owner_user_id=OWNER_ID,
                source_type="channel_owned",
                license_name="Mock Master",
                commercial_use_allowed=True,
            )
            self.db.add(r)
            self.db.flush()
            fv = MediaAsset(
                owner_user_id=OWNER_ID,
                production_id=prod_obj.id,
                rights_id=r.id,
                asset_type="final_video",
                storage_backend="local",
                storage_key="mock_final.mp4",
                mime_type="video/mp4",
                width=1080,
                height=1920,
                fps=Decimal("30.00"),
                codec_video="h264",
                codec_audio="aac",
                duration_sec=Decimal("45.0"),
            )
            th = MediaAsset(
                owner_user_id=OWNER_ID,
                production_id=prod_obj.id,
                rights_id=r.id,
                asset_type="thumbnail",
                storage_backend="local",
                storage_key="mock_thumb.png",
                mime_type="image/png",
                width=1080,
                height=1920,
                model="bold_cover_variant",
            )
            self.db.add_all([fv, th])
            self.db.flush()
            prod_obj.final_video_asset_id = fv.id
            prod_obj.thumbnail_asset_id = th.id
            prod_obj.actual_duration_sec = Decimal("45.0")
            self.db.commit()
            return fv, th

        monkeypatch.setattr(EditingWorker, "assemble_production", _fake_assemble)

    seeded_channel.require_storyboard_approval = True
    idea = ContentIdea(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        title="Operation Acoustic Kitty",
        topic="The 1960s CIA covert surveillance experiment",
        editorial_angle="Inspect declassified budget memos vs actual field outcome",
        source_type="ai_suggested",
        status="draft",
    )
    db_session.add(idea)
    db_session.commit()

    # 1) Autopilot pitch enqueues job with autopilot=True and optional pause_at_script=True
    p_resp = client.post(
        "/api/v1/autopilot/pitch",
        headers=owner_headers,
        json={"use_mock": True, "pause_at_script": True},
    )
    assert p_resp.status_code == 201
    prod_id = UUID(p_resp.json()["production_id"])
    job_id = UUID(p_resp.json()["job_id"])

    ProductionOrchestrator(db_session).execute_job(job_id)
    prod = db_session.get(Production, prod_id)
    assert prod is not None
    assert prod.state == ProductionState.AWAITING_OWNER_ACTION.value
    assert (prod.paused_reason or "").startswith("SCRIPT_APPROVAL")

    # Verify inbox reports it cleanly under scripts_to_approve
    inbox = client.get("/api/v1/autopilot/inbox", headers=owner_headers).json()
    assert any(c["id"] == str(prod.id) and c["script"] is not None for c in inbox["scripts_to_approve"])

    # 2) Owner approves & tweaks script -> skips storyboard pause and runs autonomously through QA!
    a_resp = client.post(
        f"/api/v1/productions/{prod.id}/approve-script",
        headers=owner_headers,
        json={
            "title": "Operation Acoustic Kitty (Edited)",
            "hook": "The CIA spent millions wiring a live cat as a walking bug.",
            "use_mock": True,
        },
    )
    assert a_resp.status_code == 200
    assert a_resp.json()["script_version"] == 2
    job2_id = UUID(a_resp.json()["job_id"])

    ProductionOrchestrator(db_session).execute_job(job2_id)
    db_session.refresh(prod)
    assert prod.title == "Operation Acoustic Kitty (Edited)"
    assert prod.state == ProductionState.AWAITING_PRODUCTION_APPROVAL.value
    assert prod.paused_reason is None
    assert prod.final_video_asset_id is not None

    audit = db_session.scalar(
        select(AuditLog).where(
            AuditLog.resource_id == str(prod.id),
            AuditLog.action == "script_approved_for_autopilot",
        )
    )
    assert audit is not None


def test_wikimedia_audio_video_license_filtering_and_sfx_cut_offsets(monkeypatch, db_session):
    """Wikimedia Audio/Video filters NC/ND licenses strictly, and SFX cut offsets match xfade seams."""
    offsets = compute_transition_cut_offsets([5.0, 5.0, 5.0, 5.0], xfade_duration_sec=0.3)
    assert offsets == [4.7, 9.4, 14.1]

    fake_audio_pages = {
        "pages": {
            "1": {
                "pageid": 1,
                "index": 0,
                "title": "File:NonCommercialSong.mp3",
                "imageinfo": [
                    {
                        "url": "https://upload.wikimedia.org/noncommercial.mp3",
                        "mime": "audio/mpeg",
                        "size": 900000,
                        "extmetadata": {"LicenseShortName": {"value": "CC BY-NC 4.0"}},
                    }
                ],
            },
            "2": {
                "pageid": 2,
                "index": 1,
                "title": "File:ClearedSuspense.mp3",
                "imageinfo": [
                    {
                        "url": "https://upload.wikimedia.org/cleared_suspense.mp3",
                        "mime": "audio/mpeg",
                        "size": 1200000,
                        "extmetadata": {
                            "LicenseShortName": {"value": "CC BY 4.0"},
                            "Artist": {"value": "Audionautix"},
                        },
                    }
                ],
            },
        }
    }

    class _MockResp:
        def __init__(self, payload):
            self._payload = payload

        def raise_for_status(self):
            return None

        def json(self):
            return {"query": self._payload}

    monkeypatch.setattr("app.workers.music_fetcher.httpx.get", lambda *a, **kw: _MockResp(fake_audio_pages))
    tracks = RoyaltyFreeMusicFetcher(db_session, use_mock=False).search_wikimedia_tracks("dark suspense", limit=5)
    assert len(tracks) == 1
    assert tracks[0]["title"] == "ClearedSuspense"
    assert tracks[0]["license"] == "by"
    assert tracks[0]["attribution"] is not None

    # Verify Wikimedia Video rejects small/NC clips and returns stock_video when valid
    fake_video_pages = {
        "pages": {
            "1": {
                "index": 0,
                "title": "File:ArchiveCapitol.webm",
                "imageinfo": [
                    {
                        "url": "https://upload.wikimedia.org/archive.webm",
                        "mime": "video/webm",
                        "size": 2500000,
                        "width": 720,
                        "height": 480,
                        "extmetadata": {"LicenseShortName": {"value": "Public domain"}},
                    }
                ],
            }
        }
    }

    class _MockVidResp:
        def __init__(self, payload=None, content=b""):
            self._payload = payload
            self.content = content
            self.headers = {"content-type": "video/webm"}

        def raise_for_status(self):
            return None

        def json(self):
            return {"query": self._payload}

    def _mock_get(url, **kw):
        if "api.php" in url:
            return _MockVidResp(payload=fake_video_pages)
        return _MockVidResp(content=b"WEBM" * 15000)

    monkeypatch.setattr("app.providers.free_media.httpx.get", _mock_get)
    vid_res = FreeMediaProvider()._try_wikimedia_video(["Capitol archive"])
    assert vid_res is not None
    assert vid_res.asset_type == "stock_video"
    assert vid_res.source_type == "public_domain"


def test_qa_worker_checks_only_latest_storyboard_scenes(db_session, seeded_channel, test_settings):
    """When a production has multiple Storyboard versions (v1 abandoned + v2 active), QA inspects only v2 scenes."""
    from app.db.models import ProductionScene, QualityReport, ResearchSource, Storyboard
    from app.workers.qa_worker import QualityAssuranceWorker

    rights = AssetRights(
        owner_user_id=OWNER_ID,
        source_type="channel_owned",
        license_name="OK",
        commercial_use_allowed=True,
    )
    db_session.add(rights)
    db_session.flush()

    prod = Production(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        title="Multi Storyboard QA Test",
        working_topic="Testing QA active storyboard filter",
        originality_score=Decimal("88.0"),
        editorial_verdict="approved",
    )
    db_session.add(prod)
    db_session.flush()

    fv = MediaAsset(
        owner_user_id=OWNER_ID,
        production_id=prod.id,
        rights_id=rights.id,
        asset_type="final_video",
        storage_backend="r2",
        storage_key="final.mp4",
        mime_type="video/mp4",
        width=1080,
        height=1920,
        duration_sec=Decimal("45.0"),
        codec_video="h264",
        codec_audio="aac",
    )
    cap = MediaAsset(
        owner_user_id=OWNER_ID,
        production_id=prod.id,
        rights_id=rights.id,
        asset_type="captions_ass",
        storage_backend="r2",
        storage_key="caps.ass",
        mime_type="text/plain",
    )
    sc_img = MediaAsset(
        owner_user_id=OWNER_ID,
        production_id=prod.id,
        rights_id=rights.id,
        asset_type="scene_image",
        storage_backend="r2",
        storage_key="sc1.jpg",
        mime_type="image/jpeg",
        provider="wikimedia_commons",
    )
    src = ResearchSource(
        owner_user_id=OWNER_ID,
        production_id=prod.id,
        title="Archive Doc",
        url="https://archives.gov/doc",
        source_tier="primary",
        summary="Primary source",
    )
    sv = ScriptVersion(
        owner_user_id=OWNER_ID,
        production_id=prod.id,
        version_number=1,
        hook="H",
        context="C",
        development="D",
        supporting_facts="F",
        conclusion="L",
        full_narration="Full script narration.",
        estimated_duration_sec=Decimal("45.0"),
        is_active=True,
    )
    sb1 = Storyboard(owner_user_id=OWNER_ID, production_id=prod.id, script_version_id=sv.id, version_number=1)
    sb2 = Storyboard(owner_user_id=OWNER_ID, production_id=prod.id, script_version_id=sv.id, version_number=2)
    db_session.add_all([fv, cap, sc_img, src, sv, sb1, sb2])
    db_session.flush()
    prod.final_video_asset_id = fv.id
    prod.captions_asset_id = cap.id

    # v1 pending/missing scene MUST be ignored; v2 ready scene MUST pass
    db_session.add(
        ProductionScene(
            owner_user_id=OWNER_ID,
            production_id=prod.id,
            storyboard_id=sb1.id,
            scene_number=1,
            duration_sec=Decimal("5.0"),
            narrative_purpose="Old",
            visual_description="Old",
            generation_prompt="Old",
            camera_direction="zoom_in",
            narration_segment="Old",
            visual_type="ai_image",
            status="pending",
        )
    )
    db_session.add(
        ProductionScene(
            owner_user_id=OWNER_ID,
            production_id=prod.id,
            storyboard_id=sb2.id,
            scene_number=1,
            duration_sec=Decimal("5.0"),
            narrative_purpose="Active",
            visual_description="Active",
            generation_prompt="Active",
            camera_direction="zoom_in",
            narration_segment="Active",
            visual_type="ai_image",
            status="ready",
            selected_asset_id=sc_img.id,
        )
    )
    db_session.commit()

    report: QualityReport = QualityAssuranceWorker(db_session, settings=test_settings).inspect(prod)
    assert report.overall_passed is True
    assert report.technical_checks["all_scenes_present"] is True
    assert report.technical_checks["visual_breakdown"]["missing"] == 0
