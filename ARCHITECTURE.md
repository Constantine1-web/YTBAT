# Technical Architecture

## System Overview
YouTube Automation Studio separates concerns across four layers:
1. **Frontend (`frontend/`)**: Next.js 15 + TypeScript + Tailwind CSS control centre consuming FastAPI REST endpoints via Supabase Auth Bearer JWTs.
2. **Backend API (`backend/app/api/v1/`)**: FastAPI application enforcing single-owner authentication, production state transitions, pre-flight cost checks, and server-side Stage 1 / Stage 2 publishing gates.
3. **Background Queue & Workers (`backend/app/queue/`, `backend/app/workers/`)**: PostgreSQL-backed job queue (`FOR UPDATE SKIP LOCKED`, leases, heartbeats, stale job recovery) driving bounded workers (`ContentDirectorWorker`, `ResearchWorker`, `EditorialIntelligenceWorker`, `ScriptwriterWorker`, `VisualDirectorWorker`, `VideoGenerationWorker`, `AudioWorker`, `CaptionWorker`, `EditingWorker`, `QualityAssuranceWorker`).
4. **Media & Storage Layer (`backend/app/providers/`)**: FFmpeg/FFprobe assembly, local Faster-Whisper transcription, local filesystem storage in dev, and optional Cloudflare R2 S3-compatible storage in production.

## Production Lifecycle State Machine
`IDEA_CREATED -> RESEARCHING -> EDITORIAL_EVALUATION -> SCRIPT_DEVELOPMENT -> STORYBOARD_GENERATION -> MEDIA_GENERATION -> AUDIO_PRODUCTION -> VIDEO_EDITING -> QUALITY_ASSURANCE -> AWAITING_PRODUCTION_APPROVAL -> APPROVED_FOR_UPLOAD -> UPLOADED_AS_PRIVATE -> YOUTUBE_PROCESSING -> AWAITING_PUBLICATION_APPROVAL -> PUBLICATION_APPROVED -> PUBLISHED`

Exception/control states: `PAUSED`, `BUDGET_EXCEEDED`, `AWAITING_OWNER_ACTION`, `FAILED`, `CANCELLED`.
Completed media assets are preserved across retries and unrelated worker failures.
