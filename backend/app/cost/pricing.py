"""Configurable provider pricing records with provenance, billing tiers, and effective windows."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from app.db.models import ProviderPricing

DEFAULT_PRICING_SEED: list[dict] = [
    # --- Paid / metered baseline records (kept verbatim with migration 0001) ---
    {
        "provider": "google_gemini",
        "model": "gemini-3.5-flash",
        "operation_type": "text_generation",
        "unit_type": "1k_tokens",
        "unit_price_usd": Decimal("0.00050000"),
        "free_monthly_units": Decimal("0"),
        "is_estimated": True,
        "billing_tier": "paid_api",
        "source_url": "https://ai.google.dev/gemini-api/docs/pricing",
        "notes": "Blended estimate for paid/Vertex text tokens; free AI Studio mode requires GOOGLE_BILLING_MODE=ai_studio_free.",
    },
    {
        "provider": "google_omni",
        "model": "gemini-omni-1.2-flash",
        "operation_type": "video_generation",
        "unit_type": "video_second",
        "unit_price_usd": Decimal("0.08500000"),
        "free_monthly_units": Decimal("0"),
        "is_estimated": True,
        "billing_tier": "paid_api",
        "source_url": "https://ai.google.dev/gemini-api/docs/pricing",
        "notes": "Estimated effective per-second rate for 720p video via v1beta Interactions API.",
    },
    {
        "provider": "google_veo",
        "model": "veo-3.1-generate-001",
        "operation_type": "video_generation",
        "unit_type": "video_second",
        "unit_price_usd": Decimal("0.40000000"),
        "free_monthly_units": Decimal("0"),
        "is_estimated": True,
        "billing_tier": "paid_api",
        "source_url": "https://docs.cloud.google.com/gemini/platform/models/veo/3-1-generate",
        "notes": "Vertex AI GA Veo 3.1 baseline rate estimate.",
    },
    {
        "provider": "google_gemini",
        "model": "gemini-3.1-flash-lite-image",
        "operation_type": "image_generation",
        "unit_type": "image",
        "unit_price_usd": Decimal("0.03900000"),
        "free_monthly_units": Decimal("0"),
        "is_estimated": True,
        "billing_tier": "paid_api",
        "source_url": "https://ai.google.dev/gemini-api/docs/image-generation",
        "notes": "Native Gemini image generation requires paid billing tier.",
    },
    {
        "provider": "google_cloud_tts",
        "model": "en-US-Neural2-J",
        "operation_type": "voice_narration",
        "unit_type": "character",
        "unit_price_usd": Decimal("0.00001600"),
        "free_monthly_units": Decimal("1000000"),
        "is_estimated": False,
        "billing_tier": "paid_api",
        "source_url": "https://cloud.google.com/text-to-speech/pricing",
        "notes": "Google Cloud TTS Neural2: 1M free chars/month, then $16 per 1M chars.",
    },
    {
        "provider": "google_cloud_tts",
        "model": "en-US-Standard-D",
        "operation_type": "voice_narration",
        "unit_type": "character",
        "unit_price_usd": Decimal("0.00000400"),
        "free_monthly_units": Decimal("4000000"),
        "is_estimated": False,
        "billing_tier": "paid_api",
        "source_url": "https://cloud.google.com/text-to-speech/pricing",
        "notes": "Google Cloud TTS Standard: 4M free chars/month, then $4 per 1M chars.",
    },
    # --- Local free engines (zero external API charge) ---
    {
        "provider": "local_faster_whisper",
        "model": "base",
        "operation_type": "transcription",
        "unit_type": "audio_second",
        "unit_price_usd": Decimal("0"),
        "free_monthly_units": Decimal("0"),
        "is_estimated": False,
        "billing_tier": "local_free",
        "source_url": None,
        "notes": "Local Faster-Whisper execution (zero API fee).",
    },
    {
        "provider": "kokoro_tts",
        "model": "am_michael",
        "operation_type": "voice_narration",
        "unit_type": "character",
        "unit_price_usd": Decimal("0"),
        "free_monthly_units": Decimal("9999999"),
        "is_estimated": False,
        "billing_tier": "local_free",
        "source_url": "https://huggingface.co/onnx-community/Kokoro-82M-v1.0-ONNX",
        "notes": "Local open-weight Kokoro-82M neural TTS (Apache-2.0, zero API cost).",
    },
    {
        "provider": "kokoro_tts",
        "model": "kokoro-82m-v1.0-int8",
        "operation_type": "voice_narration",
        "unit_type": "character",
        "unit_price_usd": Decimal("0"),
        "free_monthly_units": Decimal("9999999"),
        "is_estimated": False,
        "billing_tier": "local_free",
        "source_url": "https://huggingface.co/onnx-community/Kokoro-82M-v1.0-ONNX",
        "notes": "Canonical local open-weight Kokoro-82M model ID (Apache-2.0, zero API cost).",
    },
    {
        "provider": "gemini_vox_svg",
        "model": "gemini-animated-motion-v2",
        "operation_type": "image_generation",
        "unit_type": "image",
        "unit_price_usd": Decimal("0"),
        "free_monthly_units": Decimal("999999"),
        "is_estimated": False,
        "billing_tier": "local_free",
        "source_url": None,
        "notes": "Original 3-layer SVG rendered locally via FFmpeg (underlying LLM call preflighted separately).",
    },
    {
        "provider": "gemini_vox_svg",
        "model": "gemini-vox-svg-v1",
        "operation_type": "image_generation",
        "unit_type": "image",
        "unit_price_usd": Decimal("0"),
        "free_monthly_units": Decimal("999999"),
        "is_estimated": False,
        "billing_tier": "local_free",
        "source_url": None,
        "notes": "Original Vox SVG rendered locally via FFmpeg (underlying LLM call preflighted separately).",
    },
    {
        "provider": "procedural_vox_svg",
        "model": "procedural-motion-v2",
        "operation_type": "image_generation",
        "unit_type": "image",
        "unit_price_usd": Decimal("0"),
        "free_monthly_units": Decimal("999999"),
        "is_estimated": False,
        "billing_tier": "local_free",
        "source_url": None,
        "notes": "Deterministic procedural vector SVG rendered locally via FFmpeg.",
    },
    {
        "provider": "procedural_vox_svg",
        "model": "procedural-vox-svg-v1",
        "operation_type": "image_generation",
        "unit_type": "image",
        "unit_price_usd": Decimal("0"),
        "free_monthly_units": Decimal("999999"),
        "is_estimated": False,
        "billing_tier": "local_free",
        "source_url": None,
        "notes": "Deterministic procedural vector SVG rendered locally via FFmpeg.",
    },
    {
        "provider": "ffmpeg_editorial",
        "model": "editorial-card-1080x1920",
        "operation_type": "stock_media",
        "unit_type": "free_unit",
        "unit_price_usd": Decimal("0"),
        "free_monthly_units": Decimal("999999"),
        "is_estimated": False,
        "billing_tier": "local_free",
        "source_url": None,
        "notes": "Local FFmpeg fallback editorial card (zero API cost).",
    },
    # --- Explicit free-tier external voice / image / archive providers ---
    {
        "provider": "edge_tts",
        "model": "edge-neural-tts",
        "operation_type": "voice_narration",
        "unit_type": "character",
        "unit_price_usd": Decimal("0"),
        "free_monthly_units": Decimal("9999999"),
        "is_estimated": False,
        "billing_tier": "free_tier",
        "source_url": "https://github.com/rany2/edge-tts",
        "notes": "Microsoft Edge Read Aloud neural voices (zero direct API cost).",
    },
    {
        "provider": "cloudflare_aura",
        "model": "@cf/deepgram/aura-2-en",
        "operation_type": "voice_narration",
        "unit_type": "character",
        "unit_price_usd": Decimal("0"),
        "free_monthly_units": Decimal("200000"),
        "is_estimated": False,
        "billing_tier": "free_tier",
        "source_url": "https://developers.cloudflare.com/workers-ai/",
        "notes": "Cloudflare Workers AI Deepgram Aura-2 free neuron allowance.",
    },
    {
        "provider": "cloudflare_aura",
        "model": "aura-2-en",
        "operation_type": "voice_narration",
        "unit_type": "character",
        "unit_price_usd": Decimal("0"),
        "free_monthly_units": Decimal("200000"),
        "is_estimated": False,
        "billing_tier": "free_tier",
        "source_url": "https://developers.cloudflare.com/workers-ai/",
        "notes": "Cloudflare Workers AI Deepgram Aura-2 canonical model ID.",
    },
    {
        "provider": "elevenlabs_free",
        "model": "eleven_flash_v2_5",
        "operation_type": "voice_narration",
        "unit_type": "character",
        "unit_price_usd": Decimal("0"),
        "free_monthly_units": Decimal("10000"),
        "is_estimated": False,
        "billing_tier": "free_tier",
        "source_url": "https://elevenlabs.io/pricing",
        "notes": "Optional ElevenLabs free plan (10k chars/mo, non-commercial attribution).",
    },
    {
        "provider": "cloudflare_flux",
        "model": "@cf/black-forest-labs/flux-1-schnell",
        "operation_type": "image_generation",
        "unit_type": "image",
        "unit_price_usd": Decimal("0"),
        "free_monthly_units": Decimal("4500"),
        "is_estimated": False,
        "billing_tier": "free_tier",
        "source_url": "https://developers.cloudflare.com/workers-ai/platform/pricing/",
        "notes": "Cloudflare Workers AI FLUX.1-schnell free daily neuron allowance.",
    },
    {
        "provider": "huggingface_flux",
        "model": "black-forest-labs/FLUX.1-schnell",
        "operation_type": "image_generation",
        "unit_type": "image",
        "unit_price_usd": Decimal("0"),
        "free_monthly_units": Decimal("1000"),
        "is_estimated": True,
        "billing_tier": "free_tier",
        "source_url": "https://huggingface.co/docs/inference-providers",
        "notes": "Optional Hugging Face Inference free-tier image generation.",
    },
    {
        "provider": "wikimedia_commons",
        "model": "commons-archival-photo",
        "operation_type": "stock_media",
        "unit_type": "free_unit",
        "unit_price_usd": Decimal("0"),
        "free_monthly_units": Decimal("999999"),
        "is_estimated": False,
        "billing_tier": "free_tier",
        "source_url": "https://commons.wikimedia.org/",
        "notes": "Wikimedia Commons public-domain/CC archival photos (zero API cost).",
    },
    {
        "provider": "wikimedia_commons",
        "model": "commons-archival-video",
        "operation_type": "stock_media",
        "unit_type": "free_unit",
        "unit_price_usd": Decimal("0"),
        "free_monthly_units": Decimal("999999"),
        "is_estimated": False,
        "billing_tier": "free_tier",
        "source_url": "https://commons.wikimedia.org/",
        "notes": "Wikimedia Commons public-domain/CC archival videos (zero API cost).",
    },
    {
        "provider": "nasa_library",
        "model": "nasa-image-api",
        "operation_type": "stock_media",
        "unit_type": "free_unit",
        "unit_price_usd": Decimal("0"),
        "free_monthly_units": Decimal("999999"),
        "is_estimated": False,
        "billing_tier": "free_tier",
        "source_url": "https://images-api.nasa.gov/",
        "notes": "NASA public-domain image and video library (zero API cost).",
    },
    {
        "provider": "openverse",
        "model": "openverse-api",
        "operation_type": "stock_media",
        "unit_type": "free_unit",
        "unit_price_usd": Decimal("0"),
        "free_monthly_units": Decimal("999999"),
        "is_estimated": False,
        "billing_tier": "free_tier",
        "source_url": "https://api.openverse.org/",
        "notes": "Openverse CC0/CC-BY media search API (zero API cost).",
    },
    {
        "provider": "internet_archive",
        "model": "archive-org-api",
        "operation_type": "stock_media",
        "unit_type": "free_unit",
        "unit_price_usd": Decimal("0"),
        "free_monthly_units": Decimal("999999"),
        "is_estimated": False,
        "billing_tier": "free_tier",
        "source_url": "https://archive.org/",
        "notes": "Internet Archive public-domain/CC media API (zero API cost).",
    },
    {
        "provider": "pexels",
        "model": "pexels-api",
        "operation_type": "stock_media",
        "unit_type": "free_unit",
        "unit_price_usd": Decimal("0"),
        "free_monthly_units": Decimal("999999"),
        "is_estimated": False,
        "billing_tier": "free_tier",
        "source_url": "https://www.pexels.com/api/",
        "notes": "Pexels free commercial API (requires owner API key).",
    },
    {
        "provider": "pixabay",
        "model": "pixabay-api",
        "operation_type": "stock_media",
        "unit_type": "free_unit",
        "unit_price_usd": Decimal("0"),
        "free_monthly_units": Decimal("999999"),
        "is_estimated": False,
        "billing_tier": "free_tier",
        "source_url": "https://pixabay.com/api/docs/",
        "notes": "Pixabay free commercial API (requires owner API key).",
    },
    # --- Google AI Studio free-tier text models (requires GOOGLE_BILLING_MODE=ai_studio_free) ---
    {
        "provider": "google_gemini",
        "model": "gemini-3.5-flash-lite",
        "operation_type": "text_generation",
        "unit_type": "1k_tokens",
        "unit_price_usd": Decimal("0"),
        "free_monthly_units": Decimal("0"),
        "is_estimated": False,
        "billing_tier": "free_tier",
        "source_url": "https://ai.google.dev/gemini-api/docs/pricing",
        "notes": "Google AI Studio free-tier text generation; valid ONLY when GOOGLE_BILLING_MODE=ai_studio_free.",
    },
    {
        "provider": "google_gemini",
        "model": "gemini-3.1-flash-lite",
        "operation_type": "text_generation",
        "unit_type": "1k_tokens",
        "unit_price_usd": Decimal("0"),
        "free_monthly_units": Decimal("0"),
        "is_estimated": False,
        "billing_tier": "free_tier",
        "source_url": "https://ai.google.dev/gemini-api/docs/pricing",
        "notes": "Google AI Studio free-tier fallback model; valid ONLY when GOOGLE_BILLING_MODE=ai_studio_free.",
    },
    {
        "provider": "google_gemini",
        "model": "gemma-4-26b-a4b-it",
        "operation_type": "text_generation",
        "unit_type": "1k_tokens",
        "unit_price_usd": Decimal("0"),
        "free_monthly_units": Decimal("0"),
        "is_estimated": False,
        "billing_tier": "free_tier",
        "source_url": "https://ai.google.dev/gemini-api/docs/pricing",
        "notes": "Google AI Studio free-tier Gemma fallback model; valid ONLY when GOOGLE_BILLING_MODE=ai_studio_free.",
    },
    {
        "provider": "google_gemini",
        "model": "gemini-3.7-flash",
        "operation_type": "text_generation",
        "unit_type": "1k_tokens",
        "unit_price_usd": Decimal("0"),
        "free_monthly_units": Decimal("0"),
        "is_estimated": False,
        "billing_tier": "free_tier",
        "source_url": "https://ai.google.dev/gemini-api/docs/pricing",
        "notes": "Google AI Studio free-tier fallback model; valid ONLY when GOOGLE_BILLING_MODE=ai_studio_free.",
    },
    {
        "provider": "google_gemini",
        "model": "gemini-3.6-flash",
        "operation_type": "text_generation",
        "unit_type": "1k_tokens",
        "unit_price_usd": Decimal("0"),
        "free_monthly_units": Decimal("0"),
        "is_estimated": False,
        "billing_tier": "free_tier",
        "source_url": "https://ai.google.dev/gemini-api/docs/pricing",
        "notes": "Google AI Studio free-tier fallback model; valid ONLY when GOOGLE_BILLING_MODE=ai_studio_free.",
    },
    {
        "provider": "google_gemini",
        "model": "gemini-3.8-flash",
        "operation_type": "text_generation",
        "unit_type": "1k_tokens",
        "unit_price_usd": Decimal("0"),
        "free_monthly_units": Decimal("0"),
        "is_estimated": False,
        "billing_tier": "free_tier",
        "source_url": "https://ai.google.dev/gemini-api/docs/pricing",
        "notes": "Google AI Studio free-tier fallback model; valid ONLY when GOOGLE_BILLING_MODE=ai_studio_free.",
    },
    {
        "provider": "google_gemini",
        "model": "gemma-4-31b-it",
        "operation_type": "text_generation",
        "unit_type": "1k_tokens",
        "unit_price_usd": Decimal("0"),
        "free_monthly_units": Decimal("0"),
        "is_estimated": False,
        "billing_tier": "free_tier",
        "source_url": "https://ai.google.dev/gemini-api/docs/pricing",
        "notes": "Google AI Studio free-tier Gemma fallback model; valid ONLY when GOOGLE_BILLING_MODE=ai_studio_free.",
    },
    # --- OpenAI-compatible free endpoints ---
    {
        "provider": "openai_compat_free",
        "model": "openai/gpt-oss-120b",
        "operation_type": "text_generation",
        "unit_type": "1k_tokens",
        "unit_price_usd": Decimal("0"),
        "free_monthly_units": Decimal("0"),
        "is_estimated": False,
        "billing_tier": "free_tier",
        "source_url": "https://console.groq.com/docs/rate-limits",
        "notes": "Optional free-tier OpenAI-compatible model (Groq/OpenRouter/Ollama).",
    },
    {
        "provider": "openai_compat_free",
        "model": "llama-3.3-70b-versatile",
        "operation_type": "text_generation",
        "unit_type": "1k_tokens",
        "unit_price_usd": Decimal("0"),
        "free_monthly_units": Decimal("0"),
        "is_estimated": False,
        "billing_tier": "free_tier",
        "source_url": "https://console.groq.com/docs/rate-limits",
        "notes": "Optional free-tier OpenAI-compatible fallback model.",
    },
    {
        "provider": "openai_compat_free",
        "model": "llama-3.1-8b-instant",
        "operation_type": "text_generation",
        "unit_type": "1k_tokens",
        "unit_price_usd": Decimal("0"),
        "free_monthly_units": Decimal("0"),
        "is_estimated": False,
        "billing_tier": "free_tier",
        "source_url": "https://console.groq.com/docs/rate-limits",
        "notes": "Optional free-tier OpenAI-compatible fallback model.",
    },
]


def _to_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def ensure_default_pricing_seeded(db: Session) -> int:
    """Insert missing baseline pricing records individually (never overwrites existing rows)."""
    existing_keys = {
        (row[0], row[1], row[2])
        for row in db.execute(
            select(ProviderPricing.provider, ProviderPricing.model, ProviderPricing.operation_type)
        ).all()
    }
    now = datetime.now(timezone.utc)
    inserted = 0
    for row in DEFAULT_PRICING_SEED:
        key = (row["provider"], row["model"], row["operation_type"])
        if key in existing_keys:
            continue
        db.add(ProviderPricing(**row, last_verified_at=now, effective_from=now))
        existing_keys.add(key)
        inserted += 1
    if inserted:
        db.commit()
    return inserted


def is_pricing_effective(record: ProviderPricing, now: datetime | None = None) -> bool:
    """Return True when the pricing record is active within [effective_from, effective_until)."""
    ref = _to_utc(now) if now is not None else datetime.now(timezone.utc)
    eff_from = getattr(record, "effective_from", None)
    if eff_from is not None and _to_utc(eff_from) > ref:
        return False
    eff_until = getattr(record, "effective_until", None)
    if eff_until is not None and _to_utc(eff_until) <= ref:
        return False
    return True


def get_pricing_record(
    db: Session,
    provider: str,
    model: str,
    operation_type: str,
    now: datetime | None = None,
) -> ProviderPricing | None:
    """Retrieve an effective pricing record for an exact (provider, model, operation_type) tuple."""
    ensure_default_pricing_seeded(db)
    rec = db.scalar(
        select(ProviderPricing).where(
            and_(
                ProviderPricing.provider == provider,
                ProviderPricing.model == model,
                ProviderPricing.operation_type == operation_type,
            )
        )
    )
    if rec is None:
        return None
    if not is_pricing_effective(rec, now=now):
        return None
    return rec


def is_pricing_stale(record: ProviderPricing, max_age_days: int = 30) -> bool:
    """Return True if the pricing verification timestamp exceeds max_age_days."""
    verified = _to_utc(record.last_verified_at)
    return (datetime.now(timezone.utc) - verified) > timedelta(days=max_age_days)
