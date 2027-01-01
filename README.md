# YouTube Automation Studio (YTBAT)

**AI-powered autonomous YouTube video production platform** operating under an **automated production, supervised publishing** model for a single owner and a configurable YouTube channel.

## Key Capabilities
- **Configurable Channel Onboarding & Niche Blueprints**: Define channel name, niche, target audience, editorial direction, reference style (Vox, Kurzgesagt, editorial documentary, and more), voice profile, and disclosure defaults via `/onboarding` or the Discovery Q&A wizard.
- **Editorial Intelligence Engine**: Content ideation, credible source research, claim verification, originality scorecard, and spoken-word script versioning.
- **100% Original Zero-Stock Visual Pipeline**: Visual Director generates heterogeneous 9:16 storyboards (`ai_video`, `ai_image`, `animated_map`, `data_viz`, `motion_graphic`, `historical_illustration`, or optional stock archive) rendered into 3-layer animated 30 FPS `.mp4` scene clips (`gemini_vox_svg` / `procedural_vox_svg`, plus optional Cloudflare FLUX.1-schnell or Hugging Face FLUX).
- **Zero-Cost Neural Narration, Music, Captions & FFmpeg Editing**: Unlimited local **Kokoro-82M Studio Neural** voice (`kokoro_tts` / `am_michael`, with `edge_tts` fallback and optional `cloudflare_aura` / `elevenlabs_free` / opt-in paid `google_cloud_tts`), commercial-safe CC0/CC-BY royalty-free music (Openverse + Wikimedia Audio) with true sidechain ducking, local Faster-Whisper word-beat `.ass` captions, and FFmpeg assembly into **1080×1920, 30 FPS, H.264/AAC MP4** verified by FFprobe.
- **Centralised Cost Management**: Pre-flight budget checks (fail-closed on unpriced non-free models), configurable provider pricing, credit-bucket accounting, and explicit opt-in gates (`ALLOW_PAID_API_CALLS=false` by default).
- **Two-Stage Supervised Publishing**:
  1. **Stage 1 (Production Approval)**: Owner reviews the final video, cover options, QA report, citations, rights, policy/Content-ID scan, and `containsSyntheticMedia` flag before private upload.
  2. **Stage 2 (Publication Approval)**: Owner inspects the YouTube-hosted private video after processing succeeds and explicitly publishes publicly or schedules a `publishAt` drop.

## Quick Start (Docker Compose)
1. Copy `.env.example` to `.env` and fill in your Supabase, Google AI Studio, and YouTube OAuth settings.
2. Apply migrations `supabase/migrations/0001` through `0005` to Supabase PostgreSQL.
3. Start the stack:
   ```bash
   docker compose up -d --build
   ```
   Or run locally:
   - Backend: `cd backend && .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload`
   - Worker: `cd backend && .\.venv\Scripts\python.exe -m app.queue.runner`
   - Frontend: `cd frontend && npm.cmd run dev`
4. Run tests:
   ```bash
   cd backend && .\.venv\Scripts\pytest -v
   cd frontend && node --test tests/status.test.mjs && npx tsc --noEmit && npm run lint && npm run build
   ```
