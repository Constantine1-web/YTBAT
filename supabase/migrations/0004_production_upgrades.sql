-- YouTube Automation Studio - Migration 0004: Production Upgrades
-- Adds:
--   1. productions.music_asset_id linking reusable library tracks onto each production
--      so pre-upload policy/Content-ID/CC-BY checks and review UI always inspect them.
--   2. youtube_uploads.scheduled_publish_at for Stage 2 scheduled YouTube Shorts slots.
--   3. 'SCHEDULED' production lifecycle state for approved future publishAt slots.

ALTER TABLE productions
    ADD COLUMN IF NOT EXISTS music_asset_id UUID REFERENCES media_assets(id) ON DELETE SET NULL;

CREATE INDEX IF NOT EXISTS idx_productions_music_asset
    ON productions(music_asset_id) WHERE music_asset_id IS NOT NULL;

ALTER TABLE youtube_uploads
    ADD COLUMN IF NOT EXISTS scheduled_publish_at TIMESTAMPTZ;

DO $$
DECLARE
    cname TEXT;
BEGIN
    SELECT conname INTO cname
    FROM pg_constraint
    WHERE conrelid = 'productions'::regclass
      AND contype = 'c'
      AND pg_get_constraintdef(oid) LIKE '%IDEA_CREATED%';

    IF cname IS NOT NULL THEN
        EXECUTE format('ALTER TABLE productions DROP CONSTRAINT %I', cname);
    END IF;

    ALTER TABLE productions ADD CONSTRAINT chk_productions_state CHECK (state IN (
        'IDEA_CREATED',
        'RESEARCHING',
        'EDITORIAL_EVALUATION',
        'SCRIPT_DEVELOPMENT',
        'STORYBOARD_GENERATION',
        'MEDIA_GENERATION',
        'AUDIO_PRODUCTION',
        'VIDEO_EDITING',
        'QUALITY_ASSURANCE',
        'AWAITING_PRODUCTION_APPROVAL',
        'APPROVED_FOR_UPLOAD',
        'UPLOADED_AS_PRIVATE',
        'YOUTUBE_PROCESSING',
        'AWAITING_PUBLICATION_APPROVAL',
        'PUBLICATION_APPROVED',
        'SCHEDULED',
        'PUBLISHED',
        'CANCELLED',
        'FAILED',
        'PAUSED',
        'BUDGET_EXCEEDED',
        'AWAITING_OWNER_ACTION'
    ));
END $$;
