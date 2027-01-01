"""CostEngine v2: explicit pricing classification, strict unpriced blocking, and atomic reservations."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from enum import Enum
import logging
import re
from uuid import UUID

from sqlalchemy import and_, func, select
from sqlalchemy.exc import IntegrityError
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
    UsageReservation,
)

logger = logging.getLogger("ytbat.cost_engine")

CREDIT_BUCKETS = {
    "flow_consumer_credits",
    "gemini_developer_credits",
    "paid_api",
    "free_tier",
    "cloud_infra",
}


class PricingClassification(str, Enum):
    """Explicit pricing provenance classification for every provider/model/operation tuple."""

    ZERO_COST_EXPLICIT = "zero_cost_explicit"
    PAID_PRICED_VERIFIED = "paid_priced_verified"
    PAID_PRICED_ESTIMATED = "paid_priced_estimated"
    UNPRICED_UNKNOWN = "unpriced_unknown"


# Exact (provider, model, operation_type) tuples explicitly allowed at $0.00 under local_free / free_tier.
# NOTE: No blanket provider-level bypasses; unknown models NEVER pass silently.
EXPLICIT_ZERO_COST_TUPLES: frozenset[tuple[str, str, str]] = frozenset(
    {
        # Local free execution
        ("local_faster_whisper", "base", "transcription"),
        ("kokoro_tts", "am_michael", "voice_narration"),
        ("kokoro_tts", "kokoro-82m-v1.0-int8", "voice_narration"),
        ("gemini_vox_svg", "gemini-animated-motion-v2", "image_generation"),
        ("gemini_vox_svg", "gemini-vox-svg-v1", "image_generation"),
        ("procedural_vox_svg", "procedural-motion-v2", "image_generation"),
        ("procedural_vox_svg", "procedural-vox-svg-v1", "image_generation"),
        ("ffmpeg_editorial", "editorial-card-1080x1920", "stock_media"),
        # External free-tier voice / image / archive
        ("edge_tts", "edge-neural-tts", "voice_narration"),
        ("cloudflare_aura", "@cf/deepgram/aura-2-en", "voice_narration"),
        ("cloudflare_aura", "aura-2-en", "voice_narration"),
        ("elevenlabs_free", "eleven_flash_v2_5", "voice_narration"),
        ("cloudflare_flux", "@cf/black-forest-labs/flux-1-schnell", "image_generation"),
        ("huggingface_flux", "black-forest-labs/FLUX.1-schnell", "image_generation"),
        ("wikimedia_commons", "commons-archival-photo", "stock_media"),
        ("wikimedia_commons", "commons-archival-video", "stock_media"),
        ("nasa_library", "nasa-image-api", "stock_media"),
        ("openverse", "openverse-api", "stock_media"),
        ("internet_archive", "archive-org-api", "stock_media"),
        ("pexels", "pexels-api", "stock_media"),
        ("pixabay", "pixabay-api", "stock_media"),
        # OpenAI-compatible free endpoints
        ("openai_compat_free", "openai/gpt-oss-120b", "text_generation"),
        ("openai_compat_free", "llama-3.3-70b-versatile", "text_generation"),
        ("openai_compat_free", "llama-3.1-8b-instant", "text_generation"),
    }
)

# Exact Gemini / Gemma text models eligible for $0 ONLY when GOOGLE_BILLING_MODE=ai_studio_free.
EXPLICIT_AI_STUDIO_FREE_MODELS: frozenset[str] = frozenset(
    {
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
        "gemma-4-26b-a4b-it",
        "gemini-3.7-flash",
        "gemini-3.6-flash",
        "gemini-3.8-flash",
        "gemini-3.5-flash",
        "gemma-4-31b-it",
    }
)

_EDGE_VOICE_RE = re.compile(r"^[a-z]{2}-[A-Z]{2}-[A-Za-z0-9]+Neural$")
_KOKORO_VOICE_PREFIX_RE = re.compile(r"^(?:af|am|bf|bm|ef|em|ff|hf|hm|if|im|jf|jm|pf|pm|zf|zm)_[a-z0-9_]+$")


def _to_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def canonical_pricing_model(provider: str, model: str, operation_type: str = "") -> str:
    """Map voice/source display identifiers to canonical pricing model keys WITHOUT masking unknown models."""
    p = (provider or "").strip()
    m = (model or "").strip()
    if p == "kokoro_tts":
        if m == "kokoro-82m-v1.0-int8" or m.startswith("kokoro-82m:") or _KOKORO_VOICE_PREFIX_RE.match(m):
            return "kokoro-82m-v1.0-int8"
    elif p == "edge_tts":
        if m == "edge-neural-tts" or _EDGE_VOICE_RE.match(m):
            return "edge-neural-tts"
    elif p == "cloudflare_aura":
        if m in {"@cf/deepgram/aura-2-en", "aura-2-en"} or m.startswith("aura-2:"):
            return "aura-2-en"
    elif p == "elevenlabs_free":
        if m == "eleven_flash_v2_5" or m.startswith("eleven_flash_v2_5:"):
            return "eleven_flash_v2_5"
    elif p == "openverse" and operation_type == "stock_media":
        return "openverse-api"
    elif p == "pexels" and operation_type == "stock_media":
        return "pexels-api"
    elif p == "pixabay" and operation_type == "stock_media":
        return "pixabay-api"
    elif p == "nasa_library" and operation_type == "stock_media":
        return "nasa-image-api"
    elif p == "internet_archive" and operation_type == "stock_media":
        return "archive-org-api"
    return m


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
    classification: PricingClassification = PricingClassification.ZERO_COST_EXPLICIT
    billing_tier: str | None = None
    effective_from: datetime | None = None
    effective_until: datetime | None = None


class CostEngine:
    """Enforces explicit pricing, spending limits, feature toggles, and atomic budget reservations."""

    def __init__(self, db: Session, settings: Settings | None = None):
        self.db = db
        self.settings = settings or get_settings()

    def effective_google_billing_mode(self) -> str:
        """Resolve explicit Google billing mode (never infers free tier from API-key prefix)."""
        raw_vertex = str(getattr(self.settings, "google_genai_use_vertexai", "false") or "false").strip().lower()
        if raw_vertex == "true":
            return "vertex_paid"
        mode = str(getattr(self.settings, "google_billing_mode", "ai_studio_free") or "ai_studio_free").strip().lower()
        if mode in {"ai_studio_free", "ai_studio_paid", "vertex_paid"}:
            return mode
        # Fail safe on unrecognized configuration
        return "vertex_paid"

    def _is_explicit_ai_studio_free(self, provider: str, model: str, operation_type: str) -> bool:
        return (
            provider == "google_gemini"
            and operation_type == "text_generation"
            and model in EXPLICIT_AI_STUDIO_FREE_MODELS
            and self.effective_google_billing_mode() == "ai_studio_free"
        )

    def get_or_create_budget_settings(self, owner_user_id: UUID, for_update: bool = False) -> BudgetSettings:
        stmt = select(BudgetSettings).where(BudgetSettings.owner_user_id == owner_user_id)
        if for_update:
            stmt = stmt.with_for_update()
        row = self.db.scalar(stmt)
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
            try:
                self.db.commit()
                self.db.refresh(row)
            except IntegrityError:
                self.db.rollback()
                row = self.db.scalar(stmt)
                assert row is not None
            if for_update:
                row = self.db.scalar(stmt)
                assert row is not None
        return row

    def get_active_reserved_usd(
        self,
        owner_user_id: UUID,
        production_id: UUID | None = None,
        exclude_reservation_id: UUID | None = None,
    ) -> Decimal:
        now = datetime.now(timezone.utc)
        conds = [
            UsageReservation.owner_user_id == owner_user_id,
            UsageReservation.status == "held",
            UsageReservation.expires_at > now,
            UsageReservation.credit_bucket.in_(["paid_api", "gemini_developer_credits", "cloud_infra"]),
        ]
        if production_id is not None:
            conds.append(UsageReservation.production_id == production_id)
        if exclude_reservation_id is not None:
            conds.append(UsageReservation.id != exclude_reservation_id)
        val = self.db.scalar(select(func.coalesce(func.sum(UsageReservation.reserved_usd), 0)).where(and_(*conds)))
        return Decimal(str(val or 0))

    def get_monthly_spend_usd(self, owner_user_id: UUID, include_reservations: bool = False) -> Decimal:
        """Sum spend in the current calendar month across billable buckets (optionally + active holds)."""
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
        if include_reservations:
            total += self.get_active_reserved_usd(owner_user_id)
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

    def get_production_spend_usd(self, production_id: UUID, include_reservations: bool = False, owner_user_id: UUID | None = None) -> Decimal:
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
        if include_reservations and owner_user_id is not None:
            total += self.get_active_reserved_usd(owner_user_id, production_id=production_id)
        return total

    def estimate_operation(
        self,
        owner_user_id: UUID,
        provider: str,
        model: str,
        operation_type: str,
        expected_units: Decimal | float | int,
    ) -> PreflightEstimate:
        """Estimate cost using explicit allowlists and effective provider_pricing records.

        Unknown or expired pricing records NEVER silently become $0.00.
        """
        units = Decimal(str(expected_units))
        canon_model = canonical_pricing_model(provider, model, operation_type)
        pricing = get_pricing_record(self.db, provider, canon_model, operation_type)

        # Case 1: Explicit Google AI Studio free-tier text generation (mode must be explicitly ai_studio_free)
        if self._is_explicit_ai_studio_free(provider, canon_model, operation_type):
            return PreflightEstimate(
                provider=provider,
                model=canon_model,
                operation_type=operation_type,
                expected_units=units,
                unit_type=pricing.unit_type if pricing else "1k_tokens",
                estimated_cost_usd=Decimal("0"),
                credit_bucket="free_tier",
                is_estimated=False,
                within_free_allowance=True,
                pricing_found=pricing is not None,
                classification=PricingClassification.ZERO_COST_EXPLICIT,
                billing_tier="free_tier",
                effective_from=_to_utc(pricing.effective_from) if pricing else None,
                effective_until=_to_utc(pricing.effective_until) if pricing else None,
            )

        # Case 2: No effective pricing record -> UNPRICED_UNKNOWN (never $0!)
        if pricing is None:
            return PreflightEstimate(
                provider=provider,
                model=canon_model,
                operation_type=operation_type,
                expected_units=units,
                unit_type="unknown",
                estimated_cost_usd=Decimal("0"),
                credit_bucket="paid_api",
                is_estimated=True,
                within_free_allowance=False,
                pricing_found=False,
                classification=PricingClassification.UNPRICED_UNKNOWN,
                billing_tier=None,
            )

        # Case 3: DB says free_tier / local_free at $0
        tier = str(getattr(pricing, "billing_tier", "paid_api") or "paid_api")
        if Decimal(str(pricing.unit_price_usd)) == 0:
            # Guard: free_tier Google text records CANNOT run as $0 when billing mode is paid/Vertex!
            if provider == "google_gemini" and operation_type == "text_generation":
                return PreflightEstimate(
                    provider=provider,
                    model=canon_model,
                    operation_type=operation_type,
                    expected_units=units,
                    unit_type=pricing.unit_type,
                    estimated_cost_usd=Decimal("0"),
                    credit_bucket="paid_api",
                    is_estimated=True,
                    within_free_allowance=False,
                    pricing_found=False,
                    classification=PricingClassification.UNPRICED_UNKNOWN,
                    billing_tier=tier,
                    effective_from=_to_utc(pricing.effective_from),
                    effective_until=_to_utc(pricing.effective_until),
                )
            if (provider, canon_model, operation_type) in EXPLICIT_ZERO_COST_TUPLES or tier == "local_free":
                return PreflightEstimate(
                    provider=provider,
                    model=canon_model,
                    operation_type=operation_type,
                    expected_units=units,
                    unit_type=pricing.unit_type,
                    estimated_cost_usd=Decimal("0"),
                    credit_bucket="free_tier",
                    is_estimated=False,
                    within_free_allowance=True,
                    pricing_found=True,
                    classification=PricingClassification.ZERO_COST_EXPLICIT,
                    billing_tier=tier,
                    effective_from=_to_utc(pricing.effective_from),
                    effective_until=_to_utc(pricing.effective_until),
                )
            # An arbitrary custom DB row with $0 and paid_api tier is treated as unpriced/invalid
            return PreflightEstimate(
                provider=provider,
                model=canon_model,
                operation_type=operation_type,
                expected_units=units,
                unit_type=pricing.unit_type,
                estimated_cost_usd=Decimal("0"),
                credit_bucket="paid_api",
                is_estimated=True,
                within_free_allowance=False,
                pricing_found=False,
                classification=PricingClassification.UNPRICED_UNKNOWN,
                billing_tier=tier,
                effective_from=_to_utc(pricing.effective_from),
                effective_until=_to_utc(pricing.effective_until),
            )

        # Case 4: Metered / paid pricing record
        classification = (
            PricingClassification.PAID_PRICED_ESTIMATED
            if pricing.is_estimated
            else PricingClassification.PAID_PRICED_VERIFIED
        )
        used_this_month = self.get_monthly_units_for_provider(owner_user_id, provider, canon_model, operation_type)
        free_cap = Decimal(str(pricing.free_monthly_units or 0))
        remaining_free = max(Decimal("0"), free_cap - used_this_month)

        billable_units = max(Decimal("0"), units - remaining_free)
        if billable_units == 0 and free_cap > 0:
            return PreflightEstimate(
                provider=provider,
                model=canon_model,
                operation_type=operation_type,
                expected_units=units,
                unit_type=pricing.unit_type,
                estimated_cost_usd=Decimal("0"),
                credit_bucket="free_tier",
                is_estimated=pricing.is_estimated,
                within_free_allowance=True,
                pricing_found=True,
                classification=classification,
                billing_tier=tier,
                effective_from=_to_utc(pricing.effective_from),
                effective_until=_to_utc(pricing.effective_until),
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
            model=canon_model,
            operation_type=operation_type,
            expected_units=units,
            unit_type=pricing.unit_type,
            estimated_cost_usd=est_cost,
            credit_bucket=bucket,
            is_estimated=pricing.is_estimated,
            within_free_allowance=False,
            pricing_found=True,
            classification=classification,
            billing_tier=tier,
            effective_from=_to_utc(pricing.effective_from),
            effective_until=_to_utc(pricing.effective_until),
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
        budget_override: BudgetSettings | None = None,
    ) -> PreflightEstimate:
        """Validate pricing classification, feature flags, and spending caps (incl. active reservations)."""
        if is_mock:
            if self.settings.app_env == "production":
                raise PaidIntegrationDisabledError("mock_provider_disallowed_in_production")
            return PreflightEstimate(
                provider=provider,
                model=model,
                operation_type=operation_type,
                expected_units=Decimal(str(expected_units)),
                unit_type="mock_unit",
                estimated_cost_usd=Decimal("0"),
                credit_bucket="free_tier",
                is_estimated=False,
                within_free_allowance=True,
                pricing_found=True,
                classification=PricingClassification.ZERO_COST_EXPLICIT,
                billing_tier="local_free",
            )

        estimate = self.estimate_operation(owner_user_id, provider, model, operation_type, expected_units)
        budget = budget_override or self.get_or_create_budget_settings(owner_user_id)

        # UNCONDITIONAL BLOCK for unpriced/unknown models (Decision A: even if allow_paid_api_calls=True!)
        if estimate.classification == PricingClassification.UNPRICED_UNKNOWN:
            raise PaidIntegrationDisabledError(f"unpriced_model:{provider}/{estimate.model}:{operation_type}")

        # Explicit integration flags (only block paid providers; explicit zero-cost local/free engines stay usable)
        if estimate.classification != PricingClassification.ZERO_COST_EXPLICIT:
            if operation_type == "video_generation" and not budget.video_generation_enabled:
                raise PaidIntegrationDisabledError("video_generation")
            if operation_type == "image_generation" and not budget.image_generation_enabled:
                raise PaidIntegrationDisabledError("image_generation")
            if operation_type == "voice_narration" and provider == "google_cloud_tts" and not budget.tts_enabled:
                raise PaidIntegrationDisabledError("google_cloud_tts")

        if estimate.estimated_cost_usd > 0 and not budget.allow_paid_api_calls:
            raise PaidIntegrationDisabledError("allow_paid_api_calls")

        # Only billable operations compete against monetary budget caps
        if estimate.estimated_cost_usd > 0:
            monthly_spend = self.get_monthly_spend_usd(owner_user_id, include_reservations=True)
            if monthly_spend + estimate.estimated_cost_usd > Decimal(str(budget.monthly_budget_usd)):
                self._flag_budget_exceeded(
                    owner_user_id, production_id, "Monthly expenditure limit (incl. active reservations) would be exceeded."
                )
                raise BudgetExceededError(
                    f"Monthly budget exceeded: committed ${monthly_spend:.4f} + est ${estimate.estimated_cost_usd:.4f} > limit ${budget.monthly_budget_usd}."
                )

            if production_id is not None:
                prod = self.db.get(Production, production_id)
                prod_cap = (
                    Decimal(str(prod.budget_cap_usd))
                    if prod and prod.budget_cap_usd is not None
                    else Decimal(str(budget.max_cost_per_video_usd))
                )
                prod_spend = self.get_production_spend_usd(
                    production_id, include_reservations=True, owner_user_id=owner_user_id
                )
                if prod_spend + estimate.estimated_cost_usd > prod_cap:
                    self._flag_budget_exceeded(owner_user_id, production_id, "Per-video budget cap would be exceeded.")
                    raise BudgetExceededError(
                        f"Per-video budget exceeded: committed ${prod_spend:.4f} + est ${estimate.estimated_cost_usd:.4f} > cap ${prod_cap}."
                    )

        if production_id is not None:
            if operation_type == "video_generation":
                used_video_secs = self.db.scalar(
                    select(func.coalesce(func.sum(UsageLedger.usage_units), 0)).where(
                        and_(
                            UsageLedger.production_id == production_id,
                            UsageLedger.operation_type == "video_generation",
                        )
                    )
                )
                if Decimal(str(used_video_secs or 0)) + estimate.expected_units > Decimal(
                    str(budget.max_generated_video_seconds)
                ):
                    self._flag_budget_exceeded(owner_user_id, production_id, "Maximum generated video seconds exceeded.")
                    raise BudgetExceededError(
                        f"Max generated video seconds ({budget.max_generated_video_seconds}s) exceeded for production."
                    )

            if operation_type == "image_generation" and estimate.classification != PricingClassification.ZERO_COST_EXPLICIT:
                img_attempts = self.db.scalar(
                    select(func.count(GenerationJob.id)).where(
                        and_(
                            GenerationJob.production_id == production_id,
                            GenerationJob.job_kind == "image",
                            GenerationJob.estimated_cost_usd > 0,
                        )
                    )
                )
                if (img_attempts or 0) + 1 > budget.max_image_attempts_per_production:
                    self._flag_budget_exceeded(owner_user_id, production_id, "Maximum image generation attempts exceeded.")
                    raise BudgetExceededError(
                        f"Max image attempts ({budget.max_image_attempts_per_production}) exceeded for production."
                    )

            if operation_type == "voice_narration" and estimate.estimated_cost_usd > 0:
                narr_spend = self.db.scalar(
                    select(func.coalesce(func.sum(UsageLedger.estimated_cost_usd), 0)).where(
                        and_(
                            UsageLedger.production_id == production_id,
                            UsageLedger.operation_type == "voice_narration",
                        )
                    )
                )
                if Decimal(str(narr_spend or 0)) + estimate.estimated_cost_usd > Decimal(
                    str(budget.max_narration_cost_usd)
                ):
                    self._flag_budget_exceeded(owner_user_id, production_id, "Maximum narration cost exceeded.")
                    raise BudgetExceededError(
                        f"Max narration cost (${budget.max_narration_cost_usd}) exceeded for production."
                    )

        return estimate

    def acquire_reservation(
        self,
        idempotency_key: str,
        owner_user_id: UUID,
        provider: str,
        model: str,
        operation_type: str,
        expected_units: Decimal | float | int,
        production_id: UUID | None = None,
        is_mock: bool = False,
        ttl_seconds: int = 600,
    ) -> tuple[UsageReservation, PreflightEstimate]:
        """Atomically reserve budget under a row-level lock on budget_settings (idempotent by key)."""
        budget = self.get_or_create_budget_settings(owner_user_id, for_update=True)

        existing = self.db.scalar(
            select(UsageReservation).where(UsageReservation.idempotency_key == idempotency_key)
        )
        if existing is not None:
            est = PreflightEstimate(
                provider=existing.provider,
                model=existing.model,
                operation_type=existing.operation_type,
                expected_units=Decimal(str(existing.expected_units)),
                unit_type=existing.unit_type,
                estimated_cost_usd=Decimal(str(existing.reserved_usd)),
                credit_bucket=existing.credit_bucket,
                is_estimated=True,
                within_free_allowance=Decimal(str(existing.reserved_usd)) == 0,
                pricing_found=True,
                classification=(
                    PricingClassification.ZERO_COST_EXPLICIT
                    if Decimal(str(existing.reserved_usd)) == 0
                    else PricingClassification.PAID_PRICED_ESTIMATED
                ),
            )
            return existing, est

        estimate = self.check_preflight_budget(
            owner_user_id=owner_user_id,
            provider=provider,
            model=model,
            operation_type=operation_type,
            expected_units=expected_units,
            production_id=production_id,
            is_mock=is_mock,
            budget_override=budget,
        )

        now = datetime.now(timezone.utc)
        res = UsageReservation(
            idempotency_key=idempotency_key,
            owner_user_id=owner_user_id,
            production_id=production_id,
            provider=provider,
            model=estimate.model,
            operation_type=operation_type,
            credit_bucket=estimate.credit_bucket,
            expected_units=estimate.expected_units,
            unit_type=estimate.unit_type,
            reserved_usd=estimate.estimated_cost_usd,
            status="held",
            expires_at=now + timedelta(seconds=max(30, int(ttl_seconds))),
        )
        self.db.add(res)
        try:
            self.db.commit()
            self.db.refresh(res)
        except IntegrityError:
            self.db.rollback()
            existing = self.db.scalar(
                select(UsageReservation).where(UsageReservation.idempotency_key == idempotency_key)
            )
            if existing is None:
                raise
            return existing, estimate
        return res, estimate

    def settle_reservation(
        self,
        reservation_id: UUID,
        actual_units: Decimal | float | int | None = None,
        actual_cost_usd: Decimal | float | None = None,
        generation_job_id: UUID | None = None,
        metadata: dict | None = None,
        record_ledger: bool = True,
    ) -> UsageReservation:
        """Idempotently settle a held reservation and post the corresponding UsageLedger entry."""
        res = self.db.scalar(
            select(UsageReservation).where(UsageReservation.id == reservation_id).with_for_update()
        )
        if res is None:
            raise ValueError(f"UsageReservation {reservation_id} not found.")
        if res.status == "settled":
            return res

        now = datetime.now(timezone.utc)
        units_used = Decimal(str(actual_units)) if actual_units is not None else Decimal(str(res.expected_units))
        act_dec = (
            Decimal(str(actual_cost_usd)).quantize(Decimal("0.000001"))
            if actual_cost_usd is not None
            else Decimal(str(res.reserved_usd))
        )

        if res.status in {"released", "expired"}:
            logger.warning(
                "Settling reservation %s that was previously '%s'; recording actual spend so ledger stays truthful.",
                res.id,
                res.status,
            )

        res.status = "settled"
        res.actual_cost_usd = act_dec
        res.settled_at = now
        res.updated_at = now

        if record_ledger:
            self.record_usage(
                owner_user_id=res.owner_user_id,
                provider=res.provider,
                model=res.model,
                operation_type=res.operation_type,
                usage_units=units_used,
                unit_type=res.unit_type,
                estimated_cost_usd=res.reserved_usd,
                actual_cost_usd=act_dec if actual_cost_usd is not None else None,
                credit_bucket=res.credit_bucket,
                is_estimated=actual_cost_usd is None,
                production_id=res.production_id,
                generation_job_id=generation_job_id,
                metadata={**(metadata or {}), "reservation_id": str(res.id)},
            )
        else:
            self.db.commit()
        self.db.refresh(res)
        return res

    def release_reservation(self, reservation_id: UUID, reason: str = "attempt_failed") -> UsageReservation | None:
        """Idempotently release a held reservation so failed attempts do not lock budget."""
        res = self.db.scalar(
            select(UsageReservation).where(UsageReservation.id == reservation_id).with_for_update()
        )
        if res is None:
            return None
        if res.status in {"settled", "released", "expired"}:
            return res
        res.status = "released"
        res.release_reason = reason[:500]
        res.updated_at = datetime.now(timezone.utc)
        self.db.commit()
        self.db.refresh(res)
        return res

    def recover_abandoned_reservations(self, now: datetime | None = None) -> int:
        """Expire stale held reservations whose lease elapsed and emit AuditLog records."""
        ref = _to_utc(now) or datetime.now(timezone.utc)
        stale = list(
            self.db.scalars(
                select(UsageReservation).where(
                    and_(
                        UsageReservation.status == "held",
                        UsageReservation.expires_at <= ref,
                    )
                )
            )
        )
        if not stale:
            return 0
        for res in stale:
            res.status = "expired"
            res.release_reason = "lease_expired_recovered"
            res.updated_at = ref
            self.db.add(
                AuditLog(
                    owner_user_id=res.owner_user_id,
                    actor="cost_engine",
                    action="reservation_expired",
                    resource_type="usage_reservation",
                    resource_id=str(res.id),
                    details={
                        "provider": res.provider,
                        "model": res.model,
                        "reserved_usd": float(res.reserved_usd),
                        "production_id": str(res.production_id) if res.production_id else None,
                    },
                )
            )
        self.db.commit()
        return len(stale)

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
