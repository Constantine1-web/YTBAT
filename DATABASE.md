# Database Schema (`supabase/migrations/`)

All migrations reside in `supabase/migrations/`:
- `0001_initial_schema.sql`: Core tables, foreign keys, `CHECK` constraints, unique idempotency keys, and `updated_at` triggers.
- `0002_rls_and_indexes.sql`: Composite indexes for queue claiming/cost queries and Row Level Security (`owner_user_id = auth.uid()`).
- `0003_provider_pricing_seed.sql`: Configurable baseline pricing rows with `last_verified_at`.

## Tables
1. `channel_profiles` — Single-owner channel identity, voice profile, brand palette, and Shorts defaults.
2. `content_ideas` — Manual and AI-suggested candidate topics.
3. `research_sources` — Source URLs, publishers, tiers, credibility scores, and access timestamps.
4. `factual_claims` — Extracted claims linked to supporting sources and verification status.
5. `productions` — Central production state-machine records, metadata, costs, and final asset references.
6. `script_versions` — Versioned narration scripts and scene allocations.
7. `storyboards` — Versioned scene plans and owner pre-generation approvals.
8. `production_scenes` — Scene prompts, visual types, narration segments, and selected assets.
9. `asset_rights` — Mandatory commercial-use provenance/licensing records.
10. `media_assets` — Object storage URIs, FFprobe metadata, and intermediate expiration timestamps.
11. `generation_jobs` — External provider async operation tracking.
12. `production_jobs` — PostgreSQL job queue (`pending`, `active`, `completed`, `failed`, leases, heartbeats).
13. `agent_runs` — Bounded worker telemetry and logs.
14. `quality_reports` — Technical, editorial, originality, and compliance QA reports.
15. `approval_events` — Server-enforced owner decisions for storyboard, production, and publication stages.
16. `youtube_uploads` — Idempotent private upload, processing status, and public transition records.
17. `usage_ledger` — Granular cost and credit-bucket usage ledger.
18. `audit_logs` — Security and lifecycle audit trail.
Plus supporting tables: `provider_pricing`, `budget_settings`, `oauth_credentials`, `video_analytics_snapshots`.
