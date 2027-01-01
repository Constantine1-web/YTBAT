# Database Schema (`supabase/migrations/`)

All sequential, backward-compatible SQL migrations reside in `supabase/migrations/`:
- `0001_initial_schema.sql`: Core tables, foreign keys, `CHECK` constraints, unique idempotency keys, and `updated_at` triggers.
- `0002_rls_and_indexes.sql`: Composite indexes for queue claiming/cost queries and Row Level Security (`owner_user_id = auth.uid()`).
- `0003_provider_pricing_seed.sql`: Configurable baseline pricing rows with `last_verified_at`.
- `0004_production_upgrades.sql`: Adds `productions.music_asset_id`, `youtube_uploads.scheduled_publish_at`, and the `SCHEDULED` production lifecycle state.
- `0005_hardening_and_shared_state.sql`: Enables RLS on `provider_pricing` (matching live Supabase), adds `ON DELETE SET NULL` FKs on `productions` asset pointers, aligns `channel_profiles.default_voice_profile` default to `kokoro_tts` / `am_michael`, and creates `llm_model_cooldowns` (cross-process cooldown sync) and `autopilot_schedules` (dedicated owner-scoped scheduler config).
- `0006_multi_format_profiles.sql`: Adds `output_format` (`shorts_9x16` | `longform_16x9`) to `productions` and `default_output_format` to `channel_profiles`, and relaxes `chk_target_duration_range` to `15..1200` (format-checked in `app/core/formats.py`).
- `0007_queue_lanes.sql`: Adds `production_jobs.lane` (`fast` | `render`) with composite index `idx_production_jobs_lane_claim` so interactive jobs (caption re-burns, scene regens, YouTube polling, analytics sync) jump ahead of long renders.
- `0008_runtime_constraint_hotfix.sql`: Allows `clean_master` in `media_assets_asset_type_check` and aligns `channel_profiles_default_duration_target_sec_check` to `15..1800` (Decision D v1 ceiling; `scene_normalized_clip` remains deferred to EPIC 3).
- `0009_cost_reservations_and_pricing.sql`: Adds `provider_pricing.{effective_from, effective_until, billing_tier}`, sets `local_faster_whisper` to `'local_free'`, seeds 30 explicit zero-cost/free-tier tuples (`ON CONFLICT DO NOTHING`, preserving all 7 original rows), and creates `usage_reservations` (`idempotency_key` UQ, `status IN ('held','settled','released','expired')`, `reserved_usd >= 0`, RLS owner-isolated).
- `0010_api_rate_limits.sql`: Creates `api_rate_limits` (`bucket_key`, `window_start`, `hit_count >= 1`, `expires_at`, RLS enabled, backend-only) for shared multi-process/multi-container rate limiting without Redis.
- `0011_asset_fk_deletion_semantics.sql`: **Replaces** `ON DELETE` actions (NOT purely additive) on `fk_productions_final_video_asset`, `fk_productions_thumbnail_asset`, and `productions_music_asset_id_fkey` from `SET NULL` → `RESTRICT` via `NOT VALID` + `VALIDATE CONSTRAINT` swap. Keeps `captions_asset_id` as `SET NULL` (regenerable) and `fk_scene_selected_asset` as `SET NULL` (mirrored in ORM). Draft/cancelled/failed productions must use the audited unlink endpoint (`POST /api/v1/productions/{id}/assets/{role}/unlink`) before removing unshared referenced assets.
- `0012_immutable_format_snapshots.sql`: Adds `productions.{format_profile_version, format_config_snapshot, renderer_metadata}`, backfills all 20 existing rows with canonical `1.0.0` snapshots, and **replaces** `chk_target_duration_range` (`15..1200` → `15..7200` headroom envelope; Decision D: app validates `15..180` Shorts and `180..1800` Long-Form v1). Adds non-empty version & JSON-object CHECK guards.
- `0013_render_checkpoints_and_leases.sql`: **Replaces** `media_assets_asset_type_check` (NOT purely additive) to add `scene_normalized_clip`; adds `media_assets.{pinned, superseded_at}`; creates `render_slot_leases` (host-level concurrency with monotonic `fencing_token`, RLS backend-only) and `render_checkpoints` (DAG cache keyed by `(production_id, stage, input_hash)`, RLS owner-isolated).

## Security & RLS Reality (Pre-SaaS Gate)
- All `28` public tables have PostgreSQL Row Level Security enabled (`rowsecurity=true`), with `owner_isolation_policy` on owner-scoped tables and deny-all JWT access on backend-only tables (`provider_pricing`, `llm_model_cooldowns`, `api_rate_limits`, `render_slot_leases`).
- **IMPORTANT:** The current single-owner studio connects via the Supabase `postgres` role (`rolbypassrls=true`). Therefore, RLS protects **PostgREST / JWT** clients today, **NOT** direct SQLAlchemy backend/worker queries. Direct API access is currently enforced strictly by application-layer `owner_user_id` filtering + fail-closed `OWNER_USER_ID` auth.
- **Pre-SaaS Gate (Decision C):** Before external multi-tenant SaaS launch, migrate backend/worker connections to a dedicated least-privilege application role with `NOBYPASSRLS`, transaction-scoped tenant context, and cross-tenant DB rejection tests.

## Tables (28 total)
1. `channel_profiles` — Single-owner channel identity, niche blueprint, voice profile, and format defaults.
2. `content_ideas` — Manual and AI-suggested candidate topics.
3. `research_sources` — Source URLs, publishers, tiers, credibility scores, and access timestamps.
4. `factual_claims` — Extracted claims linked to supporting sources and verification status.
5. `productions` — Central production state-machine records, metadata, costs, immutable `format_profile_version`/`format_config_snapshot`, separate per-render `renderer_metadata`, and FK-linked asset pointers (`final_video_asset_id`, `thumbnail_asset_id`, `captions_asset_id`, `music_asset_id`).
6. `script_versions` — Versioned narration scripts and scene allocations.
7. `storyboards` — Versioned scene plans and owner pre-generation approvals.
8. `production_scenes` — Scene prompts, visual types, narration segments, and selected assets.
9. `asset_rights` — Mandatory commercial-use provenance/licensing records.
10. `media_assets` — Object storage keys, FFprobe metadata, and intermediate expiration timestamps.
11. `generation_jobs` — External/internal provider generation tracking.
12. `production_jobs` — PostgreSQL job queue (`pending`, `active`, `completed`, `failed`, leases, heartbeats).
13. `agent_runs` — Bounded worker telemetry and logs.
14. `quality_reports` — Technical, editorial, originality, and compliance QA reports.
15. `approval_events` — Server-enforced owner decisions for storyboard, production, and publication stages.
16. `youtube_uploads` — Idempotent private upload, processing status, `scheduled_publish_at`, and public transition records.
17. `usage_ledger` — Granular cost and credit-bucket usage ledger.
18. `audit_logs` — Security and lifecycle audit trail.
19. `provider_pricing` — Configurable provider pricing seed & verification dates (RLS enabled, backend-only writes).
20. `budget_settings` — Runtime owner spending caps and paid opt-in feature toggles.
21. `oauth_credentials` — Fernet-encrypted OAuth and optional Cloudflare/ElevenLabs credentials.
22. `video_analytics_snapshots` — Synced YouTube performance snapshots.
23. `llm_model_cooldowns` — Shared cross-process LLM model quota cooldown state (RLS enabled, backend/worker only).
24. `autopilot_schedules` — Dedicated owner-scoped hands-free buffer and maintenance schedule config (RLS owner-isolated).
25. `usage_reservations` — Atomic, idempotent pre-flight cost holds (`held` | `settled` | `released` | `expired`) with lease recovery (RLS owner-isolated).
26. `api_rate_limits` — Shared PostgreSQL fixed-window rate-limit counters (RLS enabled, backend-only).
27. `render_slot_leases` — Durable host-level render concurrency leases (`MAX_RENDER_CONCURRENCY=1` default) with monotonic `fencing_token` (RLS enabled, backend-only).
28. `render_checkpoints` — Incremental DAG render cache (`scene_norm`, `clean_master`, `final_video`) keyed by `(production_id, stage, input_hash)` (RLS owner-isolated).
