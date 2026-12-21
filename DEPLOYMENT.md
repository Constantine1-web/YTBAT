# Deployment Guide (`DEPLOYMENT.md`)

## Local Development (Docker Compose)
1. Ensure Docker Desktop (or PostgreSQL 16 + FFmpeg) is installed.
2. Copy `.env.example` to `.env` and set `TOKEN_ENCRYPTION_KEY`.
3. Run `docker compose up --build`.
   - PostgreSQL automatically runs migrations in `supabase/migrations/`.
   - FastAPI runs on `http://localhost:8000`.
   - Background worker polls `production_jobs`.
   - Next.js runs on `http://localhost:3000`.

## Production Readiness Checklist
- Apply `supabase/migrations/0001_initial_schema.sql`, `0002_rls_and_indexes.sql`, and `0003_provider_pricing_seed.sql` to your Supabase PostgreSQL project.
- Set `APP_ENV=production`, `DEV_AUTH_BYPASS=false`, strong `TOKEN_ENCRYPTION_KEY`, `OWNER_USER_ID`, and `SUPABASE_JWT_SECRET`.
- Configure Cloudflare R2 (`STORAGE_BACKEND=r2`) so large media assets are never stored in Supabase PostgreSQL.
- Deploy background workers and FFmpeg pipeline to Google Cloud Run or a dedicated container host; verify frontend hosting terms before commercial production deployment.
