"""Phase 1 P0 Reliability & Security Regression Tests.

Directly closes the test-suite blind spots identified in the Product Reality Audit:
1. google-genai t_schema compatibility for EVERY LLM Pydantic schema.
2. Gemini transient 503/429 retry backoff.
3. Orchestrator retry state recovery (no skipped stages, no FAILED->previous_state corruption).
4. ResearchWorker rollback of uncommitted sources on failure.
5. CostEngine Google AI Studio Free Tier ($0) vs Vertex AI / paid generation blocking.
6. CaptionWorker FFmpeg PCM decode (bypassing PyAV metadata_errors) + graceful fallback.
7. YouTube OAuth CSRF state HMAC validation, owner binding, and single-use replay protection.
"""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import shutil
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.core.exceptions import PaidIntegrationDisabledError
from app.core.state_machine import ProductionState
from app.cost.engine import CostEngine
from app.db.models import (
    AgentRun,
    AssetRights,
    FactualClaim,
    MediaAsset,
    OAuthCredential,
    Production,
    ResearchSource,
    ScriptVersion,
    Storyboard,
)
from app.providers.gemini_llm import GeminiLLMProvider
from app.providers.mocks import build_silent_wav
from app.providers.storage_local import LocalStorageProvider
from app.queue.postgres_queue import PostgresJobQueue
from app.schemas.llm_outputs import (
    OriginalityScorecardOutput,
    ResearchClaimsOutput,
    ScriptOutput,
    StoryboardOutput,
    TopicSuggestionsOutput,
)
from app.workers.caption_worker import CaptionWorker
from app.workers.editorial_worker import EditorialIntelligenceWorker
from app.workers.orchestrator import ProductionOrchestrator
from app.workers.research_worker import ResearchWorker
from app.youtube.oauth import YouTubeOAuthManager
from tests.conftest import OWNER_ID


def test_all_llm_schemas_compatible_with_google_genai():
    """Every Pydantic schema passed as response_schema MUST validate with google-genai t_schema."""
    from google.genai import _transformers as t

    for schema_cls in (
        TopicSuggestionsOutput,
        ResearchClaimsOutput,
        OriginalityScorecardOutput,
        ScriptOutput,
        StoryboardOutput,
    ):
        converted = t.t_schema(None, schema_cls)
        assert converted is not None, f"{schema_cls.__name__} returned empty schema"


def test_gemini_llm_retries_transient_503_and_does_not_retry_400(test_settings, monkeypatch):
    """GeminiLLMProvider retries transient 503/429 errors with backoff and raises 400 immediately."""
    test_settings.google_api_key = "test-fake-key"
    attempts = {"count": 0}

    class _FakeModels:
        def generate_content(self, **kwargs):
            attempts["count"] += 1
            if attempts["count"] == 1:
                raise RuntimeError("503 UNAVAILABLE: This model is currently experiencing high demand.")
            if attempts["count"] == 2:
                raise RuntimeError("RemoteProtocolError: Server disconnected without sending a response.")
            return SimpleNamespace(
                text='{"ok": true}',
                usage_metadata=SimpleNamespace(prompt_token_count=120, candidates_token_count=80),
            )

    monkeypatch.setattr(
        "app.providers.gemini_llm.build_genai_client",
        lambda _cfg: SimpleNamespace(models=_FakeModels()),
    )
    monkeypatch.setattr("app.providers.gemini_llm.time.sleep", lambda _s: None)

    provider = GeminiLLMProvider(settings=test_settings, max_retries=3, base_backoff_sec=0.1)
    res = provider.generate(prompt="hello", response_schema={"properties": {"ok": {"type": "boolean"}}})
    assert attempts["count"] == 3
    assert res.parsed_json == {"ok": True}
    assert res.input_tokens == 120 and res.output_tokens == 80

    # Non-transient 400 error MUST fail immediately on attempt 1
    bad_attempts = {"count": 0}

    class _BadModels:
        def generate_content(self, **kwargs):
            bad_attempts["count"] += 1
            raise ValueError("400 INVALID_ARGUMENT: bad schema")

    provider.client = SimpleNamespace(models=_BadModels())
    with pytest.raises(ValueError, match="400 INVALID_ARGUMENT"):
        provider.generate(prompt="bad")
    assert bad_attempts["count"] == 1


def test_orchestrator_retry_recovers_failed_stage_without_skipping_or_corrupting(
    db_session, seeded_channel, monkeypatch
):
    """Simulates transient failures in RESEARCHING and EDITORIAL_EVALUATION across queue retries."""
    seeded_channel.require_storyboard_approval = True
    prod = Production(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        title="Retry Recovery Short",
        working_topic="How submarine cables survive deep ocean trenches",
        state=ProductionState.IDEA_CREATED.value,
        target_duration_sec=45,
    )
    db_session.add(prod)
    db_session.commit()

    # 1) Fail ResearchWorker once inside LLM claim extraction (after sources flushed) to verify rollback + re-run
    orig_research_run = ResearchWorker.run
    research_calls = {"n": 0}

    def _flaky_research_run(self, production):
        research_calls["n"] += 1
        if research_calls["n"] == 1:
            # Force failure inside check_preflight_budget after sources are flushed
            with monkeypatch.context() as mp:
                mp.setattr(
                    CostEngine,
                    "check_preflight_budget",
                    lambda *_a, **_kw: (_ for _ in ()).throw(RuntimeError("503 UNAVAILABLE during research")),
                )
                return orig_research_run(self, production)
        return orig_research_run(self, production)

    monkeypatch.setattr(ResearchWorker, "run", _flaky_research_run)

    q = PostgresJobQueue(db_session)
    job = q.enqueue(owner_user_id=OWNER_ID, production_id=prod.id, job_type="run_pipeline", payload={"use_mock": True})

    # Attempt 1 fails inside RESEARCHING
    claimed1 = q.claim_next("worker-1")
    assert claimed1.id == job.id
    with pytest.raises(RuntimeError, match="503 UNAVAILABLE during research"):
        ProductionOrchestrator(db_session).execute_job(claimed1.id)
    q.fail(claimed1.id, "worker-1", "503 UNAVAILABLE during research")

    db_session.refresh(prod)
    assert prod.state == ProductionState.FAILED.value
    assert prod.previous_state == ProductionState.RESEARCHING.value
    # Uncommitted ResearchSource rows MUST have been rolled back (no 0-claim orphan sources!)
    orphan_sources = list(db_session.scalars(select(ResearchSource).where(ResearchSource.production_id == prod.id)))
    assert len(orphan_sources) == 0

    # Make the retry immediately claimable (bypass backoff wait in test)
    db_session.refresh(job)
    job.available_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    db_session.commit()

    # 2) Also fail EditorialIntelligenceWorker once on Attempt 2 to test double-stage recovery
    orig_editorial_eval = EditorialIntelligenceWorker.evaluate
    editorial_calls = {"n": 0}

    def _flaky_editorial_eval(self, production, channel):
        editorial_calls["n"] += 1
        if editorial_calls["n"] == 1:
            raise RuntimeError("503 UNAVAILABLE during editorial")
        return orig_editorial_eval(self, production, channel)

    monkeypatch.setattr(EditorialIntelligenceWorker, "evaluate", _flaky_editorial_eval)

    # Attempt 2: restores RESEARCHING -> runs ResearchWorker cleanly -> fails in EDITORIAL_EVALUATION
    claimed2 = q.claim_next("worker-1")
    assert claimed2.id == job.id
    with pytest.raises(RuntimeError, match="503 UNAVAILABLE during editorial"):
        ProductionOrchestrator(db_session).execute_job(claimed2.id)
    q.fail(claimed2.id, "worker-1", "503 UNAVAILABLE during editorial")

    db_session.refresh(prod)
    assert prod.state == ProductionState.FAILED.value
    assert prod.previous_state == ProductionState.EDITORIAL_EVALUATION.value
    assert "503 UNAVAILABLE during editorial" in (prod.last_error or "")
    # ResearchWorker MUST have succeeded and saved both sources AND claims
    sources = list(db_session.scalars(select(ResearchSource).where(ResearchSource.production_id == prod.id)))
    claims = list(db_session.scalars(select(FactualClaim).where(FactualClaim.production_id == prod.id)))
    assert len(sources) >= 2 and len(claims) >= 2

    db_session.refresh(job)
    job.available_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    db_session.commit()

    # Attempt 3: restores EDITORIAL_EVALUATION -> completes Editorial, Script, and Storyboard cleanly!
    claimed3 = q.claim_next("worker-1")
    assert claimed3.id == job.id
    ProductionOrchestrator(db_session).execute_job(claimed3.id)
    q.complete(claimed3.id, "worker-1")

    db_session.refresh(prod)
    assert prod.state == ProductionState.AWAITING_OWNER_ACTION.value
    assert prod.last_error is None
    assert research_calls["n"] == 2
    assert editorial_calls["n"] == 2
    script = db_session.scalar(select(ScriptVersion).where(ScriptVersion.production_id == prod.id))
    sb = db_session.scalar(select(Storyboard).where(Storyboard.production_id == prod.id))
    assert script is not None and sb is not None
    # Verify provider/model telemetry recorded on editorial AgentRuns
    completed_runs = list(
        db_session.scalars(
            select(AgentRun).where(AgentRun.production_id == prod.id, AgentRun.status == "completed")
        )
    )
    assert len(completed_runs) >= 4
    assert all(r.provider is not None and r.model is not None for r in completed_runs)


def test_cost_engine_allows_ai_studio_free_tier_and_blocks_paid_vertex_and_media(
    db_session, seeded_channel, test_settings
):
    """$0 Google AI Studio Free Tier text calls must succeed with allow_paid_api_calls=False."""
    test_settings.google_genai_use_vertexai = "false"
    engine = CostEngine(db_session, test_settings)
    budget = engine.get_or_create_budget_settings(OWNER_ID)
    budget.allow_paid_api_calls = False
    budget.video_generation_enabled = False
    budget.image_generation_enabled = False
    budget.tts_enabled = False
    db_session.commit()

    # 1) Google AI Studio Free Tier Gemini text -> ALLOWED at $0 in free_tier
    est = engine.check_preflight_budget(
        owner_user_id=OWNER_ID,
        provider="google_gemini",
        model="gemini-3.5-flash",
        operation_type="text_generation",
        expected_units=1.5,
        is_mock=False,
    )
    assert est.estimated_cost_usd == Decimal("0")
    assert est.credit_bucket == "free_tier"
    assert est.within_free_allowance is True

    # 2) Paid image / video / Cloud TTS MUST remain strictly blocked
    with pytest.raises(PaidIntegrationDisabledError):
        engine.check_preflight_budget(
            owner_user_id=OWNER_ID,
            provider="google_gemini",
            model="gemini-3.1-flash-lite-image",
            operation_type="image_generation",
            expected_units=1,
            is_mock=False,
        )
    with pytest.raises(PaidIntegrationDisabledError):
        engine.check_preflight_budget(
            owner_user_id=OWNER_ID,
            provider="google_omni",
            model="gemini-omni-1.2-flash",
            operation_type="video_generation",
            expected_units=5,
            is_mock=False,
        )

    # 3) Vertex AI mode (google_genai_use_vertexai="true") MUST still require allow_paid_api_calls=True
    test_settings.google_genai_use_vertexai = "true"
    vertex_engine = CostEngine(db_session, test_settings)
    with pytest.raises(PaidIntegrationDisabledError):
        vertex_engine.check_preflight_budget(
            owner_user_id=OWNER_ID,
            provider="google_gemini",
            model="gemini-3.5-flash",
            operation_type="text_generation",
            expected_units=1.5,
            is_mock=False,
        )


def test_caption_worker_graceful_fallback_and_ffmpeg_pcm_decode(
    db_session, seeded_channel, test_settings, monkeypatch
):
    """CaptionWorker must never crash on PyAV/Whisper errors and decodes PCM via FFmpeg when available."""
    storage = LocalStorageProvider(test_settings.local_media_directory, test_settings)
    wav_bytes = build_silent_wav(duration_sec=3.0, freq_hz=220.0)
    storage.save_bytes("audio/sample_narr.wav", wav_bytes, "audio/wav")

    rights = AssetRights(
        owner_user_id=OWNER_ID,
        source_type="channel_owned",
        license_name="Test WAV",
        commercial_use_allowed=True,
    )
    db_session.add(rights)
    db_session.flush()

    prod = Production(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        title="Caption Resilience Test",
        working_topic="Testing caption resilience",
    )
    db_session.add(prod)
    db_session.flush()

    audio_asset = MediaAsset(
        owner_user_id=OWNER_ID,
        production_id=prod.id,
        rights_id=rights.id,
        asset_type="narration_audio",
        storage_backend="local",
        storage_key="audio/sample_narr.wav",
        mime_type="audio/wav",
        duration_sec=Decimal("3.0"),
    )
    script = ScriptVersion(
        owner_user_id=OWNER_ID,
        production_id=prod.id,
        version_number=1,
        hook="Submarine cables connect continents.",
        context="They span thousands of miles.",
        development="Reinforced steel shields them.",
        supporting_facts="Over 98 percent of traffic travels subsea.",
        conclusion="The modern internet runs beneath the waves.",
        full_narration="Submarine cables connect continents. They span thousands of miles.",
        estimated_duration_sec=Decimal("3.0"),
        is_active=True,
    )
    db_session.add_all([audio_asset, script])
    db_session.commit()

    # Simulate PyAV TypeError inside WhisperModel.transcribe -> must degrade cleanly instead of crashing
    class _BrokenWhisperModel:
        def __init__(self, *args, **kwargs):
            pass

        def transcribe(self, *args, **kwargs):
            raise TypeError("open() got an unexpected keyword argument 'metadata_errors'")

    import sys
    monkeypatch.setitem(sys.modules, "faster_whisper", SimpleNamespace(WhisperModel=_BrokenWhisperModel))

    worker = CaptionWorker(db_session, settings=test_settings)
    cap_asset, segments = worker.generate_captions(prod, script, audio_asset, use_faster_whisper=True)
    assert cap_asset.asset_type == "captions_ass"
    assert len(segments) >= 2
    run = db_session.scalar(
        select(AgentRun).where(AgentRun.production_id == prod.id, AgentRun.worker_name == "caption_worker")
    )
    assert run is not None and run.status == "completed"
    assert "TypeError" in str((run.output_summary or {}).get("fallback_reason"))

    # If FFmpeg + numpy are installed (Docker / Linux CI), verify _decode_audio_pcm_16k returns float32 array
    if shutil.which(test_settings.ffmpeg_bin):
        pcm = worker._decode_audio_pcm_16k(storage.get_local_path("audio/sample_narr.wav"))
        assert pcm is not None
        assert len(pcm) > 40000  # ~3s * 16000 Hz


def test_youtube_oauth_csrf_state_validation_and_replay_protection(
    client, owner_headers, db_session, test_settings, monkeypatch
):
    """POST /youtube/oauth/callback must reject missing, forged, wrong-owner, or replayed state tokens."""
    test_settings.youtube_client_id = "test-client-id"
    test_settings.youtube_client_secret = "test-client-secret"
    test_settings.youtube_redirect_uri = "http://localhost:3000/api/youtube/callback"
    monkeypatch.setattr("app.youtube.oauth.get_settings", lambda: test_settings)

    # 1) Missing state -> 422 validation error
    r_missing = client.post("/api/v1/youtube/oauth/callback", headers=owner_headers, json={"code": "abc"})
    assert r_missing.status_code == 422

    # 2) Forged state -> 400
    r_forged = client.post(
        "/api/v1/youtube/oauth/callback",
        headers=owner_headers,
        json={"code": "abc", "state": f"{OWNER_ID}:9999999999:nonce.fakesig"},
    )
    assert r_forged.status_code == 400

    # 3) State issued for a DIFFERENT user -> 400
    other_state = YouTubeOAuthManager(db_session, test_settings).issue_oauth_state(uuid4())
    r_other = client.post(
        "/api/v1/youtube/oauth/callback",
        headers=owner_headers,
        json={"code": "abc", "state": other_state},
    )
    assert r_other.status_code == 400

    # 4) Valid state from /oauth/start succeeds ONCE, then replay is rejected with 400!
    start_resp = client.get("/api/v1/youtube/oauth/start", headers=owner_headers)
    assert start_resp.status_code == 200
    valid_state = start_resp.json()["state"]
    assert "." in valid_state

    def _fake_exchange(self, owner_user_id, code):
        return OAuthCredential(
            owner_user_id=owner_user_id,
            provider="youtube",
            encrypted_refresh_token="enc",
            channel_id="UC_TEST_123",
            channel_title="Verified Channel",
        )

    monkeypatch.setattr(YouTubeOAuthManager, "exchange_code_and_store", _fake_exchange)

    r_ok = client.post(
        "/api/v1/youtube/oauth/callback",
        headers=owner_headers,
        json={"code": "valid-auth-code", "state": valid_state},
    )
    assert r_ok.status_code == 200
    assert r_ok.json()["channel_id"] == "UC_TEST_123"

    # Replaying the exact same state MUST be rejected
    r_replay = client.post(
        "/api/v1/youtube/oauth/callback",
        headers=owner_headers,
        json={"code": "valid-auth-code", "state": valid_state},
    )
    assert r_replay.status_code == 400
    assert "already been used" in r_replay.json()["detail"].lower()
