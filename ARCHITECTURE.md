# Technical Architecture

## System Overview
YouTube Automation Studio (YTBAT) separates concerns across four layers:
1. **Frontend (`frontend/`)**: Next.js 15 + TypeScript + Tailwind CSS control centre (`next/font/google` `Inter` & `JetBrains Mono`) consuming FastAPI REST endpoints via Supabase Auth Bearer JWTs.
2. **Backend API (`backend/app/api/v1/`)**: FastAPI application enforcing strict single-owner authentication (`HS256`/`RS256`/`ES256` allowlists, TTL-cached JWKS, fail-closed `OWNER_USER_ID` in production), sliding-window rate limiting on expensive endpoints, SSRF-guarded remote audio fetching, magic-byte-checked streamed uploads, production state transitions, pre-flight cost checks, and server-side Stage 1 / Stage 2 publishing gates.
3. **Multi-Format Output Profiles (`backend/app/core/formats.py`)**: Shared `FormatProfile` registry (`shorts_9x16` `1080×1920`, `15–180s` and `longform_16x9` `1920×1080`, `180–900s`) threaded through scripting, storyboarding, 3-layer SVG→MP4 rendering, captions, FFmpeg editing, QA, and the Studio preview monitor without duplicating workers.
4. **Background Queue & Workers (`backend/app/queue/`, `backend/app/workers/`)**: Two-lane PostgreSQL job queue (`fast` vs `render`, `FOR UPDATE SKIP LOCKED`, leases, heartbeats, stale job recovery, `--lane` worker mode) driving bounded workers (`ContentDirectorWorker`, `NicheBlueprintAnalyzer`, `ResearchWorker`, `EditorialIntelligenceWorker`, `ScriptwriterWorker`, `VisualDirectorWorker`, `VideoGenerationWorker`, `AudioWorker`, `CaptionWorker`, `EditingWorker`, `QualityAssuranceWorker`, `AutopilotSchedulerWorker`). Cross-process LLM quota cooldowns synchronize via `llm_model_cooldowns`. Optional `$0` HTTPS webhook alerts notify on render-ready, terminal failure, and YouTube OAuth expiry.
5. **Media & Storage Layer (`backend/app/providers/`)**: FFmpeg/FFprobe assembly with cached pre-caption `clean_master` (`<20s` caption-only re-burns via `POST /productions/{id}/rebuild-captions`), local Kokoro-82M neural TTS + Edge TTS fallback, script-guided Faster-Whisper word-beat `.ass` alignment (`initial_prompt` + token snap-back), 3-layer SVG→MP4 original motion graphics, local filesystem storage in dev, and optional Cloudflare R2 S3-compatible storage in production.

## Production Lifecycle State Machine
`IDEA_CREATED -> RESEARCHING -> EDITORIAL_EVALUATION -> SCRIPT_DEVELOPMENT -> STORYBOARD_GENERATION -> MEDIA_GENERATION -> AUDIO_PRODUCTION -> VIDEO_EDITING -> QUALITY_ASSURANCE -> AWAITING_PRODUCTION_APPROVAL -> APPROVED_FOR_UPLOAD -> UPLOADED_AS_PRIVATE -> YOUTUBE_PROCESSING -> AWAITING_PUBLICATION_APPROVAL -> PUBLICATION_APPROVED -> (SCHEDULED ->) PUBLISHED`

Exception/control states: `PAUSED`, `BUDGET_EXCEEDED`, `AWAITING_OWNER_ACTION`, `FAILED`, `CANCELLED`.
Completed media assets are preserved across retries and unrelated worker failures.
