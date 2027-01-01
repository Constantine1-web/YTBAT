-- YouTube Automation Studio - Migration 0010: Shared PostgreSQL API Rate Limits (Epic 1C)
-- Replaces process-local in-memory rate-limit counters so limits hold across
-- multiple backend workers, multiple containers, and restarts without Redis.

CREATE TABLE IF NOT EXISTS public.api_rate_limits (
    bucket_key TEXT NOT NULL,
    window_start TIMESTAMPTZ NOT NULL,
    hit_count INTEGER NOT NULL DEFAULT 1 CHECK (hit_count >= 1),
    expires_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (bucket_key, window_start)
);

CREATE INDEX IF NOT EXISTS idx_api_rate_limits_expires
    ON public.api_rate_limits (expires_at);

-- Deny-all to PostgREST/anon/authenticated JWTs; backend connects directly.
ALTER TABLE public.api_rate_limits ENABLE ROW LEVEL SECURITY;
