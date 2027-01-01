# Deployment Guide (`DEPLOYMENT.md`)

YouTube Automation Studio runs **FFmpeg 1080×1920 rendering**, **Faster-Whisper local transcription (~1–2 GB RAM)**, and a **continuous PostgreSQL background worker**. Because of those media-processing requirements, a **local Docker host** or a **single 4 GB+ RAM Linux VPS** is far more reliable and economical than splitting across 512 MB serverless free tiers.

---

## 1. Local Production / Development (Docker Compose — `$0/month`)

Best for producing and publishing your first 5–10 Shorts as a single owner.

1. Ensure Docker Desktop (Windows/macOS) or Docker Engine (Linux) is running.
2. Copy `.env.example` to `.env`, configure Supabase (`DATABASE_URL`, `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY`, `SUPABASE_JWT_SECRET`, `OWNER_USER_ID`), `TOKEN_ENCRYPTION_KEY`, `GOOGLE_API_KEY`, and YouTube OAuth credentials.
3. Start the stack:
   ```bash
   docker compose up -d --build
   ```
   - Frontend: `http://localhost:3000`
   - FastAPI Backend: `http://localhost:8000` (`/api/v1/health`)
   - Background Worker: polls `production_jobs` continuously inside `ytbat-worker`

---

## 2. One-Command Single-VPS Production Deployment (Auto-HTTPS via Caddy)

Recommended when you want 24/7 remote access from any browser or phone. Works on **Oracle Cloud Always Free ARM (`$0/mo`, 4 OCPU / 24 GB RAM)** or any **4 GB RAM Ubuntu VPS (`~$5–$7/mo`, e.g. Hetzner CX22 / DigitalOcean)**.

### Prerequisites
- A domain or subdomain (e.g. `studio.yourdomain.com`) with an **A record** pointing to your VPS public IP.
- Ports **80** and **443** open in the VPS firewall/security list.
- All 5 SQL migrations applied in Supabase (`supabase/migrations/0001` through `0005`).

### Step-by-Step Setup on the VPS

1. **Install Docker & Compose plugin (Ubuntu/Debian):**
   ```bash
   curl -fsSL https://get.docker.com | sh
   sudo usermod -aG docker $USER
   newgrp docker
   ```

2. **Clone the repository:**
   ```bash
   git clone https://github.com/Constantine1-web/YTBAT.git
   cd YTBAT
   ```

3. **Create `.env` for production** (starting from `.env.example`):
   ```env
   APP_ENV=production
   STUDIO_DOMAIN=studio.yourdomain.com
   APP_BASE_URL=https://studio.yourdomain.com
   BACKEND_BASE_URL=https://studio.yourdomain.com
   DEV_AUTH_BYPASS=false

   # Supabase PostgreSQL (Transaction/Session Pooler URL) + Auth
   DATABASE_URL=postgresql+psycopg://...
   NEXT_PUBLIC_SUPABASE_URL=https://<project>.supabase.co
   NEXT_PUBLIC_SUPABASE_ANON_KEY=...
   SUPABASE_JWT_SECRET=...
   OWNER_USER_ID=<your-supabase-user-uuid>

   # Encryption & YouTube OAuth
   TOKEN_ENCRYPTION_KEY=<fernet-key>
   YOUTUBE_CLIENT_ID=...
   YOUTUBE_CLIENT_SECRET=...
   YOUTUBE_REDIRECT_URI=https://studio.yourdomain.com/api/youtube/callback

   # Zero-direct-charge AI & Media defaults
   GOOGLE_API_KEY=...
   GOOGLE_GENAI_USE_VERTEXAI=false
   ALLOW_PAID_API_CALLS=false
   VIDEO_GENERATION_ENABLED=false
   IMAGE_GENERATION_ENABLED=false
   GOOGLE_CLOUD_TTS_ENABLED=false
   FREE_MEDIA_ENABLED=true
   VOICE_PROVIDER=kokoro_tts
   KOKORO_ENABLED=true
   KOKORO_VOICE=am_michael
   ```

4. **Update Google Cloud Console & Supabase Redirect URLs:**
   - In **Google Cloud Console → APIs & Services → Credentials → OAuth 2.0 Client**:
     - Add Authorized JavaScript origin: `https://studio.yourdomain.com`
     - Add Authorized redirect URI: `https://studio.yourdomain.com/api/youtube/callback`
   - In **Supabase Dashboard → Authentication → URL Configuration**:
     - Set Site URL to `https://studio.yourdomain.com` and add `https://studio.yourdomain.com/**` to Redirect URLs.

5. **Launch everything with one command:**
   ```bash
   docker compose -f docker-compose.prod.yml up -d --build
   ```
   Caddy automatically provisions and renews a Let's Encrypt TLS certificate for `https://studio.yourdomain.com`, routes `/api/v1/*` to FastAPI and `/*` to Next.js on the same origin, keeps `backend` and `frontend` off public ports, and persists both `/app/storage` (`ytbat_media`) and Faster-Whisper models (`ytbat_whisper_cache`) across restarts.

6. **Verify live health:**
   ```bash
   curl -s https://studio.yourdomain.com/api/v1/health
   docker compose -f docker-compose.prod.yml ps
   ```

---

## 3. Operational Notes & Hardening Checklist

- **YouTube OAuth "Testing" Mode (7-day refresh token expiry):** While your Google Cloud OAuth consent screen is in *Testing* mode, refresh tokens expire every 7 days. Re-click **Connect YouTube** in Publishing when needed, or publish the OAuth app in Google Cloud Console for long-lived refresh tokens.
- **Optional Cloudflare R2 Media Storage:** Single-VPS named Docker volumes (`ytbat_media`) work at `$0` with zero extra accounts. If you later outgrow VPS disk space, set `STORAGE_BACKEND=r2` and supply `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, and `R2_BUCKET_NAME`.
- **Single-Owner Lock:** Keep `DEV_AUTH_BYPASS=false` and `OWNER_USER_ID` set so no other Supabase account can access your studio API.
- **Updating the VPS:**
  ```bash
  git pull origin main
  docker compose -f docker-compose.prod.yml up -d --build
  ```
