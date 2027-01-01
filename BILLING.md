# Billing & Cost Management (`BILLING.md`)

## Safeguards
- **Opt-In Paid Integrations (Unified DB Runtime Truth)**: `ALLOW_PAID_API_CALLS`, `VIDEO_GENERATION_ENABLED`, `IMAGE_GENERATION_ENABLED`, and `GOOGLE_CLOUD_TTS_ENABLED` all default to `false` and seed `budget_settings` in PostgreSQL. Workers evaluate `budget_settings` consistently at runtime so Settings UI toggles match actual provider execution.
- **Zero-Direct-Charge (`$0`) Free-Tier Stack**: Uses explicit `GOOGLE_BILLING_MODE` (`ai_studio_free` | `ai_studio_paid` | `vertex_paid`; never inferred from API-key prefixes like `AQ.`) plus exact `(provider, model, operation_type)` allowlists in `backend/app/cost/engine.py`:
  - **LLMs**: Explicit Google AI Studio free-tier Gemini/Gemma text model tuples **only when `GOOGLE_BILLING_MODE=ai_studio_free`** and `GOOGLE_GENAI_USE_VERTEXAI != true`; explicit `openai_compat_free` tuples (`openai/gpt-oss-120b`, `llama-3.3-70b-versatile`, `llama-3.1-8b-instant`).
  - **Voice**: Local unlimited **Kokoro-82M Studio Neural** (`kokoro_tts`), `edge_tts` fallback, optional free-tier `cloudflare_aura`, and optional free-tier `elevenlabs_free` (non-commercial plan notice). Canonical base model IDs are preflighted before synthesis; voice IDs are logged in metadata.
  - **Visuals**: 3-layer original SVG→MP4 (`gemini_vox_svg`, `procedural_vox_svg`), optional free-tier `cloudflare_flux` / `huggingface_flux`, and optional stock archive (`openverse`, `wikimedia_commons`, `nasa_library`, `internet_archive`, `pexels`, `pixabay`, `ffmpeg_editorial`).
  - **Captions**: Local Faster-Whisper (`local_faster_whisper`).
- **Unconditional Unpriced-Model Block (Decision A — `CostEngine v2`)**:
  - Classifies every operation explicitly as `zero_cost_explicit`, `paid_priced_verified`, `paid_priced_estimated`, or `unpriced_unknown` (never defaults unknown models to `$0`).
  - **`unpriced_unknown` (missing or expired `effective_until` pricing record) is blocked unconditionally in production, even when `allow_paid_api_calls=true`.** There is no `allow_unpriced_models` bypass flag.
  - Mock providers (`is_mock=True`) are rejected when `APP_ENV=production`.
  - Free-tier `google_gemini` `text_generation` rows cannot run as `$0` when `GOOGLE_BILLING_MODE` is `ai_studio_paid` or `vertex_paid`.
- **Atomic Idempotent Reservations & Per-Attempt Failover Preflight (`backend/app/cost/hooks.py`)**:
  - `CostEngine.acquire_reservation()` takes a `SELECT ... FOR UPDATE` row lock on `budget_settings`, checks `usage_ledger` spend **plus active non-expired `held` `usage_reservations`**, and persists an idempotent hold before calling any external provider across all 15 LLM/voice/vision/visual call sites (including `original_visuals.py`, `niche_blueprint.py`, `visual_matcher.py`, and `/billing/voice-preview`).
  - Every failover candidate acquires its own reservation; failed candidates call `release_reservation()` before cascading, and the winning candidate calls `settle_reservation()` idempotently.
  - `recover_abandoned_reservations()` expires stale holds on the maintenance tick and records `AuditLog` entries.
- **Pre-Flight Budget Guard**: Every billable call checks:
  1. Valid effective pricing classification (`!= unpriced_unknown`).
  2. Integration enabled & `allow_paid_api_calls=true`.
  3. Monthly budget cap (`monthly_budget_usd`), including active holds.
  4. Per-video budget cap (`max_cost_per_video_usd`), including active holds.
  5. Max generated video seconds (`max_generated_video_seconds`), image attempts (`max_image_attempts_per_production`), and narration cost (`max_narration_cost_usd`).
- **Credit Bucket Separation (`usage_ledger.credit_bucket`)**: `flow_consumer_credits`, `gemini_developer_credits`, `paid_api`, `free_tier`, `cloud_infra`.
- **Configurable Pricing (`provider_pricing`)**: Every rate stores `billing_tier` (`free_tier` | `local_free` | `paid_api` | `developer_credits`), `effective_from`, `effective_until`, `is_estimated`, `source_url`, and `last_verified_at` (flagged if older than 30 days). `ensure_default_pricing_seeded()` inserts missing tuples individually without overwriting custom rows.
