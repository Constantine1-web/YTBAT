-- YouTube Automation Studio - Configurable Provider Pricing Seed
-- All figures are initial reference baselines marked with last_verified_at.
-- Owner can update pricing anytime via Settings -> Provider Pricing.

INSERT INTO provider_pricing (
    provider, model, operation_type, unit_type, unit_price_usd, free_monthly_units, is_estimated, source_url, last_verified_at, notes
) VALUES
(
    'google_gemini', 'gemini-3.5-flash', 'text_generation', '1k_tokens',
    0.00050000, 0, TRUE,
    'https://ai.google.dev/gemini-api/docs/pricing',
    '2026-12-21T00:00:00Z',
    'Blended estimate for short-form research/script tokens; update in Settings as needed.'
),
(
    'google_omni', 'gemini-omni-1.2-flash', 'video_generation', 'video_second',
    0.08500000, 0, TRUE,
    'https://ai.google.dev/gemini-api/docs/pricing',
    '2026-12-21T00:00:00Z',
    'Estimated effective per-second rate for 720p video generation via v1beta Interactions API.'
),
(
    'google_veo', 'veo-3.1-generate-001', 'video_generation', 'video_second',
    0.40000000, 0, TRUE,
    'https://docs.cloud.google.com/gemini/platform/models/veo/3-1-generate',
    '2026-12-21T00:00:00Z',
    'Vertex AI GA Veo 3.1 baseline rate estimate; varies with audio & tier.'
),
(
    'google_gemini', 'gemini-3.1-flash-lite-image', 'image_generation', 'image',
    0.03900000, 0, TRUE,
    'https://ai.google.dev/gemini-api/docs/image-generation',
    '2026-12-21T00:00:00Z',
    'Native Gemini image generation has no free tier; paid billing required.'
),
(
    'google_cloud_tts', 'en-US-Neural2-J', 'voice_narration', 'character',
    0.00001600, 1000000, FALSE,
    'https://cloud.google.com/text-to-speech/pricing',
    '2026-12-21T00:00:00Z',
    'Google Cloud TTS Neural2: 1M free chars/month, then $16 per 1M chars.'
),
(
    'google_cloud_tts', 'en-US-Standard-D', 'voice_narration', 'character',
    0.00000400, 4000000, FALSE,
    'https://cloud.google.com/text-to-speech/pricing',
    '2026-12-21T00:00:00Z',
    'Google Cloud TTS Standard: 4M free chars/month, then $4 per 1M chars.'
),
(
    'local_faster_whisper', 'base', 'transcription', 'audio_second',
    0.00000000, 0, FALSE,
    NULL,
    '2026-12-21T00:00:00Z',
    'Local Faster-Whisper execution (zero API fee).'
)
ON CONFLICT (provider, model, operation_type) DO NOTHING;
