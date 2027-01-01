"""Centralised Cost Management Engine enforcing pre-flight budgets and credit-bucket tracking."""

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.core.exceptions import BudgetExceededError, PaidIntegrationDisabledError
from app.cost.pricing import get_pricing_record
from app.db.models import (
    AuditLog,
    BudgetSettings,
    GenerationJob,
    Production,
    UsageLedger,
)

CREDIT_BUCKETS = {
    "flow_consumer_credits",
    "gemini_developer_credits",
    "paid_api",
    "free_tier",
    "cloud_infra",
}

ZERO_BILLING_PROVIDERS = {
    "kokoro_tts",
    "cloudflare_aura",
    "elevenlabs_free",
    "edge_tts",
    "free_media",
    "gemini_vox_svg",
    "procedural_vox_svg",
    "cloudflare_flux",
    "huggingface_flux",
    "pollinations_flux",
    "wikimedia_commons",
    "openverse",
    "nasa_library",
    "internet_archive",
    "pexels",
    "pixabay",
    "ffmpeg_editorial",
    "local_faster_whisper",
    "openai_compat_free",
}


@dataclass(frozen=True)
class PreflightEstimate:
    provider: str
    model: str
    operation_type: str
    expected_units: Decimal
    unit_type: str
    estimated_cost_usd: Decimal
    credit_bucket: str
    is_estimated: bool
    within_free_allowance: bool
    pricing_found: bool = True


class CostEngine:
    """Enforces spending limits, feature toggles, and records every usage event."""

    def __init__(self, db: Session, settings: Settings | None = None):
        self.db = db
        self.settings = settings or get_settings()

    def get_or_create_budget_settings(self, owner_user_id: UUID) -> BudgetSettings:
        row = self.db.scalar(
            select(BudgetSettings).where(BudgetSettings.owner_user_id == owner_user_id)
        )
        if row is None:
            row = BudgetSettings(
                owner_user_id=owner_user_id,
                monthly_budget_usd=Decimal(str(self.settings.monthly_budget_usd)),
                max_cost_per_video_usd=Decimal(str(self.settings.max_cost_per_video_usd)),
                max_generated_video_seconds=self.settings.max_generated_video_seconds,
                max_regens_per_scene=self.settings.max_regens_per_scene,
                max_image_attempts_per_production=self.settings.max_image_attempts_per_production,
                max_narration_cost_usd=Decimal(str(self.settings.max_narration_cost_usd)),
                max_worker_execution_seconds=self.settings.max_worker_execution_seconds,
                allow_paid_api_calls=self.settings.allow_paid_api_calls,
                video_generation_enabled=self.settings.video_generation_enabled,
                tts_enabled=self.settings.google_cloud_tts_enabled,
                image_generation_enabled=self.settings.image_generation_enabled,
            )
            self.db.add(row)
            self.db.commit()
            self.db.refresh(row)
        return row

    def get_monthly_spend_usd(self, owner_user_id: UUID) -> Decimal:
        """Sum estimated/actual spend in the current calendar month across billable buckets."""
        now = datetime.now(timezone.utc)
        month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        rows = list(
            self.db.scalars(
                select(UsageLedger).where(
                    and_(
                        UsageLedger.owner_user_id == owner_user_id,
                        UsageLedger.created_at >= month_start,
                        UsageLedger.credit_bucket.in_(["paid_api", "gemini_developer_credits", "cloud_infra"]),
                    )
                )
            )
        )
        total = Decimal("0")
        for r in rows:
            cost = r.actual_cost_usd if r.actual_cost_usd is not None else r.estimated_cost_usd
            total += Decimal(str(cost))
        return total

    def get_monthly_units_for_provider(
        self, owner_user_id: UUID, provider: str, model: str, operation_type: str
    ) -> Decimal:
        now = datetime.now(timezone.utc)
        month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        val = self.db.scalar(
            select(func.coalesce(func.sum(UsageLedger.usage_units), 0)).where(
                and_(
                    UsageLedger.owner_user_id == owner_user_id,
                    UsageLedger.provider == provider,
                    UsageLedger.model == model,
                    UsageLedger.operation_type == operation_type,
                    UsageLedger.created_at >= month_start,
                )
            )
        )
        return Decimal(str(val or 0))

    def get_production_spend_usd(self, production_id: UUID) -> Decimal:
        rows = list(
            self.db.scalars(
                select(UsageLedger).where(
                    and_(
                        UsageLedger.production_id == production_id,
                        UsageLedger.credit_bucket.in_(["paid_api", "gemini_developer_credits"]),
                    )
                )
            )
        )
        total = Decimal("0")
        for r in rows:
            cost = r.actual_cost_usd if r.actual_cost_usd is not None else r.estimated_cost_usd
            total += Decimal(str(cost))
        return total

    def _is_ai_studio_free_tier(self, provider: str, operation_type: str) -> bool:
        """Recognize Google AI Studio Developer API free-tier Gemini text calls ($0 direct charge)."""
        if provider != "google_gemini" or operation_type != "text_generation":
            return False
        raw_flag = str(self.settings.google_genai_use_vertexai or "false").strip().lower()
        if raw_flag == "true":
            return False
        if raw_flag == "false":
            return True
        return not (self.settings.google_api_key or "").strip().startswith("AQ.")

    def estimate_operation(
        self,
        owner_user_id: UUID,
        provider: str,
        model: str,
        operation_type: str,
        expected_units: Decimal | float | int,
    ) -> PreflightEstimate:
        """Estimate cost using configurable pricing records and free monthly allowances."""
        units = Decimal(str(expected_units))
        if self._is_ai_studio_free_tier(provider, operation_type):
            return PreflightEstimate(
                provider=provider,
                model=model,
                operation_type=operation_type,
                expected_units=units,
                unit_type="1k_tokens",
                estimated_cost_usd=Decimal("0"),
                credit_bucket="free_tier",
                is_estimated=False,
                within_free_allowance=True,
            )
        pricing = get_pricing_record(self.db, provider, model, operation_type)
        if pricing is None:
            return PreflightEstimate(
                provider=provider,
                model=model,
                operation_type=operation_type,
                expected_units=units,
                unit_type="unit",
                estimated_cost_usd=Decimal("0"),
                credit_bucket="paid_api",
                is_estimated=True,
                within_free_allowance=False,
                pricing_found=False,
            )

        used_this_month = self.get_monthly_units_for_provider(owner_user_id, provider, model, operation_type)
        free_cap = Decimal(str(pricing.free_monthly_units or 0))
        remaining_free = max(Decimal("0"), free_cap - used_this_month)

        if pricing.unit_price_usd == 0:
            return PreflightEstimate(
                provider=provider,
                model=model,
                operation_type=operation_type,
                expected_units=units,
                unit_type=pricing.unit_type,
                estimated_cost_usd=Decimal("0"),
                credit_bucket="free_tier",
                is_estimated=pricing.is_estimated,
                within_free_allowance=True,
            )

        billable_units = max(Decimal("0"), units - remaining_free)
        if billable_units == 0 and free_cap > 0:
            return PreflightEstimate(
                provider=provider,
                model=model,
                operation_type=operation_type,
                expected_units=units,
                unit_type=pricing.unit_type,
                estimated_cost_usd=Decimal("0"),
                credit_bucket="free_tier",
                is_estimated=pricing.is_estimated,
                within_free_allowance=True,
            )

        est_cost = (billable_units * Decimal(str(pricing.unit_price_usd))).quantize(Decimal("0.000001"))
        budget = self.get_or_create_budget_settings(owner_user_id)
        bucket = (
            "gemini_developer_credits"
            if provider.startswith("google") and budget.gemini_developer_credits_balance_usd >= est_cost
            else "paid_api"
        )
        return PreflightEstimate(
            provider=provider,
            model=model,
            operation_type=operation_type,
            expected_units=units,
            unit_type=pricing.unit_type,
            estimated_cost_usd=est_cost,
            credit_bucket=bucket,
            is_estimated=pricing.is_estimated,
            within_free_allowance=False,
        )

    def check_preflight_budget(
        self,
        owner_user_id: UUID,
        provider: str,
        model: str,
        operation_type: str,
        expected_units: Decimal | float | int,
        production_id: UUID | None = None,
        is_mock: bool = False,
    ) -> PreflightEstimate:
        """Validate feature flags and all spending/generation caps before any billable call."""
        if provider in ZERO_BILLING_PROVIDERS:
            return PreflightEstimate(
                provider=provider,
                model=model,
                operation_type=operation_type,
                expected_units=Decimal(str(expected_units)),
                unit_type="free_unit",
                estimated_cost_usd=Decimal("0"),
                credit_bucket="free_tier",
                is_estimated=False,
                within_free_allowance=True,
            )

        estimate = self.estimate_operation(owner_user_id, provider, model, operation_type, expected_units)
        if is_mock:
            return PreflightEstimate(
                provider=provider,
                model=model,
                operation_type=operation_type,
                expected_units=estimate.expected_units,
                unit_type=estimate.unit_type,
                estimated_cost_usd=Decimal("0"),
                credit_bucket="free_tier",
                is_estimated=False,
                within_free_allowance=True,
            )

        budget = self.get_or_create_budget_settings(owner_user_id)

        # Explicit integration flags
        if operation_type == "video_generation" and not budget.video_generation_enabled:
            raise PaidIntegrationDisabledError("video_generation")
        if operation_type == "image_generation" and not budget.image_generation_enabled:
            raise PaidIntegrationDisabledError("image_generation")
        if operation_type == "voice_narration" and not budget.tts_enabled:
            raise PaidIntegrationDisabledError("google_cloud_tts")

        if not estimate.pricing_found and not estimate.within_free_allowance and not budget.allow_paid_api_calls:
            raise PaidIntegrationDisabledError(f"unpriced_model:{provider}/{model}")
        if estimate.estimated_cost_usd > 0 and not budget.allow_paid_api_calls:
            raise PaidIntegrationDisabledError("allow_paid_api_calls")

        # Monthly cap check
        monthly_spend = self.get_monthly_spend_usd(owner_user_id)
        if monthly_spend + estimate.estimated_cost_usd > Decimal(str(budget.monthly_budget_usd)):
            self._flag_budget_exceeded(owner_user_id, production_id, "Monthly expenditure limit would be exceeded.")
            raise BudgetExceededError(
                f"Monthly budget exceeded: spent ${monthly_spend:.4f} + est ${estimate.estimated_cost_usd:.4f} > limit ${budget.monthly_budget_usd}."
            )

        if production_id is not None:
            prod = self.db.get(Production, production_id)
            prod_cap = (
                Decimal(str(prod.budget_cap_usd))
                if prod and prod.budget_cap_usd is not None
                else Decimal(str(budget.max_cost_per_video_usd))
            )
            prod_spend = self.get_production_spend_usd(production_id)
            if prod_spend + estimate.estimated_cost_usd > prod_cap:
                self._flag_budget_exceeded(owner_user_id, production_id, "Per-video budget cap would be exceeded.")
                raise BudgetExceededError(
                    f"Per-video budget exceeded: spent ${prod_spend:.4f} + est ${estimate.estimated_cost_usd:.4f} > cap ${prod_cap}."
                )

            if operation_type == "video_generation":
                used_video_secs = self.db.scalar(
                    select(func.coalesce(func.sum(UsageLedger.usage_units), 0)).where(
                        and_(
                            UsageLedger.production_id == production_id,
                            UsageLedger.operation_type == "video_generation",
                        )
                    )
                )
                if Decimal(str(used_video_secs or 0)) + estimate.expected_units > Decimal(str(budget.max_generated_video_seconds)):
                    self._flag_budget_exceeded(owner_user_id, production_id, "Maximum generated video seconds exceeded.")
                    raise BudgetExceededError(
                        f"Max generated video seconds ({budget.max_generated_video_seconds}s) exceeded for production."
                    )

            if operation_type == "image_generation":
                img_attempts = self.db.scalar(
                    select(func.count(GenerationJob.id)).where(
                        and_(
                            GenerationJob.production_id == production_id,
                            GenerationJob.job_kind == "image",
                        )
                    )
                )
                if (img_attempts or 0) + 1 > budget.max_image_attempts_per_production:
                    self._flag_budget_exceeded(owner_user_id, production_id, "Maximum image generation attempts exceeded.")
                    raise BudgetExceededError(
                        f"Max image attempts ({budget.max_image_attempts_per_production}) exceeded for production."
                    )

            if operation_type == "voice_narration":
                narr_spend = self.db.scalar(
                    select(func.coalesce(func.sum(UsageLedger.estimated_cost_usd), 0)).where(
                        and_(
                            UsageLedger.production_id == production_id,
                            UsageLedger.operation_type == "voice_narration",
                        )
                    )
                )
                if Decimal(str(narr_spend or 0)) + estimate.estimated_cost_usd > Decimal(str(budget.max_narration_cost_usd)):
                    self._flag_budget_exceeded(owner_user_id, production_id, "Maximum narration cost exceeded.")
                    raise BudgetExceededError(
                        f"Max narration cost (${budget.max_narration_cost_usd}) exceeded for production."
                    )

        return estimate

    def record_usage(
        self,
        owner_user_id: UUID,
        provider: str,
        model: str,
        operation_type: str,
        usage_units: Decimal | float | int,
        unit_type: str,
        estimated_cost_usd: Decimal | float,
        actual_cost_usd: Decimal | float | None = None,
        credit_bucket: str = "paid_api",
        is_estimated: bool = True,
        production_id: UUID | None = None,
        generation_job_id: UUID | None = None,
        metadata: dict | None = None,
    ) -> UsageLedger:
        """Persist usage and expenditure record and update production totals."""
        if credit_bucket not in CREDIT_BUCKETS:
            raise ValueError(f"Unsupported credit_bucket '{credit_bucket}'.")

        est_dec = Decimal(str(estimated_cost_usd))
        act_dec = Decimal(str(actual_cost_usd)) if actual_cost_usd is not None else None

        entry = UsageLedger(
            owner_user_id=owner_user_id,
            production_id=production_id,
            generation_job_id=generation_job_id,
            provider=provider,
            model=model,
            operation_type=operation_type,
            credit_bucket=credit_bucket,
            usage_units=Decimal(str(usage_units)),
            unit_type=unit_type,
            estimated_cost_usd=est_dec,
            actual_cost_usd=act_dec,
            is_estimated=is_estimated if act_dec is None else False,
            metadata_json=metadata or {},
        )
        self.db.add(entry)

        if production_id is not None:
            prod = self.db.get(Production, production_id)
            if prod is not None:
                prod.estimated_cost_usd = Decimal(str(prod.estimated_cost_usd)) + est_dec
                if act_dec is not None:
                    prod.actual_cost_usd = Decimal(str(prod.actual_cost_usd)) + act_dec

        if credit_bucket == "gemini_developer_credits":
            budget = self.get_or_create_budget_settings(owner_user_id)
            deduct = act_dec if act_dec is not None else est_dec
            budget.gemini_developer_credits_balance_usd = max(
                Decimal("0"), Decimal(str(budget.gemini_developer_credits_balance_usd)) - deduct
            )

        self.db.commit()
        self.db.refresh(entry)
        return entry

    def _flag_budget_exceeded(self, owner_user_id: UUID, production_id: UUID | None, reason: str) -> None:
        if production_id is not None:
            prod = self.db.get(Production, production_id)
            if prod is not None and prod.state not in {"PUBLISHED", "CANCELLED"}:
                prod.previous_state = prod.state
                prod.state = "BUDGET_EXCEEDED"
                prod.paused_reason = reason
        self.db.add(
            AuditLog(
                owner_user_id=owner_user_id,
                actor="cost_engine",
                action="budget_exceeded",
                resource_type="production",
                resource_id=str(production_id) if production_id else None,
                details={"reason": reason},
            )
        )
        self.db.commit()
