# Billing & Cost Management (`BILLING.md`)

## Safeguards
- **Opt-In Paid Integrations (Unified DB Runtime Truth)**: `ALLOW_PAID_API_CALLS`, `VIDEO_GENERATION_ENABLED`, `IMAGE_GENERATION_ENABLED`, and `GOOGLE_CLOUD_TTS_ENABLED` all default to `false` and seed `budget_settings` in PostgreSQL. Workers evaluate `budget_settings` consistently at runtime so Settings UI toggles match actual provider execution.
- **Zero-Direct-Charge (`$0`) Free-Tier Stack**: When `GOOGLE_GENAI_USE_VERTEXAI=false`, the following are routed into the `free_tier` bucket at `$0.00` even while `allow_paid_api_calls=false`:
  - **LLMs**: Google AI Studio free-tier Gemini/Gemma text calls (`google_gemini / text_generation`), optional `openai_compat_free` (Groq/OpenRouter/Ollama).
  - **Voice**: Local unlimited **Kokoro-82M Studio Neural** (`kokoro_tts`), `edge_tts` fallback, optional free-tier `cloudflare_aura`, and optional free-tier `elevenlabs_free` (non-commercial plan notice).
  - **Visuals**: 3-layer original SVG→MP4 (`gemini_vox_svg`, `procedural_vox_svg`), optional free-tier `cloudflare_flux` / `huggingface_flux`, and optional stock archive (`openverse`, `wikimedia_commons`, `nasa_library`, `internet_archive`, `pexels`, `pixabay`, `ffmpeg_editorial`).
  - **Captions**: Local Faster-Whisper (`local_faster_whisper`).
- **Fail-Closed on Unpriced Non-Free Models (`backend/app/cost/engine.py`)**: Any provider/model absent from `provider_pricing` and not in `ZERO_BILLING_PROVIDERS` or AI Studio free-tier text calls is blocked with `PaidIntegrationDisabledError` unless `allow_paid_api_calls=true`.
- **Pre-Flight Budget Guard**: Every billable call checks:
  1. Integration enabled & `allow_paid_api_calls=true`.
  2. Monthly budget cap (`monthly_budget_usd`).
  3. Per-video budget cap (`max_cost_per_video_usd`).
  4. Max generated video seconds (`max_generated_video_seconds`).
  5. Max scene regenerations (`max_regens_per_scene`), image attempts (`max_image_attempts_per_production`), and narration cost (`max_narration_cost_usd`).
- **Credit Bucket Separation (`usage_ledger.credit_bucket`)**: `flow_consumer_credits`, `gemini_developer_credits`, `paid_api`, `free_tier`, `cloud_infra`.
- **Configurable Pricing (`provider_pricing`)**: Every rate stores `is_estimated`, `source_url`, and `last_verified_at` (flagged if older than 30 days) and can be updated in Settings without code changes.
