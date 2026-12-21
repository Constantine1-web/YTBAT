# YouTube Automation Studio

**AI-powered autonomous YouTube Shorts production platform** operating under an **automated production, supervised publishing** model for a single owner and a single configurable YouTube channel.

## Key Capabilities
- **Configurable Channel Onboarding**: Define channel name, niche, target audience, editorial direction, voice profile, and disclosure defaults via the UI (`/onboarding`).
- **Editorial Intelligence Engine**: Content ideation, credible source research, claim verification, a mandatory 100-point internal originality scorecard (80/100 threshold), and spoken-word script versioning.
- **Storyboard & Modular Media Generation**: Visual Director generating heterogeneous 9:16 storyboards (`ai_video`, `ai_image`, `animated_map`, `data_viz`, `motion_graphic`, `licensed_stock`, `historical_illustration`) with pre-generation owner inspection.
- **Automated Audio, Captions & FFmpeg Editing**: Google Cloud TTS narration with monthly free-tier tracking, rights-checked music mixing/ducking, local Faster-Whisper captions, and FFmpeg assembly into **1080×1920, 30 FPS, H.264/AAC MP4** verified by FFprobe.
- **Centralised Cost Management**: Pre-flight budget checks, configurable provider pricing, credit-bucket accounting (Flow consumer credits, Gemini developer credits, paid API, free tier), and explicit opt-in gates for paid calls.
- **Two-Stage Supervised Publishing**:
  1. **Stage 1 (Production Approval)**: Owner reviews the final Short, QA report, citations, rights, and `containsSyntheticMedia` flag before private upload.
  2. **Stage 2 (Publication Approval)**: Owner inspects the YouTube-hosted private video after processing succeeds and explicitly triggers public publication.

## Quick Start (Local Development)
1. Copy `.env.example` to `.env` and fill in your local/Supabase configuration.
2. Start with Docker Compose:
   ```bash
   docker compose up --build
   ```
   Or run locally:
   - Backend: `cd backend && .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload`
   - Worker: `cd backend && .\.venv\Scripts\python.exe -m app.queue.runner`
   - Frontend: `cd frontend && npm.cmd run dev`
3. Run automated test suite (uses zero-cost deterministic mocks):
   ```bash
   cd backend && .\.venv\Scripts\pytest -v
   ```
