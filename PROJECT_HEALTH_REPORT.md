> [!NOTE]
> **Historical Snapshot (d3dadb7):** This audit reflects an earlier commit and is superseded by later upgrades (including Epic 1 hardening). Run GET /openapi.json and review ARCHITECTURE.md, DATABASE.md, and BILLING.md for current live state.

# Project Health Report (`PROJECT_HEALTH_REPORT.md`)

**Project:** YouTube Automation Studio (`YTBAT`)  
**Audit Date:** 2026-12-24  
**Repository Baseline:** `main` @ `d3dadb7` (preceded by `3c4fa82`, `12b1f7b`, `22cd27b`)  
**Audit Nature:** Comprehensive read-only codebase inspection, live Supabase forensics, and a real zero-direct-charge (`$0.00`) Golden-Path end-to-end production test.

---

## 1. Executive Health Assessment

| Dimension | Health Grade | Summary Verdict |
|---|---|---|
| **Core Architecture & Data Model** | **A-** | Clean separation of FastAPI backend, PostgreSQL `FOR UPDATE SKIP LOCKED` job queue, 22 relational tables with RLS, encrypted OAuth storage, modular providers, and deterministic state machine. **Preserve all of this.** |
| **Live End-to-End Pipeline Reliability** | **D (BLOCKED)** | **A real non-mock `$0` production CANNOT complete end-to-end in `d3dadb7`.** Live execution uncovered **4 deterministic P0 showstoppers** (CostEngine blocking AI Studio Free Tier, `ScriptOutput` `exclusiveMinimum` schema crash, `faster-whisper`/`av=19.1.0` PyAV crash, and orchestrator retry state corruption) — all completely missed by the 43 mocked tests. |
| **Editorial & Script Intelligence** | **B+** | Once unblocked, live Wikipedia + Gemini 3.5 Flash produced 4 real sources, 5 verified 95%-confidence claims, an `87/100` originality score, and a genuinely strong 118-word spoken Shorts script. |
| **Visual & Media Output Quality (`$0` Stack)** | **F (UNPUBLISHABLE)** | Visual inspection of rendered PNG frames revealed random irrelevant Openverse/Flickr photos (Mexican hotel room, Amal Clooney in Maldives, flaming CGI Ghost Rider skeleton), 62.5% fallback cards leaking internal AI prompt notes (`"PROVIDE POWERFUL RESOLUTION EMPHASIZING"`), silently missing background music, and cover thumbnail text collision — while QA reported **`OVERALL_PASSED: True, 0 warnings`**. |
| **Frontend Studio Experience** | **C-** | Clean dark UI shell, but fragmented across 8 admin-style pages with dead-end states (`AWAITING_OWNER_ACTION` hold, Stage 1 revisions), zero live auto-polling, and a non-inspectable Production Studio where scenes cannot be watched, edited, or rebuilt. |
| **Publishing Gate & Security** | **B (P0 CSRF Fix Needed)** | Server-enforced two-stage approval gate, upload idempotency, Fernet token encryption, and `containsSyntheticMedia` preservation are strongly engineered (mock-verified). Needs OAuth CSRF `state` validation (P0) and 1 controlled live private upload test. |

---

## 2. Diagnosis: Problem One vs Problem Two

The core finding of this audit confirms the exact dual diagnosis:

### Problem One — Technically Broken / Disconnected (Blocks Real Usage Today)
1. **P0-1 (`schemas/llm_outputs.py`):** `SceneAllocationItem.est_sec = Field(gt=0.5, le=45.0)` emits `exclusiveMinimum`, crashing **100% of live Gemini `ScriptwriterWorker` calls** via `google-genai` `types.Schema` validation before any HTTP call.
2. **P0-2 (`caption_worker.py` + Docker `av=19.1.0` / `faster-whisper=1.2.1`):** `faster_whisper` calls `av.open(..., metadata_errors="ignore")`, crashing **100% of live Docker `CaptionWorker` runs** with `TypeError`, and `except ImportError` fails to catch or degrade cleanly.
3. **P0-3 (`orchestrator.py` + `runner.py` + `research_worker.py`):** Pre-execution state transitions skip failed stages on recovery; auto-retry while `state == FAILED` falls through to `_run_media_to_qa()` → overwrites `previous_state = FAILED` & original error (observed live in Supabase `050419e0`); no Gemini `503`/`429` retry backoff; `ResearchWorker` commits partial sources before failing.
4. **P0-4 (`cost/engine.py` + `video_worker.py` + `factory.py`):** `CostEngine` blocks `$0` Google AI Studio Free Tier when `allow_paid_api_calls=False`; `.env` vs DB `budget_settings` split brain makes `/settings` toggles misleading.
5. **P0-5 (`api/v1/youtube.py` + `/api/youtube/callback`):** OAuth CSRF `state` is generated on start, dropped by Next.js callback route, and never validated.
6. **P1 Dead Ends & Unlinked Endpoints:** Stage 1 `revision_requested` transitions state without enqueuing a job; `<80` originality hold (`AWAITING_OWNER_ACTION`) has zero UI actions; `PATCH /scenes/{id}`, `PUT /billing/pricing`, and `Rebuild Edit` (in Studio) are unlinked from the UI.

### Problem Two — Functionally Complete, Creatively & Experientially Underdeveloped
1. **Unpublishable `$0` Visual Resolver:** Without Pexels/Pixabay keys or real Wikimedia Commons archival search, `FreeMediaProvider` pairs historical Shorts with bizarre Flickr photos and static cards that leak internal `narrative_purpose` notes — and `QualityAssuranceWorker` passes them with 0 warnings.
2. **Blind Production Studio:** `/studio/[id]` shows text badges instead of playable scene previews, editable prompts, audio/music players, and a multi-track timeline.
3. **Fragmented 8-Page Navigation:** Creating, inspecting, and releasing one Short requires hopping across 6 separate pages instead of 4 coherent workspaces (**Command Centre**, **Editorial Studio**, **Production Studio**, **Publishing & Insights**).
4. **Silent Audio & Render Bottlenecks:** Openverse music fetch failed silently (`except Exception: music_track = None`), leaving dry narration with zero QA warning; single-threaded FFmpeg Ken Burns + `xfade` took `5m 55s` for a 51s Short.

---

## 3. Evidence Summary & Test-Suite Blind Spots

- **Automated Test Suite (`43 passed, 1 skipped`):** Verified auth, DB FKs, queue locking, state transitions, budget math, upload idempotency, and the server-enforced two-stage publishing gate — **but missed ALL 4 live P0 bugs** because:
  - Every editorial test used `use_mock=True` (never passed `llm_outputs.py` through `google.genai._transformers.t_schema`).
  - Every caption test passed `use_faster_whisper=False` (never executed `faster-whisper` + PyAV inside Docker).
  - `test_full_e2e_pipeline.py` monkeypatched `EditingWorker.assemble_production` and never tested transient failure recovery inside `_run_to_storyboard_or_final()`.
  - `test_cost_engine.py` never tested `$0` Google AI Studio Free Tier with `allow_paid_api_calls=False`.
- **Live Verification Evidence Collected:**
  - Live Supabase DB (`wmzpnsvfwewwdbccgaoj`): Confirmed live single-owner auth, channel profile, encrypted YouTube OAuth connection, and exact forensic failure trace of production `050419e0-ea38-4dec-9539-4eb2aee288f9`.
  - Live `$0` Golden-Path Audit (*"The 1933 Business Plot Against FDR"*): Confirmed all 4 P0 bugs live, verified real Wikipedia + Gemini 3.5 Flash editorial/script/storyboard outputs, rendered a real 1080×1920 51.23s MP4, probed audio loudness/silence, and visually inspected all 6 rendered PNG frames.

---

## 4. Audit Deliverable Index

1. **[PROJECT_HEALTH_REPORT.md](PROJECT_HEALTH_REPORT.md)** — Executive health grades, Problem 1 vs Problem 2 diagnosis, and evidence summary (this document).
2. **[FEATURE_FUNCTIONALITY_MATRIX.md](FEATURE_FUNCTIONALITY_MATRIX.md)** — 22-feature classification matrix (`FULLY FUNCTIONAL` through `BROKEN`/`UNVERIFIED`) with components, endpoints, tables, evidence, severity, and fixes.
3. **[END_TO_END_WORKFLOW_AUDIT.md](END_TO_END_WORKFLOW_AUDIT.md)** — All 16 lifecycle transitions traced end-to-end plus live forensic case studies (`050419e0` and `$0` Golden-Path test).
4. **[FRONTEND_UX_AUDIT.md](FRONTEND_UX_AUDIT.md)** — All 14 Next.js routes audited plus architectural blueprint for the **4 Unified Workspaces** (**Command Centre**, **Editorial Studio**, **Production Studio**, **Publishing & Insights**).
5. **[VIDEO_QUALITY_AUDIT.md](VIDEO_QUALITY_AUDIT.md)** — Concrete evaluation of Research, Script, Visuals, Audio, Captions, and Editing backed by visual inspection of 6 actual rendered PNG frames.
6. **[PRIORITISED_REMEDIATION_PLAN.md](PRIORITISED_REMEDIATION_PLAN.md)** — Sequenced P0 → P1 → P2 → P3 engineering plan and 8 mandatory new integration tests.
