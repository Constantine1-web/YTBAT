"""EPIC 1A tests: CostEngine v2 explicit pricing, unpriced blocking, atomic reservations, and failover hooks."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import uuid

import pytest

from app.config import Settings
from app.core.exceptions import BudgetExceededError, PaidIntegrationDisabledError
from app.cost.engine import CostEngine, PricingClassification
from app.cost.hooks import ProviderCostHooks
from app.cost.pricing import ensure_default_pricing_seeded
from app.db.models import AuditLog, ProviderPricing, UsageLedger, UsageReservation
from app.providers.factory import ResilientVoiceProvider
from app.providers.interfaces import VoiceGenResult
from tests.conftest import OWNER_ID


def test_unpriced_model_blocked_even_when_allow_paid_true(db_session):
    owner_id = OWNER_ID
    engine = CostEngine(db_session, Settings(app_env="production", allow_paid_api_calls=True))
    budget = engine.get_or_create_budget_settings(owner_id)
    budget.allow_paid_api_calls = True
    budget.video_generation_enabled = True
    budget.image_generation_enabled = True
    budget.tts_enabled = True
    db_session.commit()

    est = engine.estimate_operation(owner_id, "mystery_ai", "mystery-x1", "text_generation", 2.0)
    assert est.classification == PricingClassification.UNPRICED_UNKNOWN
    assert est.pricing_found is False
    assert est.within_free_allowance is False

    with pytest.raises(PaidIntegrationDisabledError, match="unpriced_model"):
        engine.check_preflight_budget(owner_id, "mystery_ai", "mystery-x1", "text_generation", 2.0)


def test_no_api_key_prefix_sniffing_for_free_tier(db_session):
    owner_id = OWNER_ID
    # Even with an AIza key, vertex_paid or ai_studio_paid MUST NOT be treated as free tier
    paid_settings = Settings(
        google_api_key="AIzaFakeKeyNotUsedForBillingDecision",
        google_billing_mode="ai_studio_paid",
        google_genai_use_vertexai="false",
    )
    engine_paid = CostEngine(db_session, paid_settings)
    est_flash = engine_paid.estimate_operation(owner_id, "google_gemini", "gemini-3.5-flash", "text_generation", 10)
    assert est_flash.classification == PricingClassification.PAID_PRICED_ESTIMATED
    assert est_flash.estimated_cost_usd > 0

    # free_tier row gemini-3.5-flash-lite cannot execute as $0 in paid mode (blocks as UNPRICED_UNKNOWN)
    est_lite = engine_paid.estimate_operation(owner_id, "google_gemini", "gemini-3.5-flash-lite", "text_generation", 10)
    assert est_lite.classification == PricingClassification.UNPRICED_UNKNOWN

    # Conversely, AQ. key with explicit ai_studio_free is governed by the explicit mode, NOT prefix
    explicit_free = Settings(
        google_api_key="AQ.SomeExplicitFreeModeTest",
        google_billing_mode="ai_studio_free",
        google_genai_use_vertexai="false",
    )
    est_free = CostEngine(db_session, explicit_free).estimate_operation(
        owner_id, "google_gemini", "gemini-3.5-flash-lite", "text_generation", 10
    )
    assert est_free.classification == PricingClassification.ZERO_COST_EXPLICIT
    assert est_free.estimated_cost_usd == Decimal("0")


def test_mock_provider_disallowed_in_production(db_session):
    owner_id = OWNER_ID
    engine = CostEngine(db_session, Settings(app_env="production"))
    with pytest.raises(PaidIntegrationDisabledError, match="mock_provider_disallowed_in_production"):
        engine.check_preflight_budget(owner_id, "mock_gemini", "mock-gemini-flash", "text_generation", 1.0, is_mock=True)


def test_expired_pricing_record_blocks_as_unpriced(db_session):
    owner_id = OWNER_ID
    ensure_default_pricing_seeded(db_session)
    rec = ProviderPricing(
        provider="custom_paid",
        model="custom-v1",
        operation_type="text_generation",
        unit_type="1k_tokens",
        unit_price_usd=Decimal("0.01"),
        free_monthly_units=Decimal("0"),
        is_estimated=False,
        billing_tier="paid_api",
        effective_from=datetime.now(timezone.utc) - timedelta(days=30),
        effective_until=datetime.now(timezone.utc) - timedelta(days=1),
    )
    db_session.add(rec)
    db_session.commit()

    engine = CostEngine(db_session, Settings(app_env="production", allow_paid_api_calls=True))
    budget = engine.get_or_create_budget_settings(owner_id)
    budget.allow_paid_api_calls = True
    db_session.commit()

    with pytest.raises(PaidIntegrationDisabledError, match="unpriced_model"):
        engine.check_preflight_budget(owner_id, "custom_paid", "custom-v1", "text_generation", 1.0)


def test_pricing_seed_inserts_missing_rows_without_early_exit(db_session):
    # Pre-insert just 1 row; old code early-returned and skipped all other rows!
    db_session.add(
        ProviderPricing(
            provider="local_faster_whisper",
            model="base",
            operation_type="transcription",
            unit_type="audio_second",
            unit_price_usd=Decimal("0"),
            free_monthly_units=Decimal("0"),
            is_estimated=False,
            billing_tier="local_free",
        )
    )
    db_session.commit()
    inserted = ensure_default_pricing_seeded(db_session)
    assert inserted >= 30


def test_reservations_prevent_budget_overcommit_and_are_idempotent(db_session):
    owner_id = OWNER_ID
    engine = CostEngine(db_session, Settings(app_env="development", monthly_budget_usd=1.00, allow_paid_api_calls=True))
    budget = engine.get_or_create_budget_settings(owner_id)
    budget.monthly_budget_usd = Decimal("1.00")
    budget.allow_paid_api_calls = True
    budget.video_generation_enabled = True
    db_session.commit()

    # 10s of google_omni @ $0.085/s = $0.85 held
    r1, e1 = engine.acquire_reservation(
        idempotency_key="res-job-1",
        owner_user_id=owner_id,
        provider="google_omni",
        model="gemini-omni-1.2-flash",
        operation_type="video_generation",
        expected_units=10,
    )
    assert r1.status == "held"
    assert e1.estimated_cost_usd == Decimal("0.850000")

    # Idempotent replay returns same reservation without doubling hold
    r1_replay, _ = engine.acquire_reservation(
        idempotency_key="res-job-1",
        owner_user_id=owner_id,
        provider="google_omni",
        model="gemini-omni-1.2-flash",
        operation_type="video_generation",
        expected_units=10,
    )
    assert r1_replay.id == r1.id
    assert engine.get_active_reserved_usd(owner_id) == Decimal("0.850000")

    # Second concurrent request ($0.425) exceeds $1.00 remaining ($0.15)
    with pytest.raises(BudgetExceededError):
        engine.acquire_reservation(
            idempotency_key="res-job-2",
            owner_user_id=owner_id,
            provider="google_omni",
            model="gemini-omni-1.2-flash",
            operation_type="video_generation",
            expected_units=5,
        )

    # Settle r1 idempotently (calling settle twice writes only 1 UsageLedger row)
    engine.settle_reservation(r1.id, actual_units=8, actual_cost_usd=Decimal("0.68"))
    engine.settle_reservation(r1.id, actual_units=8, actual_cost_usd=Decimal("0.68"))
    ledger_count = db_session.query(UsageLedger).filter_by(owner_user_id=owner_id).count()
    assert ledger_count == 1
    assert engine.get_active_reserved_usd(owner_id) == Decimal("0")


def test_release_and_abandoned_reservation_recovery(db_session):
    owner_id = OWNER_ID
    engine = CostEngine(db_session)
    r_fail, _ = engine.acquire_reservation(
        idempotency_key="rel-1",
        owner_user_id=owner_id,
        provider="kokoro_tts",
        model="am_michael",
        operation_type="voice_narration",
        expected_units=100,
    )
    released = engine.release_reservation(r_fail.id, reason="network_error")
    assert released is not None and released.status == "released"
    # Release again is idempotent
    assert engine.release_reservation(r_fail.id, reason="repeat").status == "released"

    r_stale, _ = engine.acquire_reservation(
        idempotency_key="stale-1",
        owner_user_id=owner_id,
        provider="edge_tts",
        model="en-US-AndrewMultilingualNeural",
        operation_type="voice_narration",
        expected_units=100,
        ttl_seconds=30,
    )
    r_stale.expires_at = datetime.now(timezone.utc) - timedelta(seconds=5)
    db_session.commit()

    recovered = engine.recover_abandoned_reservations()
    assert recovered == 1
    db_session.refresh(r_stale)
    assert r_stale.status == "expired"
    assert db_session.query(AuditLog).filter_by(action="reservation_expired", resource_id=str(r_stale.id)).count() == 1


def test_failover_releases_failed_leg_and_settles_winning_leg(db_session):
    owner_id = OWNER_ID
    class _FailingVoice:
        provider_name = "kokoro_tts"
        model_name = "kokoro-82m-v1.0-int8"
        is_mock = False

        def synthesize(self, **_kw):
            raise RuntimeError("boom")

    class _WorkingVoice:
        provider_name = "edge_tts"
        model_name = "en-US-AndrewMultilingualNeural"
        is_mock = False

        def synthesize(self, **_kw):
            return VoiceGenResult(
                audio_bytes=b"WAV" * 100,
                mime_type="audio/wav",
                character_count=12,
                duration_sec=1.5,
                provider="edge_tts",
                model="en-US-AndrewMultilingualNeural",
                is_mock=False,
            )

    hooks = ProviderCostHooks(
        db=db_session,
        owner_user_id=owner_id,
        operation_type="voice_narration",
        expected_units=12,
        scope="test_failover",
        record_ledger=True,
    )
    prov = ResilientVoiceProvider([_FailingVoice(), _WorkingVoice()], cost_hooks=hooks)
    res = prov.synthesize("hello world!")
    assert res.provider == "edge_tts"
    statuses = [(h["provider"], h["status"]) for h in hooks.attempt_history]
    assert statuses == [("kokoro_tts", "released"), ("edge_tts", "settled")]
    rows = db_session.query(UsageReservation).order_by(UsageReservation.created_at.asc()).all()
    assert [(r.provider, r.status) for r in rows] == [("kokoro_tts", "released"), ("edge_tts", "settled")]
    ledger = db_session.query(UsageLedger).all()
    assert len(ledger) == 1 and ledger[0].provider == "edge_tts"


def test_unpreflighted_direct_adapters_fail_safe_without_db_context():
    from app.workers.niche_blueprint import NicheBlueprintAnalyzer
    from app.workers.visual_matcher import evaluate_clip_narration_alignment

    # Without db/owner_user_id, visual_matcher must NOT call Gemini client directly
    align = evaluate_clip_narration_alignment(
        image_bytes=b"\x89PNG\r\n\x1a\n",
        mime_type="image/png",
        narration_segment="Historic harbor map from 1904",
        provider_name="gemini_vox_svg",
        settings=Settings(google_api_key="fake-key", google_genai_use_vertexai="false"),
        use_mock=False,
        db=None,
        owner_user_id=None,
    )
    assert align["model_used"] == "cost_preflight_skip"

    # Without db/owner_user_id, live NicheBlueprintAnalyzer skips LLM cleanly and returns deterministic blueprint
    bp = NicheBlueprintAnalyzer(use_mock=False, db=None, owner_user_id=None).analyze("Vox investigative explainers")
    assert bp["analysis_source"] != "ai_refined"
