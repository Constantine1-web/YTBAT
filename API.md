# Backend API Reference (`/api/v1`)

All endpoints except `/api/v1/health` require a valid Supabase Auth Bearer JWT (or explicit local dev bypass when `APP_ENV=development` and `DEV_AUTH_BYPASS=true`).

- **System**: `GET /api/v1/health`, `GET /api/v1/overview`, `GET /api/v1/jobs`
- **Channel**: `GET /api/v1/channel`, `PUT /api/v1/channel`
- **Content Planner**: `GET /api/v1/ideas`, `POST /api/v1/ideas`, `POST /api/v1/ideas/suggest`, `POST /api/v1/ideas/{id}/reject`, `POST /api/v1/ideas/{id}/start-production`
- **Productions**: `GET /api/v1/productions`, `GET /api/v1/productions/{id}` (includes per-scene `visual_source_tier`, `media_summary`, `render_is_stale`, `youtube_uploads`, `agent_runs`, `approvals`), `PATCH /api/v1/productions/{id}/thumbnail`, `PATCH /api/v1/productions/{id}/music`, `PATCH /api/v1/productions/{id}/metadata`, `POST /api/v1/productions/{id}/approve-storyboard`, `POST /api/v1/productions/{id}/revise-editorial`, `POST /api/v1/productions/{id}/override-editorial`, `POST /api/v1/productions/{id}/cancel`, `PATCH /api/v1/productions/{id}/scenes/{scene_id}`, `POST /api/v1/productions/{id}/scenes/{scene_id}/regenerate`, `GET /api/v1/productions/{id}/captions`, `PUT /api/v1/productions/{id}/captions`, `POST /api/v1/productions/{id}/rebuild-edit`, `POST /api/v1/productions/{id}/retry`
- **Supervised Reviews**: `GET /api/v1/reviews/queue`, `POST /api/v1/reviews/{id}/stage-one` (auto-enqueues `run_pipeline` or `rebuild_edit` on `revision_requested` with `revision_notes`), `POST /api/v1/reviews/{id}/stage-two`
- **YouTube Publishing**: `GET /api/v1/youtube/connection`, `GET /api/v1/youtube/oauth/start` (issues HMAC-signed single-use CSRF `state`), `POST /api/v1/youtube/oauth/callback` (requires `{code, state}`; validates HMAC signature, owner binding, expiry, and replay protection), `GET /api/v1/youtube/uploads`, `POST /api/v1/youtube/productions/{id}/upload-private`, `POST /api/v1/youtube/productions/{id}/poll-processing`, `POST /api/v1/youtube/productions/{id}/publish` (supports immediate public or future UTC `publish_at`)
- **Billing & Pricing**: `GET /api/v1/billing/budget`, `PUT /api/v1/billing/budget`, `GET /api/v1/billing/pricing`, `PUT /api/v1/billing/pricing`, `GET /api/v1/billing/usage`
- **Assets & Music**: `GET /api/v1/assets/music-library`, `POST /api/v1/assets/music-library`, `GET /api/v1/assets/music-library/search-online`, `POST /api/v1/assets/music-library/fetch-online`, `GET /api/v1/assets/{id}/download`
- **Analytics**: `GET /api/v1/analytics`, `POST /api/v1/analytics/sync`
