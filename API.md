# API Reference (`API.md`)

Generated from live FastAPI OpenAPI (`71` paths). All endpoints except `/api/v1/health` require a Supabase Owner Bearer JWT (`Authorization: Bearer <token>`) matching `OWNER_USER_ID` (enforced fail-closed in production).

## Key Upgrades (Epics 1–3)
- **Epic 1 Hardening:** Stream-capped & magic-byte-verified uploads (`35 MB` music / `50 MB` scene), typed `OnlineMusicFetchRequest` with SSRF protection, typed `AutopilotScheduleUpdate` (`422`), redacted `/api/v1/health`, and sliding-window rate limits on `/autopilot/pitch`, `/billing/voice-preview`, `/channel/analyze-niche`, and `/youtube/oauth/start`.
- **EPIC 3 Render Reliability & Retention (Migration `0013`):**
  - `PATCH /api/v1/assets/{asset_id}/pin` — Pin/unpin a media asset (`pinned` `clean_master` artifacts are exempt from retention sweeps).
  - `POST /api/v1/assets/clean-masters/retention-sweep` — Dry-run (default `dry_run=true`) or execute Decision B retention sweep (30d post-publish / 7d superseded grace, protecting pinned & active-job assets).
- **Epic 2 Multi-Format:** `output_format` (`shorts_9x16` | `longform_16x9`) supported on `/api/v1/autopilot/pitch`, `/api/v1/channel`, and `/api/v1/productions/{production_id}`. Migration `0012` adds immutable `format_profile_version` + `format_config_snapshot` and separate per-render `renderer_metadata` to `ProductionOut`; `/api/v1/autopilot/pitch` enforces exact format ranges (`422` outside `15–180s` Shorts / `180–1800s` Long-Form v1).
- **Epic 3 Speed & Reliability:** `POST /api/v1/productions/{production_id}/rebuild-captions` enqueues a `fast`-lane job to re-burn updated `.ass` captions onto cached pre-caption `clean_master` (`<20s` audio-copy).
- **EPIC 1 Corrective Hardening (Migrations `0008`–`0011`):**
  - `POST /api/v1/productions/{production_id}/assets/{role}/unlink` — Audited pointer unlink (body `{reason}`) allowed strictly for unshared assets in `IDEA_CREATED`, `CANCELLED`, or `FAILED` states (backs `ON DELETE RESTRICT` FKs).
  - `GET /api/v1/billing/pricing` now returns `classification`, `billing_tier`, `is_effective`, `effective_from`, and `effective_until`.
  - `GET /api/v1/billing/llm-pool` now returns `google_billing_mode`, `cooldown_sync_status` (`postgres_synced` | `degraded_local_only` | `local_only`), and `last_synced_at`.
  - `POST /api/v1/billing/llm-pool/reset-cooldowns` returns `HTTP 503` if durable PostgreSQL deletion fails.
  - Rate-limited endpoints now enforce shared atomic `api_rate_limits` buckets (`HTTP 429` + `Retry-After` + `X-RateLimit-*`, `HTTP 503` fail-closed on DB outage).
  - `pipeline_progress` now separates `CAPTIONING` and includes `eta_range` (`min_sec`, `max_sec`, `sample_count`, `basis`).

## Endpoints

| Method | Path | Tag | Summary |
|---|---|---|---|
| `GET` | `/api/v1/analytics` | `analytics` | Get Analytics Overview |
| `GET` | `/api/v1/analytics/algorithm-profile` | `analytics` | Get Channel Algorithm Profile |
| `GET` | `/api/v1/analytics/insights` | `analytics` | Get Analytics Insights |
| `POST` | `/api/v1/analytics/mine-sequels` | `analytics` | Mine Comments For Sequels |
| `GET` | `/api/v1/analytics/peak-slots` | `analytics` | Get Peak Publish Slots |
| `POST` | `/api/v1/analytics/sync` | `analytics` | Sync Youtube Analytics |
| `GET` | `/api/v1/assets/music-library` | `assets` | List Licensed Music |
| `POST` | `/api/v1/assets/music-library` | `assets` | Upload Licensed Music |
| `POST` | `/api/v1/assets/music-library/fetch-online` | `assets` | Fetch Online Royalty Free Music |
| `GET` | `/api/v1/assets/music-library/search-online` | `assets` | Search Online Royalty Free Music |
| `GET` | `/api/v1/assets/{asset_id}/download` | `assets` | Download Asset |
| `PATCH` | `/api/v1/assets/{asset_id}/pin` | `assets` | Pin Or Unpin Media Asset |
| `POST` | `/api/v1/assets/clean-masters/retention-sweep` | `assets` | Clean-Master Retention Sweep |
| `GET` | `/api/v1/autopilot/inbox` | `autopilot` | Get Autopilot Inbox |
| `POST` | `/api/v1/autopilot/pitch` | `autopilot` | Pitch Next Short |
| `GET` | `/api/v1/autopilot/schedule` | `autopilot` | Get Autopilot Schedule Settings |
| `PUT` | `/api/v1/autopilot/schedule` | `autopilot` | Update Autopilot Schedule Settings |
| `POST` | `/api/v1/autopilot/tick` | `autopilot` | Trigger Autopilot Maintenance Tick |
| `GET` | `/api/v1/billing/budget` | `billing` | Get Budget Settings |
| `PUT` | `/api/v1/billing/budget` | `billing` | Update Budget Settings |
| `POST` | `/api/v1/billing/cloudflare/configure` | `billing` | Configure Cloudflare Integration |
| `POST` | `/api/v1/billing/elevenlabs/configure` | `billing` | Configure Elevenlabs Key |
| `GET` | `/api/v1/billing/llm-pool` | `billing` | Read Llm Pool Status |
| `POST` | `/api/v1/billing/llm-pool/reset-cooldowns` | `billing` | Reset Llm Cooldowns |
| `GET` | `/api/v1/billing/pricing` | `billing` | List Provider Pricing |
| `PUT` | `/api/v1/billing/pricing` | `billing` | Upsert Provider Pricing |
| `GET` | `/api/v1/billing/usage` | `billing` | Get Usage Dashboard |
| `GET` | `/api/v1/billing/visual-engine` | `billing` | Read Visual Engine Status |
| `GET` | `/api/v1/billing/voice-engine` | `billing` | Read Voice Engine Status |
| `POST` | `/api/v1/billing/voice-preview` | `billing` | Preview Voice Sample |
| `GET` | `/api/v1/channel` | `channel` | Get Channel Profile |
| `PUT` | `/api/v1/channel` | `channel` | Upsert Channel Profile |
| `POST` | `/api/v1/channel/analyze-niche` | `channel` | Analyze Channel Niche |
| `GET` | `/api/v1/channel/niche-options` | `channel` | List Niche Options |
| `POST` | `/api/v1/channel/switch-niche` | `channel` | Switch Channel Niche |
| `GET` | `/api/v1/health` | `system` | Health Check |
| `GET` | `/api/v1/ideas` | `content-planner` | List Ideas |
| `POST` | `/api/v1/ideas` | `content-planner` | Create Idea |
| `POST` | `/api/v1/ideas/suggest` | `content-planner` | Suggest Ideas |
| `POST` | `/api/v1/ideas/{idea_id}/reject` | `content-planner` | Reject Idea |
| `POST` | `/api/v1/ideas/{idea_id}/start-production` | `content-planner` | Start Production From Idea |
| `GET` | `/api/v1/jobs` | `system` | List Jobs |
| `GET` | `/api/v1/overview` | `system` | Get Overview |
| `GET` | `/api/v1/productions` | `productions` | List Productions |
| `GET` | `/api/v1/productions/{production_id}` | `productions` | Get Production Detail |
| `POST` | `/api/v1/productions/{production_id}/ai-optimize-edit` | `productions` | Ai Optimize Production Edit |
| `POST` | `/api/v1/productions/{production_id}/approve-script` | `productions` | Approve Script And Produce |
| `POST` | `/api/v1/productions/{production_id}/approve-storyboard` | `productions` | Approve Storyboard |
| `POST` | `/api/v1/productions/{production_id}/assets/{role}/unlink` | `productions` | Unlink Production Asset (Audited) |
| `POST` | `/api/v1/productions/{production_id}/cancel` | `productions` | Cancel Production |
| `GET` | `/api/v1/productions/{production_id}/captions` | `productions` | Get Captions |
| `PUT` | `/api/v1/productions/{production_id}/captions` | `productions` | Update Captions |
| `PATCH` | `/api/v1/productions/{production_id}/metadata` | `productions` | Update Production Metadata |
| `PATCH` | `/api/v1/productions/{production_id}/music` | `productions` | Select Production Music |
| `POST` | `/api/v1/productions/{production_id}/override-editorial` | `productions` | Override Editorial Hold |
| `POST` | `/api/v1/productions/{production_id}/rebuild-captions` | `productions` | Rebuild Production Captions Only |
| `POST` | `/api/v1/productions/{production_id}/rebuild-edit` | `productions` | Rebuild Production Edit |
| `POST` | `/api/v1/productions/{production_id}/retry` | `productions` | Retry Production |
| `POST` | `/api/v1/productions/{production_id}/revise-editorial` | `productions` | Revise Editorial Hold |
| `PATCH` | `/api/v1/productions/{production_id}/scenes/{scene_id}` | `productions` | Update Scene Spec |
| `GET` | `/api/v1/productions/{production_id}/scenes/{scene_id}/candidates` | `productions` | List Scene Visual Candidates |
| `POST` | `/api/v1/productions/{production_id}/scenes/{scene_id}/regenerate` | `productions` | Regenerate Scene |
| `POST` | `/api/v1/productions/{production_id}/scenes/{scene_id}/select-candidate` | `productions` | Select Scene Visual Candidate |
| `POST` | `/api/v1/productions/{production_id}/scenes/{scene_id}/upload` | `productions` | Upload Custom Scene Clip |
| `PATCH` | `/api/v1/productions/{production_id}/script` | `productions` | Edit Production Script |
| `PATCH` | `/api/v1/productions/{production_id}/thumbnail` | `productions` | Select Production Thumbnail |
| `GET` | `/api/v1/reviews/queue` | `reviews` | Get Review Queue |
| `POST` | `/api/v1/reviews/{production_id}/stage-one` | `reviews` | Submit Stage One Review |
| `POST` | `/api/v1/reviews/{production_id}/stage-two` | `reviews` | Submit Stage Two Publication Approval |
| `POST` | `/api/v1/youtube/analyze-channel` | `youtube` | Analyze Connected Youtube Channel |
| `GET` | `/api/v1/youtube/calendar` | `youtube` | Get Publishing Calendar |
| `GET` | `/api/v1/youtube/connection` | `youtube` | Get Youtube Connection |
| `POST` | `/api/v1/youtube/oauth/callback` | `youtube` | Complete Youtube Oauth |
| `GET` | `/api/v1/youtube/oauth/start` | `youtube` | Start Youtube Oauth |
| `POST` | `/api/v1/youtube/productions/{production_id}/poll-processing` | `youtube` | Poll Youtube Processing |
| `POST` | `/api/v1/youtube/productions/{production_id}/publish` | `youtube` | Publish Production Publicly |
| `POST` | `/api/v1/youtube/productions/{production_id}/upload-private` | `youtube` | Upload Production Privately |
| `GET` | `/api/v1/youtube/uploads` | `youtube` | List Youtube Uploads |

**Total OpenAPI operations:** 78
