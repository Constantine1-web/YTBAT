-- YouTube Automation Studio - Migration 0009: Cost Reservations & Pricing Provenance (Epic 1A)
-- Additive DDL + non-destructive seed upsert (preserves all existing provider_pricing rows).

-- 1. Provenance columns on provider_pricing
ALTER TABLE public.provider_pricing
    ADD COLUMN IF NOT EXISTS effective_from TIMESTAMPTZ NOT NULL DEFAULT NOW();

ALTER TABLE public.provider_pricing
    ADD COLUMN IF NOT EXISTS effective_until TIMESTAMPTZ;

ALTER TABLE public.provider_pricing
    ADD COLUMN IF NOT EXISTS billing_tier VARCHAR(32) NOT NULL DEFAULT 'paid_api';

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'public.provider_pricing'::regclass
          AND conname = 'chk_provider_pricing_billing_tier'
    ) THEN
        ALTER TABLE public.provider_pricing
            ADD CONSTRAINT chk_provider_pricing_billing_tier
            CHECK (billing_tier IN ('free_tier', 'local_free', 'paid_api', 'developer_credits'));
    END IF;
END $$;

UPDATE public.provider_pricing
SET billing_tier = 'local_free'
WHERE provider = 'local_faster_whisper' AND unit_price_usd = 0;

-- 2. Backfill missing explicit zero-cost & verified seed tuples (never overwrites existing rows)
INSERT INTO public.provider_pricing (
    provider, model, operation_type, unit_type, unit_price_usd, free_monthly_units,
    is_estimated, source_url, last_verified_at, notes, billing_tier
) VALUES
(
    'kokoro_tts', 'am_michael', 'voice_narration', 'character', 0, 9999999,
    FALSE, 'https://huggingface.co/onnx-community/Kokoro-82M-v1.0-ONNX', NOW(),
    'Local open-weight Kokoro-82M neural TTS (Apache-2.0, zero API cost).', 'local_free'
),
(
    'kokoro_tts', 'kokoro-82m-v1.0-int8', 'voice_narration', 'character', 0, 9999999,
    FALSE, 'https://huggingface.co/onnx-community/Kokoro-82M-v1.0-ONNX', NOW(),
    'Local open-weight Kokoro-82M neural TTS model ID (Apache-2.0, zero API cost).', 'local_free'
),
(
    'edge_tts', 'edge-neural-tts', 'voice_narration', 'character', 0, 9999999,
    FALSE, 'https://github.com/rany2/edge-tts', NOW(),
    'Microsoft Edge Read Aloud neural voices (zero direct API cost).', 'free_tier'
),
(
    'cloudflare_aura', '@cf/deepgram/aura-2-en', 'voice_narration', 'character', 0, 200000,
    FALSE, 'https://developers.cloudflare.com/workers-ai/', NOW(),
    'Cloudflare Workers AI Deepgram Aura-2 free neuron allowance.', 'free_tier'
),
(
    'cloudflare_aura', 'aura-2-en', 'voice_narration', 'character', 0, 200000,
    FALSE, 'https://developers.cloudflare.com/workers-ai/', NOW(),
    'Cloudflare Workers AI Deepgram Aura-2 canonical model ID.', 'free_tier'
),
(
    'elevenlabs_free', 'eleven_flash_v2_5', 'voice_narration', 'character', 0, 10000,
    FALSE, 'https://elevenlabs.io/pricing', NOW(),
    'Optional ElevenLabs free plan (10k chars/mo, non-commercial attribution).', 'free_tier'
),
(
    'gemini_vox_svg', 'gemini-animated-motion-v2', 'image_generation', 'image', 0, 999999,
    FALSE, NULL, NOW(),
    'Original 3-layer SVG rendered locally via FFmpeg (underlying LLM call preflighted separately).', 'local_free'
),
(
    'gemini_vox_svg', 'gemini-vox-svg-v1', 'image_generation', 'image', 0, 999999,
    FALSE, NULL, NOW(),
    'Original Vox SVG rendered locally via FFmpeg (underlying LLM call preflighted separately).', 'local_free'
),
(
    'procedural_vox_svg', 'procedural-motion-v2', 'image_generation', 'image', 0, 999999,
    FALSE, NULL, NOW(),
    'Deterministic procedural vector SVG rendered locally via FFmpeg.', 'local_free'
),
(
    'procedural_vox_svg', 'procedural-vox-svg-v1', 'image_generation', 'image', 0, 999999,
    FALSE, NULL, NOW(),
    'Deterministic procedural vector SVG rendered locally via FFmpeg.', 'local_free'
),
(
    'cloudflare_flux', '@cf/black-forest-labs/flux-1-schnell', 'image_generation', 'image', 0, 4500,
    FALSE, 'https://developers.cloudflare.com/workers-ai/platform/pricing/', NOW(),
    'Cloudflare Workers AI FLUX.1-schnell free daily neuron allowance.', 'free_tier'
),
(
    'huggingface_flux', 'black-forest-labs/FLUX.1-schnell', 'image_generation', 'image', 0, 1000,
    TRUE, 'https://huggingface.co/docs/inference-providers', NOW(),
    'Optional Hugging Face Inference free-tier image generation.', 'free_tier'
),
(
    'ffmpeg_editorial', 'editorial-card-1080x1920', 'stock_media', 'free_unit', 0, 999999,
    FALSE, NULL, NOW(),
    'Local FFmpeg fallback editorial card (zero API cost).', 'local_free'
),
(
    'wikimedia_commons', 'commons-archival-photo', 'stock_media', 'free_unit', 0, 999999,
    FALSE, 'https://commons.wikimedia.org/', NOW(),
    'Wikimedia Commons public-domain/CC archival photos (zero API cost).', 'free_tier'
),
(
    'wikimedia_commons', 'commons-archival-video', 'stock_media', 'free_unit', 0, 999999,
    FALSE, 'https://commons.wikimedia.org/', NOW(),
    'Wikimedia Commons public-domain/CC archival videos (zero API cost).', 'free_tier'
),
(
    'nasa_library', 'nasa-image-api', 'stock_media', 'free_unit', 0, 999999,
    FALSE, 'https://images-api.nasa.gov/', NOW(),
    'NASA public-domain image and video library (zero API cost).', 'free_tier'
),
(
    'openverse', 'openverse-api', 'stock_media', 'free_unit', 0, 999999,
    FALSE, 'https://api.openverse.org/', NOW(),
    'Openverse CC0/CC-BY media search API (zero API cost).', 'free_tier'
),
(
    'internet_archive', 'archive-org-api', 'stock_media', 'free_unit', 0, 999999,
    FALSE, 'https://archive.org/', NOW(),
    'Internet Archive public-domain/CC media API (zero API cost).', 'free_tier'
),
(
    'pexels', 'pexels-api', 'stock_media', 'free_unit', 0, 999999,
    FALSE, 'https://www.pexels.com/api/', NOW(),
    'Pexels free commercial API (requires owner API key).', 'free_tier'
),
(
    'pixabay', 'pixabay-api', 'stock_media', 'free_unit', 0, 999999,
    FALSE, 'https://pixabay.com/api/docs/', NOW(),
    'Pixabay free commercial API (requires owner API key).', 'free_tier'
),
(
    'google_gemini', 'gemini-3.5-flash-lite', 'text_generation', '1k_tokens', 0, 0,
    FALSE, 'https://ai.google.dev/gemini-api/docs/pricing', NOW(),
    'Google AI Studio free-tier text generation; valid ONLY when GOOGLE_BILLING_MODE=ai_studio_free.', 'free_tier'
),
(
    'google_gemini', 'gemini-3.1-flash-lite', 'text_generation', '1k_tokens', 0, 0,
    FALSE, 'https://ai.google.dev/gemini-api/docs/pricing', NOW(),
    'Google AI Studio free-tier fallback model; valid ONLY when GOOGLE_BILLING_MODE=ai_studio_free.', 'free_tier'
),
(
    'google_gemini', 'gemma-4-26b-a4b-it', 'text_generation', '1k_tokens', 0, 0,
    FALSE, 'https://ai.google.dev/gemini-api/docs/pricing', NOW(),
    'Google AI Studio free-tier Gemma fallback model; valid ONLY when GOOGLE_BILLING_MODE=ai_studio_free.', 'free_tier'
),
(
    'google_gemini', 'gemini-3.7-flash', 'text_generation', '1k_tokens', 0, 0,
    FALSE, 'https://ai.google.dev/gemini-api/docs/pricing', NOW(),
    'Google AI Studio free-tier fallback model; valid ONLY when GOOGLE_BILLING_MODE=ai_studio_free.', 'free_tier'
),
(
    'google_gemini', 'gemini-3.6-flash', 'text_generation', '1k_tokens', 0, 0,
    FALSE, 'https://ai.google.dev/gemini-api/docs/pricing', NOW(),
    'Google AI Studio free-tier fallback model; valid ONLY when GOOGLE_BILLING_MODE=ai_studio_free.', 'free_tier'
),
(
    'google_gemini', 'gemini-3.8-flash', 'text_generation', '1k_tokens', 0, 0,
    FALSE, 'https://ai.google.dev/gemini-api/docs/pricing', NOW(),
    'Google AI Studio free-tier fallback model; valid ONLY when GOOGLE_BILLING_MODE=ai_studio_free.', 'free_tier'
),
(
    'google_gemini', 'gemma-4-31b-it', 'text_generation', '1k_tokens', 0, 0,
    FALSE, 'https://ai.google.dev/gemini-api/docs/pricing', NOW(),
    'Google AI Studio free-tier Gemma fallback model; valid ONLY when GOOGLE_BILLING_MODE=ai_studio_free.', 'free_tier'
),
(
    'openai_compat_free', 'openai/gpt-oss-120b', 'text_generation', '1k_tokens', 0, 0,
    FALSE, 'https://console.groq.com/docs/rate-limits', NOW(),
    'Optional free-tier OpenAI-compatible model (Groq/OpenRouter/Ollama).', 'free_tier'
),
(
    'openai_compat_free', 'llama-3.3-70b-versatile', 'text_generation', '1k_tokens', 0, 0,
    FALSE, 'https://console.groq.com/docs/rate-limits', NOW(),
    'Optional free-tier OpenAI-compatible fallback model.', 'free_tier'
),
(
    'openai_compat_free', 'llama-3.1-8b-instant', 'text_generation', '1k_tokens', 0, 0,
    FALSE, 'https://console.groq.com/docs/rate-limits', NOW(),
    'Optional free-tier OpenAI-compatible fallback model.', 'free_tier'
)
ON CONFLICT (provider, model, operation_type) DO NOTHING;

-- 3. Atomic, idempotent cost reservations table
CREATE TABLE IF NOT EXISTS public.usage_reservations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    idempotency_key TEXT NOT NULL UNIQUE,
    owner_user_id UUID NOT NULL,
    production_id UUID REFERENCES public.productions(id) ON DELETE SET NULL,
    provider VARCHAR(64) NOT NULL,
    model VARCHAR(128) NOT NULL,
    operation_type VARCHAR(64) NOT NULL,
    credit_bucket VARCHAR(32) NOT NULL,
    expected_units NUMERIC(14,4) NOT NULL DEFAULT 0,
    unit_type VARCHAR(32) NOT NULL,
    reserved_usd NUMERIC(10,6) NOT NULL CHECK (reserved_usd >= 0),
    actual_cost_usd NUMERIC(10,6),
    status VARCHAR(24) NOT NULL DEFAULT 'held' CHECK (status IN ('held', 'settled', 'released', 'expired')),
    release_reason TEXT,
    expires_at TIMESTAMPTZ NOT NULL,
    settled_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_usage_reservations_owner_status
    ON public.usage_reservations (owner_user_id, status, expires_at);

ALTER TABLE public.usage_reservations ENABLE ROW LEVEL SECURITY;

DO $$
BEGIN
    IF to_regprocedure('auth.uid()') IS NOT NULL THEN
        DROP POLICY IF EXISTS owner_isolation_policy ON public.usage_reservations;
        CREATE POLICY owner_isolation_policy ON public.usage_reservations
            USING (owner_user_id = auth.uid())
            WITH CHECK (owner_user_id = auth.uid());
    END IF;
END $$;
