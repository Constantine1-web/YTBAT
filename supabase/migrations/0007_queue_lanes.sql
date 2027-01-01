-- YouTube Automation Studio - Migration 0007: Two-Lane Job Queue
-- Separates quick interactive jobs ('fast') from heavy renders/pipelines ('render')
-- so scene regeneration, caption re-burns, analytics sync, and YouTube polling are never starved.

ALTER TABLE production_jobs
    ADD COLUMN IF NOT EXISTS lane VARCHAR(16) NOT NULL DEFAULT 'render';

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'chk_production_jobs_lane' AND conrelid = 'production_jobs'::regclass
    ) THEN
        ALTER TABLE production_jobs
            ADD CONSTRAINT chk_production_jobs_lane
            CHECK (lane IN ('fast', 'render'));
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS idx_production_jobs_lane_claim
    ON production_jobs (status, lane, available_at, priority, created_at);

UPDATE production_jobs
SET lane = 'fast'
WHERE job_type IN (
    'poll_youtube_processing',
    'analytics_sync',
    'regenerate_scene',
    'rebuild_captions',
    'ai_optimize_edit',
    'sync_channel'
) AND lane <> 'fast';
