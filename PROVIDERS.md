# External AI & Media Providers (`PROVIDERS.md`)

All external AI integrations sit behind strict Python protocol interfaces in `backend/app/providers/interfaces.py` and configurable factory selection in `backend/app/providers/factory.py`.

## Verified Provider Landscape (December 2026)
1. **Gemini Reasoning / Text (`GeminiLLMProvider`)**:
   - Uses `google-genai` SDK with configurable `GEMINI_TEXT_MODEL` / `GEMINI_REASONING_MODEL`.
2. **Video Generation (`VideoGenerationProvider`)**:
   - **Primary (`GeminiOmniVideoProvider`)**: `gemini-omni-1.2-flash` via `v1beta` Interactions API (`aspect_ratio="9:16"`, durations `"3s"`–`"15s"`, resolutions up to `4k`).
   - **Alternative (`VertexVeoVideoProvider`)**: `veo-3.1-generate-001` GA async operations (4/6/8s, `9:16`).
   - **Retired**: `veo-3.1-*-preview` endpoints (shut down Oct 22, 2026) are never used.
   - **Google Flow**: Consumer Flow credits (e.g., 1,000 monthly credits on Google AI Pro) belong to the Flow web app and are never automated via UI clicks or undocumented APIs.
3. **Image Generation (`GeminiImageProvider`)**:
   - Configurable native Gemini image models (e.g., `gemini-3.1-flash-lite-image`, `gemini-nano-banana-2.1`, `gemini-nano-banana-3`). Requires a paid billing tier (no free tier).
4. **Voice Narration (`GoogleCloudTTSProvider`)**:
   - Tracks monthly free allowances (1M chars/month for Neural2/Chirp 3 HD; 4M chars/month for Standard/WaveNet; 100k for Studio). Requires explicit `GOOGLE_CLOUD_TTS_ENABLED=true`.
5. **YouTube Data API v3 (`YouTubeService`, `YouTubeOAuthManager`)**:
   - Minimal OAuth scopes (`youtube.upload`, `youtube.readonly`, `youtube.force-ssl`) with Fernet-encrypted refresh tokens.
   - Submits `status.containsSyntheticMedia` on `videos.insert` and re-submits it on `videos.update` when transitioning from `private` to `public`.
