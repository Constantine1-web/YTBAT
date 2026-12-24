# Billing & Cost Management (`BILLING.md`)

## Safeguards
- **Opt-In Paid Integrations (Unified DB Runtime Truth)**: `ALLOW_PAID_API_CALLS`, `VIDEO_GENERATION_ENABLED`, `IMAGE_GENERATION_ENABLED`, and `GOOGLE_CLOUD_TTS_ENABLED` all default to `false` and seed `budget_settings` in PostgreSQL. Workers evaluate `budget_settings` consistently at runtime so Settings UI toggles match actual provider execution.
- **Zero-Direct-Charge (`$0`) Free-Tier Stack**: When `GOOGLE_GENAI_USE_VERTEXAI=false`, Google AI Studio Free Tier Gemini text calls (`google_gemini / text_generation`), Edge TTS (`edge_tts`), Openverse/Pexels/Pixabay/editorial visuals (`free_media`), and local Faster-Whisper (`local_faster_whisper`) are routed into the `free_tier` bucket at `$0.00` even while `allow_paid_api_calls=false`. Paid Vertex AI (`GOOGLE_GENAI_USE_VERTEXAI=true`), Veo video generation, Imagen image generation, and Google Cloud TTS remain strictly gated behind explicit opt-in flags and budget caps.
- **Pre-Flight Budget Guard (`backend/app/cost/engine.py`)**: Every billable call checks:
  1. Integration enabled & `allow_paid_api_calls=true`.
  2. Monthly budget cap (`monthly_budget_usd`).
  3. Per-video budget cap (`max_cost_per_video_usd`).
  4. Max generated video seconds (`max_generated_video_seconds`).
  5. Max scene regenerations (`max_regens_per_scene`), image attempts (`max_image_attempts_per_production`), and narration cost (`max_narration_cost_usd`).
- **Credit Bucket Separation (`usage_ledger.credit_bucket`)**:
  - `flow_consumer_credits` (manual external balance only)
  - `gemini_developer_credits` (e.g., $10/month Google AI Pro Developer Program credits redeemed in Google AI Studio)
  - `paid_api`
  - `free_tier` (e.g., Google Cloud TTS within monthly allowance, local Faster-Whisper)
  - `cloud_infra`
- **Configurable Pricing (`provider_pricing`)**: Every rate stores `is_estimated`, `source_url`, and `last_verified_at` (flagged if older than 30 days) and can be updated in Settings without code changes.
