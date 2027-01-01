-- YouTube Automation Studio - Migration 0006: Multi-Format Output Profile Foundation
-- Adds backward-compatible output_format support ('shorts_9x16' and 'longform_16x9')
-- so both Shorts and Long-Form share the single production engine, workers, and queue.

ALTER TABLE channel_profiles
    ADD COLUMN IF NOT EXISTS default_output_format VARCHAR(32) NOT NULL DEFAULT 'shorts_9x16';

ALTER TABLE productions
    ADD COLUMN IF NOT EXISTS output_format VARCHAR(32) NOT NULL DEFAULT 'shorts_9x16';

DO $$
DECLARE
    cname TEXT;
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'chk_channel_default_output_format' AND conrelid = 'channel_profiles'::regclass
    ) THEN
        ALTER TABLE channel_profiles
            ADD CONSTRAINT chk_channel_default_output_format
            CHECK (default_output_format IN ('shorts_9x16', 'longform_16x9'));
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'chk_productions_output_format' AND conrelid = 'productions'::regclass
    ) THEN
        ALTER TABLE productions
            ADD CONSTRAINT chk_productions_output_format
            CHECK (output_format IN ('shorts_9x16', 'longform_16x9'));
    END IF;

    SELECT conname INTO cname
    FROM pg_constraint
    WHERE conrelid = 'productions'::regclass
      AND contype = 'c'
      AND conname = 'chk_target_duration_range';

    IF cname IS NOT NULL THEN
        ALTER TABLE productions DROP CONSTRAINT chk_target_duration_range;
    END IF;

    ALTER TABLE productions
        ADD CONSTRAINT chk_target_duration_range
        CHECK (target_duration_sec BETWEEN 15 AND 1200);
END $$;
