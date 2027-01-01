> [!NOTE]
> **Historical Snapshot (d3dadb7):** This audit reflects an earlier commit and is superseded by later upgrades (including Epic 1 hardening). Run GET /openapi.json and review ARCHITECTURE.md, DATABASE.md, and BILLING.md for current live state.

# Production & Video Quality Audit (`VIDEO_QUALITY_AUDIT.md`)

**Audit Date:** 2026-12-24  
**Codebase Baseline:** Commit `d3dadb7`  
**Audited Artifact:** Live `$0.00` Golden-Path YouTube Short (*"The 1933 Business Plot Against FDR"*, 1080×1920, 30FPS H.264/AAC, 51.23s, 10.67 MB), evaluated via **actual script/source text, audio loudness/silence probe, and visual inspection of 6 extracted PNG frames** (`frame_1_8pct.png`, `frame_2_25pct.png`, `frame_3_45pct.png`, `frame_4_68pct.png`, `frame_5_88pct.png`, `bold_cover_variant.png`) plus prior dry-run `thumbnail.png`.

---

## 1. Honest Overall Quality Verdict

**Technical validity: PASS (1080×1920 30FPS H.264/AAC, crisp Shorts-safe `.ass` karaoke captions, clean Edge TTS voice).**  
**Publishable creative quality: FAIL — UNPUBLISHABLE IN CURRENT `$0` CONFIGURATION.**

Despite `QualityAssuranceWorker` reporting `OVERALL_PASSED: True, ISSUES: [], WARNINGS: []`, visually inspecting the actual rendered frames revealed severe visual-relevance failures, internal AI prompt text leaking onto screen, missing background music, and cover thumbnail text collisions.

---

## 2. Dimension-by-Dimension Production Quality Audit

### 2.1 Research Quality — **Grade: B- (Solid Grounding, Narrow Source Base)**
- **What worked:**
  - Live `ResearchWorker` retrieved **4 real, relevant Wikipedia articles** (`Business Plot`, `Smedley Butler`, `Samuel Dickstein`, `List of coups and coup attempts by country`) with zero fabricated URLs.
  - Extracted **5 concrete, 95%-confidence verified claims** capturing both sides of the record (Smedley Butler's 1934 sworn testimony, the McCormack-Dickstein Committee's final report confirming coup discussions, the accused businessmen's denials & media ridicule, Butler's two Medals of Honor, and Samuel Dickstein's later NKVD file reveal).
- **What is weak / broken:**
  - **Wikipedia-only retrieval:** `ResearchWorker._search_public_sources()` queries only `en.wikipedia.org` intro extracts (`exchars=1200`). It does not prioritize or fetch primary government/academic archives (e.g., Library of Congress, National Archives, Chronicling America, arXiv).
  - **Inaccessible in Review:** Retrieved sources and verified/disputed claims are **hidden from `/review`**, violating the requirement that owners verify citations before upload.
  - **Minor parametric bleed:** The script mentioned `"five hundred thousand veterans"` (historically true of Butler's testimony, but not in the 1,200-char intro extract — pulled from Gemini's parametric memory rather than strictly checked against `FactualClaim` rows).

### 2.2 Script Quality — **Grade: A- (Strong Spoken Craft Once P0 Schema Bug Is Patched)**
- **Observed live script (118 words, ~50.8s spoken by Edge TTS):**
  > *"In 1934, America's most decorated Marine revealed a secret plot to overthrow FDR. Major General Smedley Butler testified before a congressional committee that wealthy Wall Street financiers approached him to lead a fascist military coup. The proposed plan aimed to replace President Franklin D. Roosevelt with a dictator backed by five hundred thousand veterans. While the accused titans of industry completely denied the allegations and newspapers mocked the story, Congress investigated. The committee's final report confirmed that discussions for a coup actually took place. Intriguingly, co-investigator Samuel Dickstein was decades later exposed in Soviet files as a paid NKVD agent. History almost changed forever because one general refused to stay silent about a secret plot to overthrow FDR."*
- **Strengths:**
  - Crisp 13-word cold-open hook with zero generic AI clichés (`"Did you know"`, `"In today's video"`).
  - Natural spoken cadence, balanced attribution (`"testified"`, `"denied the allegations"`, `"final report confirmed"`), and a seamless loop-back ending.
- **Weaknesses:**
  - **Word-budget calibration:** 118 words was estimated at `45.0s` (`~2.62 wps`) by Gemini, but `EdgeTTS` (`en-US-ChristopherNeural` at `1.0×`) read it in **50.83s** (`~2.32 wps`, 13% slower than target).
  - **No human script editing:** Owner cannot tweak wording or trim claims before storyboard generation.

### 2.3 Visual Quality — **Grade: F (Severe Relevance Breakdown & Prompt-Leakage Cards)**
**Visual inspection of all 6 extracted frames exposed 4 critical visual defects:**

1. **Catastrophically Irrelevant Openverse/Flickr Photos (Scenes 1–3 = 37.5% of Short):**
   - **Scene 1 (`frame_1_8pct.png` — intended: *1930s US Marine General Smedley Butler*):** Displayed a random **Mexican hotel bookshelf with a painting of Saint Bruno, a cuckoo clock, and a vintage wooden radio** (`openverse/flickr`, `"Portrait of San Bruno..."`) because `extract_visual_keywords()` distilled the prompt down to `"portrait 1930s"`.
   - **Scene 2 (`bold_cover_variant.png` — intended: *1930s Congressional courtroom*):** Displayed **Amal Clooney stepping off a speedboat in the Maldives** (`openverse/flickr`, `"President Nasheed's legal team visit to HC, Maafushi Jail..."`, with `"www.fihalhohi.com"` watermark-like boat lettering visible!).
   - **Scene 3 (`frame_2_25pct.png` — intended: *1930s Wall Street financiers over financial ticker*):** Displayed a **flaming red CGI skeleton riding a flaming skeleton horse** (`openverse/flickr`, `"I am the real ghost rider"`)!!
2. **Excessive Degraded Fallback Cards (Scenes 4–8 = 62.5% of Short):**
   - 5 consecutive scenes (30+ seconds straight!) fell back to static dark FFmpeg cards (`ffmpeg_editorial/editorial-card-1080x1920`).
   - Despite `free_media.py`'s docstring mentioning Wikimedia Commons, **Wikimedia Commons archival image search is NOT actually implemented** — only Pexels (unconfigured), Pixabay (unconfigured), and Openverse Flickr!
3. **Internal AI Production Instructions Leaked Directly Onto Video Frames:**
   - Because `video_worker.py:94` sets `headline = scene.on_screen_text or scene.narrative_purpose`, scenes without `on_screen_text` printed the Visual Director's internal notes verbatim in huge white letters across the screen:
     - **`frame_3_45pct.png` (Scene 4):** **`"ILLUSTRATE THE SCOPE OF THE COUP AND THE TARGET,"`** (truncated mid-sentence with a trailing comma!)
     - **`frame_5_88pct.png` (Scene 8):** **`"PROVIDE POWERFUL RESOLUTION EMPHASIZING"`** (literally an internal AI writing directive!)
   - Even on Scene 6 (`frame_4_68pct.png`), where `on_screen_text` was set (`"CONGRESSIONAL REPORT CONFIRMED"`), the grey eyebrow header truncated `production.working_topic[:44]` mid-word: **`"THE 1933 BUSINESS PLOT ALLEGED WALL STREET C"`**!
   - Also caught a Gemini storyboard spelling typo in Scene 3 (`'FASICST MILITARY COUP?'`) that the owner had no UI way to fix before generation.
4. **Zero QA / UI Fallback Disclosure:**
   - `QualityAssuranceWorker` reported **`OVERALL_PASSED: True, ISSUES: [], WARNINGS: []`** even though 62.5% of the Short was fallback cards and 37.5% was random Flickr photos!

### 2.4 Audio Quality — **Grade: C+ (Clean Voice, Silently Missing Background Music)**
- **Observed FFmpeg audio probe (`volumedetect` / `silencedetect`):**
  - `mean_volume: -20.8 dB`, `max_volume: -2.8 dB` (clean headroom, zero clipping, intelligible `en-US-ChristopherNeural` voice).
  - `silence_start: 49.93s` → `silence_end: 51.22s` (`1.29s` trailing silence from `apad=pad_dur=0.6` + speech tail).
- **Critical Audio Gaps Found:**
  1. **Background music silently vanished (`music_track = None`, no `mixed_audio` created):** `AudioWorker.generate_narration()` caught and silently swallowed an Openverse Audio API failure (`audio_worker.py:248: except Exception: music_track = None`) with **zero warning in `AgentRun` or `QualityReport`**, so `sidechaincompress` and `loudnorm` never ran on this Short!
  2. **Sticky single-track library bug:** Once any 1 track is downloaded into the library, `audio_worker.py:239` (`select_licensed_music`) reuses that exact same track for every future video forever instead of matching each story's `music_mood_query`.
  3. **Captions run on mixed audio:** When music *is* present, `orchestrator.py:167` passes `mixed_audio` (voice + music) instead of clean `narration_audio` to `CaptionWorker`, hurting Whisper word-timestamp precision.

### 2.5 Editing, Captions & Thumbnail Quality — **Grade: B- (Strong Captions & Pacing Architecture, Key Flaws)**
- **What visually excelled (confirmed in all 5 video frames):**
  - **Shorts-grade `.ass` karaoke captions:** Bold Liberation Sans (`72pt`), thick black outline (`Outline=6`), crisp active-word amber-gold highlight (`&H0015CCFF&`), 2–4 word beats (`41 beats`), positioned cleanly in the Shorts safe zone (`MarginV=340`) well above YouTube's bottom overlay and clear of the right-hand action column (`MarginLR=120`).
  - **Audio-synced scene scaling + `xfade` transitions:** Final MP4 (`51.233s`) matched `50.832s` narration + `0.40s` tail pad down to the exact frame without clipping speech.
- **Concrete Editing & Thumbnail Flaws Found:**
  1. **Faster-Whisper crashed in Docker (`av=19.1.0` vs `faster_whisper=1.2.1`):** Forced fallback to linear `script_forced_alignment`, which drifts slightly from actual spoken pauses compared to real word timestamps.
  2. **Cover thumbnail text-on-text collision (`bold_cover_variant.png`):** Because `_extract_candidate_thumbnails()` extracts `frame_20pct` from `final_mp4` (AFTER burning `.ass` captions), the bold title banner (`"THE 1933 WALL STREET PLOT TO OVERTHROW FDR"`) appears **above a stray partial burned caption (`"committee that wealthy"`)** at the bottom of the cover!
  3. **`ProductionScene.on_screen_text` completely ignored:** `EditingWorker` never renders scene callouts on video/photo scenes.
  4. **Slow CPU render time (`5m 55s` for 51s Short):** Single-threaded `zoompan` at 1296×2304 + 8-way software `xfade` + `-preset medium` took nearly 6 minutes on Docker CPU.

---

## 3. Concrete Fixes Needed to Reach Publishable `$0` Quality

1. **Replace uncurated Flickr searches with high-relevance `$0` visual sources:**
   - Implement **real Wikimedia Commons archival photo search** (searching by the actual historical entities extracted by `ResearchWorker`, e.g., `"Smedley Butler"`, `"Franklin D. Roosevelt"`, `"United States Capitol 1930s"`, pulling verified public-domain/CC historical photographs!).
   - Prioritize **Pexels & Pixabay vertical HD video clips** (free `$0` API keys, zero credit card) for non-archival atmospheric/motion scenes, with strict aspect-ratio and keyword relevance filtering and per-production deduplication.
   - Add an optional **Gemini Image / Pollinations / free-tier image preview** or allow the owner to **upload/swap any scene asset manually** inside **Production Studio**.
2. **Eliminate internal prompt leakage on fallback cards:**
   - Never pass `scene.narrative_purpose` into `render_editorial_card_png()`! Use only clean viewer-facing `scene.on_screen_text` (or a concise 3–5 word key fact from `narration_segment`), word-wrap the eyebrow cleanly (never `[:44]` mid-word), and **always flag fallback cards as an explicit QA warning + amber UI badge**.
3. **Fix Cover Thumbnail Cleanliness:** Extract candidate thumbnails from `video_only` (before `.ass` caption burn) so `bold_cover_variant` has zero stray subtitle fragments.
4. **Fix Audio & Music Reliability:** Log music fetch errors as QA warnings, add a clean local fallback royalty-free track bundle or Wikimedia/Openverse retry so music doesn't silently vanish, and pass clean `narration_audio` to `CaptionWorker`.
5. **Optimize FFmpeg Render Speed:** Switch final encode to `-preset fast` (or `veryfast`) and optimize Ken Burns oversampling so a 45–60s Short renders in ~35–60 seconds instead of ~6 minutes.
