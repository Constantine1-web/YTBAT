"""Billing, provider pricing configuration, and usage ledger API routes."""

from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import AuthenticatedOwner, get_current_owner
from app.cost.engine import CostEngine
from app.cost.pricing import ensure_default_pricing_seeded, is_pricing_stale
from app.db.models import ProviderPricing, UsageLedger
from app.db.session import get_db
from app.providers.factory import get_llm_pool_status

router = APIRouter(prefix="/billing", tags=["billing"])


class BudgetSettingsUpdate(BaseModel):
    monthly_budget_usd: float | None = Field(default=None, ge=0.0)
    max_cost_per_video_usd: float | None = Field(default=None, ge=0.0)
    max_generated_video_seconds: int | None = Field(default=None, ge=0)
    max_regens_per_scene: int | None = Field(default=None, ge=0)
    max_image_attempts_per_production: int | None = Field(default=None, ge=0)
    max_narration_cost_usd: float | None = Field(default=None, ge=0.0)
    max_worker_execution_seconds: int | None = Field(default=None, ge=30)
    allow_paid_api_calls: bool | None = None
    video_generation_enabled: bool | None = None
    tts_enabled: bool | None = None
    image_generation_enabled: bool | None = None
    flow_consumer_credits_balance: float | None = Field(default=None, ge=0.0)
    gemini_developer_credits_balance_usd: float | None = Field(default=None, ge=0.0)


class ProviderPricingUpdate(BaseModel):
    provider: str
    model: str
    operation_type: str
    unit_type: str
    unit_price_usd: float = Field(ge=0.0)
    free_monthly_units: float = Field(default=0.0, ge=0.0)
    is_estimated: bool = True
    source_url: str | None = None
    notes: str | None = None


@router.get("/budget")
def get_budget_settings(
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> dict:
    engine = CostEngine(db)
    b = engine.get_or_create_budget_settings(owner.user_id)
    monthly_spend = float(engine.get_monthly_spend_usd(owner.user_id))
    return {
        "monthly_budget_usd": float(b.monthly_budget_usd),
        "monthly_spend_usd": round(monthly_spend, 4),
        "max_cost_per_video_usd": float(b.max_cost_per_video_usd),
        "max_generated_video_seconds": b.max_generated_video_seconds,
        "max_regens_per_scene": b.max_regens_per_scene,
        "max_image_attempts_per_production": b.max_image_attempts_per_production,
        "max_narration_cost_usd": float(b.max_narration_cost_usd),
        "max_worker_execution_seconds": b.max_worker_execution_seconds,
        "allow_paid_api_calls": b.allow_paid_api_calls,
        "video_generation_enabled": b.video_generation_enabled,
        "tts_enabled": b.tts_enabled,
        "image_generation_enabled": b.image_generation_enabled,
        "flow_consumer_credits_balance": float(b.flow_consumer_credits_balance),
        "gemini_developer_credits_balance_usd": float(b.gemini_developer_credits_balance_usd),
    }


@router.put("/budget")
def update_budget_settings(
    payload: BudgetSettingsUpdate,
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> dict:
    engine = CostEngine(db)
    b = engine.get_or_create_budget_settings(owner.user_id)
    for key, val in payload.model_dump(exclude_unset=True).items():
        setattr(b, key, Decimal(str(val)) if isinstance(val, float) else val)
    db.commit()
    return get_budget_settings(owner, db)


@router.get("/pricing")
def list_provider_pricing(
    _owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> list[dict]:
    ensure_default_pricing_seeded(db)
    rows = list(db.scalars(select(ProviderPricing).order_by(ProviderPricing.provider, ProviderPricing.model)))
    return [
        {
            "id": str(r.id),
            "provider": r.provider,
            "model": r.model,
            "operation_type": r.operation_type,
            "unit_type": r.unit_type,
            "unit_price_usd": float(r.unit_price_usd),
            "free_monthly_units": float(r.free_monthly_units),
            "is_estimated": r.is_estimated,
            "is_stale": is_pricing_stale(r),
            "source_url": r.source_url,
            "last_verified_at": r.last_verified_at.isoformat(),
            "notes": r.notes,
        }
        for r in rows
    ]


@router.put("/pricing")
def upsert_provider_pricing(
    payload: ProviderPricingUpdate,
    _owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> dict:
    existing = db.scalar(
        select(ProviderPricing).where(
            ProviderPricing.provider == payload.provider,
            ProviderPricing.model == payload.model,
            ProviderPricing.operation_type == payload.operation_type,
        )
    )
    now = datetime.now(timezone.utc)
    if existing is None:
        existing = ProviderPricing(
            provider=payload.provider,
            model=payload.model,
            operation_type=payload.operation_type,
            unit_type=payload.unit_type,
            unit_price_usd=Decimal(str(payload.unit_price_usd)),
            free_monthly_units=Decimal(str(payload.free_monthly_units)),
            is_estimated=payload.is_estimated,
            source_url=payload.source_url,
            last_verified_at=now,
            notes=payload.notes,
        )
        db.add(existing)
    else:
        existing.unit_type = payload.unit_type
        existing.unit_price_usd = Decimal(str(payload.unit_price_usd))
        existing.free_monthly_units = Decimal(str(payload.free_monthly_units))
        existing.is_estimated = payload.is_estimated
        existing.source_url = payload.source_url
        existing.last_verified_at = now
        existing.notes = payload.notes
    db.commit()
    db.refresh(existing)
    return {"id": str(existing.id), "status": "updated"}


@router.get("/usage")
def get_usage_dashboard(
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> dict:
    entries = list(
        db.scalars(
            select(UsageLedger)
            .where(UsageLedger.owner_user_id == owner.user_id)
            .order_by(UsageLedger.created_at.desc())
            .limit(200)
        )
    )
    by_provider: dict[str, float] = {}
    by_bucket: dict[str, float] = {}
    for e in entries:
        cost = float(e.actual_cost_usd if e.actual_cost_usd is not None else e.estimated_cost_usd)
        by_provider[e.provider] = round(by_provider.get(e.provider, 0.0) + cost, 6)
        by_bucket[e.credit_bucket] = round(by_bucket.get(e.credit_bucket, 0.0) + cost, 6)

    return {
        "by_provider": by_provider,
        "by_credit_bucket": by_bucket,
        "entries": [
            {
                "id": str(e.id),
                "production_id": str(e.production_id) if e.production_id else None,
                "provider": e.provider,
                "model": e.model,
                "operation_type": e.operation_type,
                "credit_bucket": e.credit_bucket,
                "usage_units": float(e.usage_units),
                "unit_type": e.unit_type,
                "estimated_cost_usd": float(e.estimated_cost_usd),
                "actual_cost_usd": float(e.actual_cost_usd) if e.actual_cost_usd is not None else None,
                "is_estimated": e.is_estimated,
                "created_at": e.created_at.isoformat(),
            }
            for e in entries
        ],
    }


@router.get("/llm-pool")
def read_llm_pool_status(
    _owner: AuthenticatedOwner = Depends(get_current_owner),
) -> dict:
    """Inspect active free-tier LLM rotation models, per-model cooldown state, and secondary failover readiness."""
    return get_llm_pool_status()


@router.post("/llm-pool/reset-cooldowns")
def reset_llm_cooldowns(
    _owner: AuthenticatedOwner = Depends(get_current_owner),
) -> dict:
    """Clear in-memory model quota cooldowns so all configured free models can be retried."""
    from app.providers.gemini_llm import clear_model_cooldowns

    clear_model_cooldowns()
    return {"reset": True, "pool": get_llm_pool_status()}
