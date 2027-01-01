> [!NOTE]
> **Historical Snapshot (d3dadb7):** This audit reflects an earlier commit and is superseded by later upgrades (including Epic 1 hardening). Run GET /openapi.json and review ARCHITECTURE.md, DATABASE.md, and BILLING.md for current live state.

# Prioritised Remediation Plan (`PRIORITISED_REMEDIATION_PLAN.md`)

**Audit Date:** 2026-12-24  
**Codebase Baseline:** Commit `d3dadb7`  
**Core Rule:** Preserve all working infrastructure (PostgreSQL `FOR UPDATE SKIP LOCKED` job queue, deterministic state machine, existing 4 SQL migrations, YouTube OAuth encryption, CostEngine architecture, provider abstractions, and FFmpeg pipeline). **Zero Redis/Celery. Zero unapproved paid services.**

---

## 1. Strategic Separation: Problem One vs Problem Two

| Problem Type | Definition | Root Causes Found in This Audit | Remedy Class |
|---|---|---|---|
| **Problem One: Technically Incomplete / Broken** | Features fail deterministically in live execution, strand productions in dead-end states, corrupt recovery state, or have backend APIs completely disconnected from the UI. | (1) `CostEngine` blocks `$0` AI Studio Free Tier when `allow_paid_api_calls=False`; (2) `ScriptOutput` `gt=0.5` crashes 100% of live Gemini calls; (3) `faster-whisper` + PyAV `metadata_errors` crashes 100% of live Docker runs; (4) `orchestrator.py` pre-execution transitions + `FAILED` auto-retry fallthrough corrupt `previous_state`; (5) `reviews.py` revisions enqueue no job; (6) Editorial hold `<80` has zero UI actions; (7) `.env` vs DB `budget_settings` split brain; (8) OAuth CSRF `state` dropped; (9) `PATCH /scenes/{id}` and `PUT /billing/pricing` unlinked in UI. | **P0 & P1 Engineering Fixes + Real Non-Mocked Integration Tests** (Phases 1–2) |
| **Problem Two: Functionally Complete, Creatively & Experientially Underdeveloped** | Endpoints return 200 and FFmpeg outputs a valid 1080×1920 MP4, yet the studio feels like disconnected admin forms and finished Shorts lack visual/editorial polish & transparency. | (1) Production Studio cannot preview scenes, edit prompts, play narration/music, or show a multi-track timeline; (2) `FreeMediaProvider` without Pexels/Pixabay keys falls back heavily to static dark cards or generic Openverse photos without telling the owner; (3) `EditingWorker` drops `scene.on_screen_text` and collides `bold_cover_variant` text with burned captions; (4) `AudioWorker` reuses the first music track forever and sends `mixed_audio` (with music!) to Faster-Whisper; (5) 8 fragmented sidebar pages instead of 4 unified workspaces; (6) Wikipedia-only research with no primary archive enrichment. | **P2 & P3 Studio Experience & Creative Craft Upgrades** (Phases 3–5) |

---

## 2. Priority Classification (P0 → P3)

### P0 — Critical Blockers (Fix Immediately — Phase 1)
1. **P0-1: Fix `ScriptOutput` Schema Incompatibility with `google-genai` (`backend/app/schemas/llm_outputs.py`)**
   - Change `SceneAllocationItem.est_sec: float = Field(gt=0.5, le=45.0)` → `Field(ge=0.5, le=45.0)` so `google.genai._transformers.t_schema` never raises `ValidationError (exclusiveMinimum extra_forbidden)`.
   - Add a mandatory CI unit test validating **every** Pydantic schema in `llm_outputs.py` through `google.genai._transformers.t_schema`.
2. **P0-2: Fix `Faster-Whisper` + PyAV `metadata_errors` Crash in Docker (`backend/requirements.txt` & `backend/app/workers/caption_worker.py`)**
   - Decode audio to 16kHz mono float32 PCM via FFmpeg (or pin compatible `av<14` / latest `faster-whisper`) before calling `model.transcribe(...)` so PyAV API drift can never break captioning.
   - Broaden `except ImportError:` in `CaptionWorker.generate_captions()` to log a warning and gracefully fall back to script-forced alignment (recording `engine_used` + warning in `AgentRun.output_summary`) instead of crashing the entire production.
   - Pass **clean `narration_audio`** (not `mixed_audio` with background music!) to `CaptionWorker`, while passing `mixed_audio` to `EditingWorker`.
3. **P0-3: Fix `Orchestrator` State-Transition Ordering & Auto-Retry State Corruption (`backend/app/workers/orchestrator.py`, `backend/app/queue/runner.py`, `backend/app/workers/research_worker.py`)**
   - Refactor `_run_to_storyboard_or_final()` so every stage checks its active state, runs its worker, and transitions *after* success (matching `_run_media_to_qa()`), preventing failed stages from being skipped on retry.
   - Ensure `runner.py` / `orchestrator.execute_job()` does NOT corrupt `production.previous_state` during automatic retry attempts: only mark `production.state = FAILED` when the job exhausts `max_attempts` (or cleanly restore `previous_state` when retrying a `FAILED` production instead of falling through to `_run_media_to_qa()`).
   - Add transient HTTP `503` / `429` exponential-backoff retries (e.g., 3 attempts with jitter) inside `GeminiLLMProvider.generate()`.
   - In `ResearchWorker.run()`, do NOT commit partial `ResearchSource` rows inside the `except` block before claims succeed (rollback uncommitted sources before writing the failed `AgentRun`).
4. **P0-4: Fix `$0` Google AI Studio Free-Tier Handling & `.env`/DB Config Split Brain (`backend/app/cost/engine.py`, `backend/app/cost/pricing.py`, `backend/app/workers/video_worker.py`, `backend/app/providers/factory.py`)**
   - When `GOOGLE_GENAI_USE_VERTEXAI=false` (Google AI Studio Free Tier key), recognize Gemini Flash text calls under the `free_tier` allowance bucket (respecting configurable RPM/daily caps) so `allow_paid_api_calls=False` does NOT block `$0` editorial/script/storyboard runs while still strictly blocking paid Vertex/Veo/Imagen/Google Cloud TTS calls!
   - Unify provider-enablement checks so `BudgetSettings` (DB) is the single runtime source of truth (bounded by `.env` safety ceilings where appropriate), eliminating the confusing mismatch between `/settings` checkboxes and worker behaviour.
   - Record real `result.input_tokens + result.output_tokens` from Gemini `usage_metadata` in `usage_ledger` and populate `AgentRun.provider` + `AgentRun.model` across all editorial workers.
5. **P0-5: Fix YouTube OAuth CSRF `state` Verification (`backend/app/api/v1/youtube.py`, `frontend/src/app/api/youtube/callback/route.ts`, `frontend/src/app/publishing/page.tsx`)**
   - Persist a short-lived single-use `oauth_state` nonce (TTL 10 min) on `GET /api/v1/youtube/oauth/start`.
   - Forward `?code=...&state=...` through `/api/youtube/callback/route.ts` to `/publishing`, and require + validate `state` in `POST /api/v1/youtube/oauth/callback`.

---

### P1 — Major Broken / Incomplete Core Workflows (Phase 2)
6. **P1-1: Fix Stage 1 Revision Dead End (`backend/app/api/v1/reviews.py` & `orchestrator.py`)**
   - When `POST /reviews/{id}/stage-one` receives `decision="revision_requested"`, immediately enqueue a `ProductionJob` (`run_pipeline` for script revision with `payload={"revision_notes": body.notes}`, or `rebuild_edit` for audio/music replacement) and forward `revision_notes` into `ScriptwriterWorker.generate_script(..., revision_notes=...)`.
7. **P1-2: Resolve Editorial Hold (`AWAITING_OWNER_ACTION` without Storyboard) Dead End (`backend/app/api/v1/productions.py`, frontend)**
   - Add explicit endpoints: `POST /api/v1/productions/{id}/revise-editorial` (update angle/notes & re-run from `RESEARCHING` or `EDITORIAL_EVALUATION`) and `POST /api/v1/productions/{id}/override-editorial` (owner explicitly accepts score `< 80` with logged `ApprovalEvent` and continues to `SCRIPT_DEVELOPMENT`) plus `POST /api/v1/productions/{id}/cancel`.
   - Render clear action buttons for `AWAITING_OWNER_ACTION` items in both **Editorial Studio** and **Review Queue**.
8. **P1-3: Make Production Studio Inspectable & Controllable (`frontend/src/app/studio/[id]/page.tsx`)**
   - **Following User Priority #2 & the `NovaCut AI` NLE workbench model:**
     - Render real scene previews (`AuthorizedMedia` `<img>` / `<video>`) for every scene (`Scene 01..N`) with a click-to-inspect **Scene Monitor** (9:16 + optional Shorts UI Safe-Zone overlay toggle).
     - Wire inline **Scene Prompt / Camera / Transition / Duration / On-Screen Text** editor directly to existing `PATCH /api/v1/productions/{id}/scenes/{scene_id}`.
     - Add inline `<audio>` players for **Narration**, **Background Music** (with track switcher from library), and **Mixed Master**.
     - Build a clean visual **Multi-Track Production Timeline** (Captions track + Scene visual blocks with `xfade` markers + Narration & Music tracks) with a one-click **`Rebuild Final Cut`** button (`POST /productions/{id}/rebuild-edit`) and visual indicator when a scene regeneration makes the current final render stale.
     - Add live 4-second auto-polling while the production is in any active running state, plus an expandable **Worker Logs (`agent_runs`)** & **Production Cost** drawer.
9. **P1-4: Add Degraded-Fallback Transparency to Media, QA & Review (`backend/app/workers/qa_worker.py`, `api/v1/productions.py`, frontend)**
   - Classify every scene asset explicitly as `ai_generated`, `stock_video`, `stock_photo`, or `degraded_fallback_card` (`provider == "ffmpeg_editorial"`).
   - Expose fallback count & percentage in `quality_reports` and display a prominent amber warning banner in **Production Studio** and **Stage 1 Review** whenever fallback editorial cards were used — never presenting them as stock or AI footage.
   - Set `synthetic_media_recommended` accurately based on actual AI-generated visuals/voice rather than blindly defaulting `True` for stock/card-only productions.
   - Replace hardcoded `fabricated_sources_detected: False` and `made_for_kids_reviewed: True` in `qa_worker.py` with genuine URL/claim-coverage checks and explicit Stage 1 checkbox tracking.
10. **P1-5: Complete Stage 1 & Stage 2 Review Evidence & Auto-Poll YouTube Processing (`frontend/src/app/review/page.tsx`, `backend/app/api/v1/youtube.py`)**
    - Add collapsible/tabbed evidence panels in Stage 1 Review for **Research Sources (clickable URLs)**, **Factual Claims (verified/disputed badges)**, **6-Dimension Originality Scorecard**, and **Storyboard Scene Breakdown**.
    - Auto-enqueue a background `poll_youtube_processing` job after `upload-private`, and display a direct clickable **Watch Private Upload on YouTube Studio** link during Stage 2 (`AWAITING_PUBLICATION_APPROVAL`).

---

### P2 — Product Restructuring, Editorial Depth & Video Quality Upgrades (Phases 3–4)
11. **P2-1: Restructure Navigation Into the 4 Unified Workspaces (`FRONTEND_UX_AUDIT.md` Section 4)**
    - Reorganise `StudioShell.tsx` into: **01. Command Centre** (`/`), **02. Editorial Studio** (`/editorial` + `/planner` alias), **03. Production Studio** (`/studio` & `/studio/[id]` absorbing asset bin from `/library`), **04. Publishing & Insights** (`/publishing` unifying Review Queue, Uploads/Calendar & Analytics), plus footer **Settings** (`/settings` absorbing `/onboarding`).
    - Add responsive mobile navigation drawer and unified error banners (removing silent `.catch(() => null)` swallows).
12. **P2-2: Fix Video & Audio Production Craft Issues (`VIDEO_QUALITY_AUDIT.md`)**
    - **Eliminate prompt-leakage & mid-word truncation on fallback cards:** Never pass `scene.narrative_purpose` into `render_editorial_card_png()` (caused `"PROVIDE POWERFUL RESOLUTION EMPHASIZING"` on screen!); use only clean viewer-facing `scene.on_screen_text` or a concise 3–5 word key phrase, and word-wrap the topic eyebrow cleanly instead of `[:44]` mid-word truncation.
    - **Replace random Flickr photos with real Wikimedia Commons archival search + Pexels/Pixabay:** Implement genuine Wikimedia Commons image search keyed off the verified historical/subject entities from `ResearchWorker` (e.g., `"Smedley Butler"`, `"Franklin D. Roosevelt"`) instead of uncurated Openverse Flickr (which returned a Mexican hotel room, Amal Clooney in the Maldives, and a flaming Ghost Rider skeleton!), deduplicate URLs across scenes, and guide owner to add free `$0` Pexels & Pixabay keys for vertical HD video.
    - **Thumbnail text collision fix:** Extract `bold_cover_variant` base frame from `video_only` (pre-caption burn) instead of `final_mp4` so the cover title banner never overlaps burned-in `.ass` captions (`"committee that wealthy"`).
    - **Audio & music reliability:** Stop silently swallowing music-fetch errors (`audio_worker.py:248`) — log a QA warning when no music was mixed, add resilient Openverse/Wikimedia fallback queries, and fix `select_licensed_music()` so subsequent productions rotate/fetch mood-matched tracks instead of reusing track #1 forever.
    - **Render `scene.on_screen_text`:** Optionally overlay subtle documentary chapter/fact upper-third tags (`y=220–320`, clear of bottom captions at `MarginV=340`) when `on_screen_text` is non-empty.
    - **Faster FFmpeg CPU rendering:** Optimize `build_ken_burns_filter` and `-preset fast` so a 45–60s Short renders in ~45s instead of **5m 55s** on Docker CPU.
13. **P2-3: Editorial Studio Depth**
    - Add `PATCH /api/v1/productions/{id}/script` so the owner can manually tweak narration wording, fix typos, or adjust hooks before storyboard generation.
    - Add secondary research connectors (e.g., Wikimedia Commons / Library of Congress / Chronicling America / arXiv public APIs at `$0`) so research isn't restricted solely to Wikipedia intro paragraphs.
    - Add `PATCH /api/v1/ideas/{id}` and display `get_channel_performance_summary()` insights directly inside Editorial Studio & Publishing/Insights.
14. **P2-4: Complete Settings & Analytics Controls**
    - Wire `PUT /api/v1/billing/pricing`, all 5 hidden `BudgetSettings` caps, audio preview players on Openverse search results & library rows, Edge TTS voice selector (`en-US-ChristopherNeural`, `en-US-AriaNeural`, etc.) + `speaking_rate`/`pitch`, and full Analytics columns (`comments`, `avg_view_percentage`, YouTube link, error banner).

---

### P3 — Polish & Nice-to-Haves (Phase 5)
15. Visual Publishing Calendar view for `SCHEDULED` (`publishAt`) slots & `approval_events` audit timeline.
16. Lightweight SVG/Recharts trend visualization for Views / Retention / Cost-per-Video in **Publishing & Insights**.
17. Custom stock footage/image upload UI (`POST /api/v1/assets/upload`) with commercial-use license records.

---

## 3. Mandatory Missing Tests to Add (Closing Test-Suite Blind Spots)

The current 43-test suite missed all 4 P0 live bugs. Add the following automated tests before declaring Phase 1–2 complete:
1. **`test_llm_schemas_google_genai_compatibility`**: Pass every Pydantic schema in `app/schemas/llm_outputs.py` through `google.genai._transformers.t_schema()` (would have caught `ScriptOutput` `gt=0.5` immediately!).
2. **`test_orchestrator_retry_and_state_recovery`**: Simulate a transient `503` failure inside `RESEARCHING`, `EDITORIAL_EVALUATION`, `SCRIPT_DEVELOPMENT`, and `STORYBOARD_GENERATION`, run `runner.py` retry, and verify: (a) `previous_state` is NOT corrupted to `FAILED`, (b) the failed worker IS re-executed (not skipped!), and (c) partial `ResearchSource` rows aren't stranded with 0 claims.
3. **`test_cost_engine_ai_studio_free_tier`**: Verify `allow_paid_api_calls=False` allows Google AI Studio Free Tier Gemini text calls while strictly blocking paid Veo/Imagen/Google Cloud TTS.
4. **`test_stage_one_revision_enqueues_job_with_notes`**: Verify `POST /reviews/{id}/stage-one` (`decision="revision_requested"`) creates a `ProductionJob` and passes `revision_notes` to `ScriptwriterWorker`.
5. **`test_editorial_hold_override_and_revise`**: Verify `<80` originality hold can be revised or explicitly overridden by owner with audit log.
6. **`test_caption_worker_real_wav_in_docker`**: Run `CaptionWorker.generate_captions(..., use_faster_whisper=True)` against a real short WAV in Docker/CI (would have caught the PyAV `metadata_errors` crash!).
7. **`test_oauth_state_csrf_validation`**: Verify `POST /youtube/oauth/callback` rejects missing, expired, or mismatched `state` tokens (`400`/`403`).
8. **`test_real_golden_path_ffmpeg_render_and_fallback_qa`**: Run `VideoGenerationWorker` (with `FreeMediaProvider` mocked HTTP) → `AudioWorker` → `CaptionWorker` → real `EditingWorker` (FFmpeg) → `QualityAssuranceWorker` and verify fallback card count is accurately flagged in `quality_reports`.
