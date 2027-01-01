"""Billing, provider pricing configuration, and usage ledger API routes."""

from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import AuthenticatedOwner, get_current_owner
from app.core.rate_limit import rate_limit_owner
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
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> list[dict]:
    from app.cost.pricing import is_pricing_effective

    ensure_default_pricing_seeded(db)
    engine = CostEngine(db)
    rows = list(db.scalars(select(ProviderPricing).order_by(ProviderPricing.provider, ProviderPricing.model)))
    out: list[dict] = []
    for r in rows:
        est = engine.estimate_operation(owner.user_id, r.provider, r.model, r.operation_type, 1)
        out.append(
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
                "is_effective": is_pricing_effective(r),
                "billing_tier": getattr(r, "billing_tier", "paid_api"),
                "classification": est.classification.value,
                "effective_from": r.effective_from.isoformat() if getattr(r, "effective_from", None) else None,
                "effective_until": r.effective_until.isoformat() if getattr(r, "effective_until", None) else None,
                "source_url": r.source_url,
                "last_verified_at": r.last_verified_at.isoformat(),
                "notes": r.notes,
            }
        )
    return out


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
    db: Session = Depends(get_db),
) -> dict:
    """Inspect active free-tier LLM rotation models, per-model cooldown state, and secondary failover readiness."""
    return get_llm_pool_status(db=db)


@router.post("/llm-pool/reset-cooldowns")
def reset_llm_cooldowns(
    _owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> dict:
    """Clear shared DB and in-memory model quota cooldowns across backend and worker processes."""
    from app.providers.gemini_llm import clear_model_cooldowns

    ok = clear_model_cooldowns(db=db)
    if not ok:
        raise HTTPException(
            status_code=503,
            detail="Failed to clear durable LLM cooldown state in PostgreSQL; local cache left unchanged.",
        )
    return {"reset": True, "pool": get_llm_pool_status(db=db)}


class CloudflareConfigRequest(BaseModel):
    account_id: str = Field(min_length=6, max_length=128)
    ai_api_token: str | None = Field(default=None, max_length=300)
    r2_access_key_id: str | None = Field(default=None, max_length=200)
    r2_secret_access_key: str | None = Field(default=None, max_length=300)
    r2_bucket_name: str | None = Field(default=None, max_length=128)
    r2_public_base_url: str | None = Field(default=None, max_length=300)
    verify_flux: bool = True


@router.get("/visual-engine")
def read_visual_engine_status(
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> dict:
    """Inspect active zero-stock original AI visual engines and optional free-tier raster providers."""
    from app.config import get_settings
    from app.providers.cloudflare_creds import get_cloudflare_credentials

    settings = get_settings()
    budget = CostEngine(db).get_or_create_budget_settings(owner.user_id)
    cf = get_cloudflare_credentials(db, owner.user_id, settings)
    cf_ready = bool(cf["account_id"] and cf["ai_api_token"])
    r2_ready = bool(cf["account_id"] and cf["r2_access_key_id"] and cf["r2_secret_access_key"] and cf["r2_bucket_name"])
    hf_ready = bool(settings.huggingface_api_key.strip())
    paid_img_ready = bool(budget.image_generation_enabled and budget.allow_paid_api_calls)

    return {
        "original_visuals_only": bool(settings.original_visuals_only),
        "cloudflare": {
            "account_id_masked": f"...{cf['account_id'][-6:]}" if len(cf["account_id"]) > 6 else "",
            "ai_configured": cf_ready,
            "r2_configured": r2_ready,
            "r2_bucket_name": cf["r2_bucket_name"],
            "source": cf["source"],
        },
        "engines": [
            {
                "id": "gemini_vox_svg",
                "name": "3-Layer Animated Motion Graphics (Gemini)",
                "cost_label": "$0.00 · Active",
                "status": "active" if settings.ai_svg_illustration_enabled else "disabled",
                "description": "Generates bespoke 3-layer 1080×1920 scenes animated into real 30fps MP4 clips with parallax & timed callout reveals.",
            },
            {
                "id": "cloudflare_flux",
                "name": "Cloudflare Workers AI (FLUX.1-schnell)",
                "cost_label": "$0.00 · No card (10k neurons/day)",
                "status": "configured" if cf_ready else "optional_free_no_card",
                "description": "Connect Cloudflare Account ID & Workers AI token for painterly FLUX illustrations animated into MP4 scenes (~150+ images/day free).",
            },
            {
                "id": "huggingface_flux",
                "name": "Hugging Face Inference (FLUX.1-schnell)",
                "cost_label": "$0.00 · Free token",
                "status": "configured" if hf_ready else "optional_free_no_card",
                "description": "Set HUGGINGFACE_API_KEY as an optional free-tier raster AI illustration engine.",
            },
            {
                "id": "google_gemini_image",
                "name": "Gemini Native Image",
                "cost_label": "Paid GCP billing required",
                "status": "enabled" if paid_img_ready else "disabled_billing_guard",
                "description": "Disabled automatically while Paid API opt-in is off to keep every Short strictly at $0.00.",
            },
        ],
    }


@router.post("/cloudflare/configure")
def configure_cloudflare_integration(
    payload: CloudflareConfigRequest,
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> dict:
    """Encrypt & store Cloudflare Workers AI (FLUX.1-schnell) and optional R2 credentials with optional live check."""
    from app.config import get_settings
    from app.providers.cloudflare_creds import get_cloudflare_credentials, save_cloudflare_credentials
    from app.providers.original_visuals import CloudflareFluxGenerator

    settings = get_settings()
    saved = save_cloudflare_credentials(
        db,
        owner.user_id,
        account_id=payload.account_id,
        ai_api_token=payload.ai_api_token,
        r2_access_key_id=payload.r2_access_key_id,
        r2_secret_access_key=payload.r2_secret_access_key,
        r2_bucket_name=payload.r2_bucket_name,
        r2_public_base_url=payload.r2_public_base_url,
        settings=settings,
    )
    verified = False
    verify_detail = "Saved encrypted credentials."
    if payload.verify_flux and saved["ai_configured"]:
        creds = get_cloudflare_credentials(db, owner.user_id, settings)
        try:
            res = CloudflareFluxGenerator(
                settings=settings,
                account_id_override=creds["account_id"],
                api_token_override=creds["ai_api_token"],
            ).generate(prompt="Minimalist glowing paper cutout lighthouse icon, dark slate backdrop, clean shapes", num_steps=2)
            verified = len(res.media_bytes) > 4096
            verify_detail = f"Cloudflare FLUX.1-schnell verified ({len(res.media_bytes)} bytes, $0.00 free tier)."
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Saved Account ID, but FLUX verification failed: {exc}") from exc

    return {
        "status": "configured",
        "verified": verified,
        "detail": verify_detail,
        **saved,
    }


class ElevenLabsConfigRequest(BaseModel):
    api_key: str = Field(min_length=10, max_length=256)


class VoicePreviewRequest(BaseModel):
    provider: str = Field(default="kokoro_tts", max_length=40)
    voice_name: str = Field(default="am_michael", max_length=120)
    speaking_rate: float = Field(default=1.02, ge=0.75, le=1.35)
    pitch: float = Field(default=0.0, ge=-4.0, le=4.0)
    sample_text: str = Field(
        default="Wait — why does every modern airplane window have rounded corners? Look closely at 1954.",
        max_length=320,
    )


@router.get("/voice-engine")
def read_voice_engine_status(
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> dict:
    """List $0 expressive voice engines, configured credentials, and studio voice catalogs."""
    from app.config import get_settings
    from app.providers.cloudflare_creds import get_cloudflare_credentials, get_elevenlabs_api_key
    from app.providers.voice_cloudflare import AURA_SPEAKER_CATALOG
    from app.providers.voice_elevenlabs import ELEVENLABS_DEFAULT_VOICES
    from app.providers.voice_kokoro import KOKORO_VOICE_CATALOG

    settings = get_settings()
    cf = get_cloudflare_credentials(db, owner.user_id, settings)
    cf_ready = bool(cf["account_id"] and cf["ai_api_token"])
    el_ready = bool(get_elevenlabs_api_key(db, owner.user_id, settings))

    return {
        "default_provider": settings.voice_provider,
        "providers": [
            {
                "id": "kokoro_tts",
                "name": "Kokoro-82M Studio Neural",
                "cost_label": "$0.00 · Unlimited (Built-in)",
                "status": "active" if settings.kokoro_enabled else "disabled",
                "commercial_safe": True,
                "description": "Consistent, warm open-weight neural voice with beat-by-beat emotional prosody and zero daily limits or speaker switching.",
                "voices": KOKORO_VOICE_CATALOG,
            },
            {
                "id": "cloudflare_aura",
                "name": "Cloudflare Deepgram Aura-2",
                "cost_label": "$0.00 · 10k neurons/day (No card)",
                "status": "configured" if cf_ready else "optional_free_no_card",
                "commercial_safe": True,
                "description": "Natural conversational & documentary voices powered by your free Cloudflare Workers AI token (~8-10 Shorts/day free).",
                "voices": AURA_SPEAKER_CATALOG,
            },
            {
                "id": "elevenlabs_free",
                "name": "ElevenLabs Expressive Free Tier",
                "cost_label": "$0.00 · 10k chars/mo (Free key)",
                "status": "configured" if el_ready else "optional_free_no_card",
                "commercial_safe": False,
                "description": "Studio-grade emotional delivery via your optional ElevenLabs free-tier key (non-commercial attribution on free plan).",
                "voices": ELEVENLABS_DEFAULT_VOICES,
            },
            {
                "id": "edge_tts",
                "name": "Microsoft Edge Neural (Voice-Locked)",
                "cost_label": "$0.00 · Unlimited",
                "status": "active" if settings.edge_tts_enabled else "disabled",
                "commercial_safe": True,
                "description": "Voice-locked cloud neural fallback with beat-by-beat pacing (no longer swaps accents across retries).",
                "voices": [
                    {"id": "en-US-AndrewMultilingualNeural", "label": "Andrew · Warm Storyteller"},
                    {"id": "en-US-BrianMultilingualNeural", "label": "Brian · Natural Documentary"},
                    {"id": "en-US-ChristopherNeural", "label": "Christopher · Deep Suspense"},
                    {"id": "en-US-GuyNeural", "label": "Guy · Energetic Creator"},
                    {"id": "en-US-AvaMultilingualNeural", "label": "Ava · Crisp Host"},
                    {"id": "en-US-AriaNeural", "label": "Aria · Bright Lifestyle"},
                    {"id": "en-GB-RyanNeural", "label": "Ryan · British Documentary"},
                ],
            },
        ],
    }


@router.post("/elevenlabs/configure")
def configure_elevenlabs_key(
    payload: ElevenLabsConfigRequest,
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> dict:
    """Encrypt & store optional owner ElevenLabs free-tier API key."""
    from app.providers.cloudflare_creds import save_elevenlabs_api_key

    save_elevenlabs_api_key(db, owner.user_id, payload.api_key)
    return {"status": "configured", "detail": "ElevenLabs API key encrypted and saved ($0 free tier ready)."}


@router.post("/voice-preview", dependencies=[Depends(rate_limit_owner("voice_preview", 15, 60))])
def preview_voice_sample(
    payload: VoicePreviewRequest,
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> Response:
    """Synthesize a short expressive voice sample in real time so the owner can audition voices in Settings."""
    from app.config import get_settings
    from app.core.exceptions import DomainError
    from app.cost.hooks import ProviderCostHooks
    from app.providers.factory import get_voice_provider

    settings = get_settings()
    budget = CostEngine(db, settings).get_or_create_budget_settings(owner.user_id)
    effective_settings = settings.model_copy(update={"google_cloud_tts_enabled": bool(budget.tts_enabled)})
    voice_hooks = ProviderCostHooks(
        db=db,
        owner_user_id=owner.user_id,
        operation_type="voice_narration",
        expected_units=len(payload.sample_text),
        scope="voice_preview",
        record_ledger=True,
    )
    try:
        provider = get_voice_provider(
            settings=effective_settings,
            use_mock=False,
            provider_override=payload.provider,
            db=db,
            owner_user_id=owner.user_id,
            cost_hooks=voice_hooks,
        )
        # Paid single Google Cloud TTS provider is returned unwrapped; preflight explicitly
        if provider.provider_name == "google_cloud_tts":
            res_id = voice_hooks.preflight(provider.provider_name, payload.voice_name)
            try:
                res = provider.synthesize(
                    text=payload.sample_text,
                    voice_name=payload.voice_name,
                    speaking_rate=payload.speaking_rate,
                    pitch=payload.pitch,
                )
                voice_hooks.settle(res_id, provider=res.provider, model=res.model, actual_units=len(payload.sample_text))
            except Exception as synth_exc:
                voice_hooks.release(res_id, reason=str(synth_exc)[:120])
                raise
        else:
            res = provider.synthesize(
                text=payload.sample_text,
                voice_name=payload.voice_name,
                speaking_rate=payload.speaking_rate,
                pitch=payload.pitch,
            )
        return Response(
            content=res.audio_bytes,
            media_type=res.mime_type or "audio/wav",
            headers={"X-YTBAT-Voice-Provider": str(res.provider), "X-YTBAT-Voice-Model": str(res.model)},
        )
    except DomainError as exc:
        raise exc.to_http() from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Voice audition failed: {exc}") from exc
