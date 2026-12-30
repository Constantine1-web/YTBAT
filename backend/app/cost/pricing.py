"""Configurable provider pricing records with staleness tracking."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from app.db.models import ProviderPricing

DEFAULT_PRICING_SEED: list[dict] = [
    {
        "provider": "google_gemini",
        "model": "gemini-3.5-flash",
        "operation_type": "text_generation",
        "unit_type": "1k_tokens",
        "unit_price_usd": Decimal("0.00050000"),
        "free_monthly_units": Decimal("0"),
        "is_estimated": True,
        "source_url": "https://ai.google.dev/gemini-api/docs/pricing",
        "notes": "Blended estimate for research/script tokens; configurable in Settings.",
    },
    {
        "provider": "google_omni",
        "model": "gemini-omni-1.2-flash",
        "operation_type": "video_generation",
        "unit_type": "video_second",
        "unit_price_usd": Decimal("0.08500000"),
        "free_monthly_units": Decimal("0"),
        "is_estimated": True,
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
        "source_url": "https://cloud.google.com/text-to-speech/pricing",
        "notes": "Google Cloud TTS Standard: 4M free chars/month, then $4 per 1M chars.",
    },
    {
        "provider": "local_faster_whisper",
        "model": "base",
        "operation_type": "transcription",
        "unit_type": "audio_second",
        "unit_price_usd": Decimal("0"),
        "free_monthly_units": Decimal("0"),
        "is_estimated": False,
        "source_url": None,
        "notes": "Local Faster-Whisper execution (zero API fee).",
    },
    {
        "provider": "gemini_vox_svg",
        "model": "gemini-vox-svg-v1",
        "operation_type": "image_generation",
        "unit_type": "image",
        "unit_price_usd": Decimal("0"),
        "free_monthly_units": Decimal("999999"),
        "is_estimated": False,
        "source_url": None,
        "notes": "100% original line-matched Vox SVG illustrations authored by free-tier Gemini LLM and rasterized locally via FFmpeg librsvg.",
    },
    {
        "provider": "procedural_vox_svg",
        "model": "procedural-vox-svg-v1",
        "operation_type": "image_generation",
        "unit_type": "image",
        "unit_price_usd": Decimal("0"),
        "free_monthly_units": Decimal("999999"),
        "is_estimated": False,
        "source_url": None,
        "notes": "Local deterministic Vox vector graphic fallback rendered via FFmpeg librsvg (zero API fee).",
    },
    {
        "provider": "cloudflare_flux",
        "model": "@cf/black-forest-labs/flux-1-schnell",
        "operation_type": "image_generation",
        "unit_type": "image",
        "unit_price_usd": Decimal("0"),
        "free_monthly_units": Decimal("4500"),
        "is_estimated": False,
        "source_url": "https://developers.cloudflare.com/workers-ai/platform/pricing/",
        "notes": "Cloudflare Workers AI free tier: 10,000 neurons/day with no credit card (~150+ images/day).",
    },
    {
        "provider": "huggingface_flux",
        "model": "black-forest-labs/FLUX.1-schnell",
        "operation_type": "image_generation",
        "unit_type": "image",
        "unit_price_usd": Decimal("0"),
        "free_monthly_units": Decimal("1000"),
        "is_estimated": True,
        "source_url": "https://huggingface.co/docs/inference-providers",
        "notes": "Hugging Face free-tier Inference API for original AI images.",
    },
    {
        "provider": "kokoro_tts",
        "model": "kokoro-82m-v1.0-int8",
        "operation_type": "voice_narration",
        "unit_type": "character",
        "unit_price_usd": Decimal("0"),
        "free_monthly_units": Decimal("9999999"),
        "is_estimated": False,
        "source_url": "https://huggingface.co/onnx-community/Kokoro-82M-v1.0-ONNX",
        "notes": "Open-weight Apache-2.0 Kokoro-82M neural TTS running locally at $0.00 unlimited.",
    },
    {
        "provider": "cloudflare_aura",
        "model": "@cf/deepgram/aura-2-en",
        "operation_type": "voice_narration",
        "unit_type": "character",
        "unit_price_usd": Decimal("0"),
        "free_monthly_units": Decimal("200000"),
        "is_estimated": False,
        "source_url": "https://developers.cloudflare.com/workers-ai/",
        "notes": "Cloudflare Workers AI Deepgram Aura-2 within 10k free neurons/day (no credit card).",
    },
    {
        "provider": "elevenlabs_free",
        "model": "eleven_flash_v2_5",
        "operation_type": "voice_narration",
        "unit_type": "character",
        "unit_price_usd": Decimal("0"),
        "free_monthly_units": Decimal("10000"),
        "is_estimated": False,
        "source_url": "https://elevenlabs.io/pricing",
        "notes": "Optional owner ElevenLabs free tier (10k credits/month, no credit card, non-commercial attribution).",
    },
]


def ensure_default_pricing_seeded(db: Session) -> None:
    """Seed baseline pricing records if table is empty (useful for SQLite local dev)."""
    existing = db.scalar(select(ProviderPricing.id).limit(1))
    if existing is not None:
        return
    now = datetime.now(timezone.utc)
    for row in DEFAULT_PRICING_SEED:
        db.add(ProviderPricing(**row, last_verified_at=now))
    db.commit()


def get_pricing_record(
    db: Session,
    provider: str,
    model: str,
    operation_type: str,
) -> ProviderPricing | None:
    """Retrieve configured pricing record for a provider/model/operation tuple."""
    ensure_default_pricing_seeded(db)
    return db.scalar(
        select(ProviderPricing).where(
            and_(
                ProviderPricing.provider == provider,
                ProviderPricing.model == model,
                ProviderPricing.operation_type == operation_type,
            )
        )
    )


def is_pricing_stale(record: ProviderPricing, max_age_days: int = 30) -> bool:
    """Return True if the pricing verification timestamp exceeds max_age_days."""
    verified = record.last_verified_at
    if verified.tzinfo is None:
        verified = verified.replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - verified) > timedelta(days=max_age_days)
