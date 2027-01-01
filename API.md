# API Reference (`API.md`)

Generated from FastAPI OpenAPI (`67` paths). All endpoints except `/api/v1/health` require a Supabase Owner Bearer JWT (`Authorization: Bearer <token>`) matching `OWNER_USER_ID` (enforced fail-closed in production).

## Security & Validation Hardening (Epic 1)
- `POST /api/v1/assets/music-library`: Stream-capped (`35 MB`), extension/MIME allowlisted, and magic-byte verified (`MP3`/`OGG`/`WAV`/`FLAC`).
- `POST /api/v1/assets/music-library/fetch-online`: Typed `OnlineMusicFetchRequest` schema with SSRF protection (HTTPS-only, public-IP DNS check, per-hop redirect check, audio MIME verification).
- `POST /api/v1/productions/{production_id}/scenes/{scene_id}/upload`: Stream-capped (`50 MB`) with magic-byte verification (`PNG`/`JPEG`/`WebP`/`MP4`/`MOV`/`WebM`).
- `PUT /api/v1/autopilot/schedule`: Typed `AutopilotScheduleUpdate` schema (returns `422` on invalid bounds) stored in `autopilot_schedules`.
- `GET /api/v1/health`: Redacts raw database exception details publicly.
- Rate limits (sliding-window per owner): `POST /api/v1/autopilot/pitch` (`12/min`), `POST /api/v1/billing/voice-preview` (`15/min`), `POST /api/v1/channel/analyze-niche` (`15/min`), `GET /api/v1/youtube/oauth/start` (`10/min`).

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
| `POST` | `/api/v1/productions/{production_id}/cancel` | `productions` | Cancel Production |
| `GET` | `/api/v1/productions/{production_id}/captions` | `productions` | Get Captions |
| `PUT` | `/api/v1/productions/{production_id}/captions` | `productions` | Update Captions |
| `PATCH` | `/api/v1/productions/{production_id}/metadata` | `productions` | Update Production Metadata |
| `PATCH` | `/api/v1/productions/{production_id}/music` | `productions` | Select Production Music |
| `POST` | `/api/v1/productions/{production_id}/override-editorial` | `productions` | Override Editorial Hold |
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

**Total OpenAPI operations:** 74
