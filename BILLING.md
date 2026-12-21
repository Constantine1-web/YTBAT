# Billing & Cost Management (`BILLING.md`)

## Safeguards
- **Opt-In Paid Integrations**: `ALLOW_PAID_API_CALLS`, `VIDEO_GENERATION_ENABLED`, `IMAGE_GENERATION_ENABLED`, and `GOOGLE_CLOUD_TTS_ENABLED` all default to `false`.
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
