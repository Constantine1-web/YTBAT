"""Cost management engine tests: opt-in toggles, budget caps, credit buckets, and usage ledger."""

from decimal import Decimal
import pytest

from app.core.exceptions import BudgetExceededError, PaidIntegrationDisabledError
from app.cost.engine import CostEngine
from app.db.models import Production
from tests.conftest import OWNER_ID


def test_paid_integrations_blocked_by_default(db_session, seeded_channel, test_settings):
    engine = CostEngine(db_session, test_settings)
    prod = Production(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        title="Budget Guard Test",
        working_topic="Testing disabled paid video",
    )
    db_session.add(prod)
    db_session.commit()

    with pytest.raises(PaidIntegrationDisabledError):
        engine.check_preflight_budget(
            owner_user_id=OWNER_ID,
            provider="google_omni",
            model="gemini-omni-1.2-flash",
            operation_type="video_generation",
            expected_units=6,
            production_id=prod.id,
            is_mock=False,
        )


def test_per_video_budget_and_developer_credits_accounting(db_session, seeded_channel, test_settings):
    engine = CostEngine(db_session, test_settings)
    budget = engine.get_or_create_budget_settings(OWNER_ID)
    budget.allow_paid_api_calls = True
    budget.video_generation_enabled = True
    budget.max_cost_per_video_usd = Decimal("0.50")
    budget.gemini_developer_credits_balance_usd = Decimal("10.00")
    db_session.commit()

    prod = Production(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        title="Credit Bucket Test",
        working_topic="Budgeted video",
    )
    db_session.add(prod)
    db_session.commit()

    # 4s * $0.085 = $0.34 <= $0.50 cap -> allowed and routed to gemini_developer_credits
    est = engine.check_preflight_budget(
        owner_user_id=OWNER_ID,
        provider="google_omni",
        model="gemini-omni-1.2-flash",
        operation_type="video_generation",
        expected_units=4,
        production_id=prod.id,
        is_mock=False,
    )
    assert est.credit_bucket == "gemini_developer_credits"
    assert est.is_estimated is True

    engine.record_usage(
        owner_user_id=OWNER_ID,
        production_id=prod.id,
        provider=est.provider,
        model=est.model,
        operation_type=est.operation_type,
        usage_units=4,
        unit_type=est.unit_type,
        estimated_cost_usd=est.estimated_cost_usd,
        credit_bucket=est.credit_bucket,
        is_estimated=True,
    )

    # Another 4s ($0.34) would total $0.68 > $0.50 cap -> BudgetExceededError + state BUDGET_EXCEEDED
    with pytest.raises(BudgetExceededError):
        engine.check_preflight_budget(
            owner_user_id=OWNER_ID,
            provider="google_omni",
            model="gemini-omni-1.2-flash",
            operation_type="video_generation",
            expected_units=4,
            production_id=prod.id,
            is_mock=False,
        )
    db_session.refresh(prod)
    assert prod.state == "BUDGET_EXCEEDED"
