# Database Schema (`supabase/migrations/`)

All sequential, backward-compatible SQL migrations reside in `supabase/migrations/`:
- `0001_initial_schema.sql`: Core tables, foreign keys, `CHECK` constraints, unique idempotency keys, and `updated_at` triggers.
- `0002_rls_and_indexes.sql`: Composite indexes for queue claiming/cost queries and Row Level Security (`owner_user_id = auth.uid()`).
- `0003_provider_pricing_seed.sql`: Configurable baseline pricing rows with `last_verified_at`.
- `0004_production_upgrades.sql`: Adds `productions.music_asset_id`, `youtube_uploads.scheduled_publish_at`, and the `SCHEDULED` production lifecycle state.
- `0005_hardening_and_shared_state.sql`: Enables RLS on `provider_pricing` (matching live Supabase), adds `ON DELETE SET NULL` FKs on `productions` asset pointers, aligns `channel_profiles.default_voice_profile` default to `kokoro_tts` / `am_michael`, and creates `llm_model_cooldowns` (cross-process cooldown sync) and `autopilot_schedules` (dedicated owner-scoped scheduler config).
- `0006_multi_format_profiles.sql`: Adds `output_format` (`shorts_9x16` | `longform_16x9`) to `productions` and `default_output_format` to `channel_profiles`, and relaxes `chk_target_duration_range` to `15..1200` (format-checked in `app/core/formats.py`).
- `0007_queue_lanes.sql`: Adds `production_jobs.lane` (`fast` | `render`) with composite index `idx_production_jobs_lane_claim` so interactive jobs (caption re-burns, scene regens, YouTube polling, analytics sync) jump ahead of long renders.

## Tables (24 total)
1. `channel_profiles` — Single-owner channel identity, niche blueprint, voice profile, and format defaults.
2. `content_ideas` — Manual and AI-suggested candidate topics.
3. `research_sources` — Source URLs, publishers, tiers, credibility scores, and access timestamps.
4. `factual_claims` — Extracted claims linked to supporting sources and verification status.
5. `productions` — Central production state-machine records, metadata, costs, and FK-linked asset pointers (`final_video_asset_id`, `thumbnail_asset_id`, `captions_asset_id`, `music_asset_id`).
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
