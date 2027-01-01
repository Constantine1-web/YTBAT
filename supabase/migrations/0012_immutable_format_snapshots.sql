-- YouTube Automation Studio - Migration 0012: Immutable Format Snapshots & Long-Form v1 Envelope (EPIC 2)
-- Scope:
--   1. Additive columns on public.productions:
--      - format_profile_version (default '1.0.0')
--      - format_config_snapshot (immutable frozen FormatProfile snapshot captured at creation)
--      - renderer_metadata      (separate mutable per-render metadata written by EditingWorker)
--   2. Backfill existing productions with canonical v1.0.0 snapshots (preserves historical reproducibility).
--   3. NOTE: REPLACES chk_target_duration_range (NOT purely additive):
--      15..1200 -> 15..7200 headroom envelope (Decision D: app enforces 15..180 Shorts, 180..1800 Long-Form v1).
--      Uses NOT VALID + VALIDATE CONSTRAINT swap to minimize table locks.

ALTER TABLE public.productions
    ADD COLUMN IF NOT EXISTS format_profile_version VARCHAR(32) NOT NULL DEFAULT '1.0.0';

ALTER TABLE public.productions
    ADD COLUMN IF NOT EXISTS format_config_snapshot JSONB NOT NULL DEFAULT '{}'::jsonb;

ALTER TABLE public.productions
    ADD COLUMN IF NOT EXISTS renderer_metadata JSONB NOT NULL DEFAULT '{}'::jsonb;

-- Backfill existing productions without overwriting any already-populated snapshot
UPDATE public.productions
SET
    format_profile_version = '1.0.0',
    format_config_snapshot = CASE
        WHEN output_format = 'longform_16x9' THEN jsonb_build_object(
            'profile_version', '1.0.0',
            'format_id', 'longform_16x9',
            'label', 'Long-Form Video (16:9)',
            'aspect_ratio', '16:9',
            'width', 1920,
            'height', 1080,
            'fps', 30,
            'min_duration_sec', 180,
            'max_duration_sec', 1800,
            'default_duration_sec', 300,
            'min_scenes', 12,
            'max_scenes', 90,
            'words_per_sec', 2.45,
            'ass_font_size', 50,
            'ass_margin_v', 68,
            'ass_margin_lr', 140,
            'caption_max_words', 7,
            'caption_max_chars', 46,
            'safe_left', 160,
            'safe_right', 1760,
            'safe_top', 140,
            'safe_bottom', 880,
            'callout_y', 64,
            'callout_x', 260,
            'callout_width', 1400,
            'callout_height', 82,
            'callout_font_size', 36,
            'script_structure', 'chaptered_three_act'
        )
        ELSE jsonb_build_object(
            'profile_version', '1.0.0',
            'format_id', 'shorts_9x16',
            'label', 'YouTube Short (9:16)',
            'aspect_ratio', '9:16',
            'width', 1080,
            'height', 1920,
            'fps', 30,
            'min_duration_sec', 15,
            'max_duration_sec', 180,
            'default_duration_sec', 55,
            'min_scenes', 4,
            'max_scenes', 16,
            'words_per_sec', 2.5,
            'ass_font_size', 72,
            'ass_margin_v', 340,
            'ass_margin_lr', 120,
            'caption_max_words', 3,
            'caption_max_chars', 24,
            'safe_left', 90,
            'safe_right', 990,
            'safe_top', 390,
            'safe_bottom', 1420,
            'callout_y', 245,
            'callout_x', 90,
            'callout_width', 900,
            'callout_height', 92,
            'callout_font_size', 38,
            'script_structure', 'short_hook_loop'
        )
    END
WHERE format_config_snapshot = '{}'::jsonb;

DO $$
BEGIN
    -- 1. Expand chk_target_duration_range to 15..7200 headroom envelope
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'public.productions'::regclass
          AND conname = 'chk_target_duration_range'
          AND pg_get_constraintdef(oid) LIKE '%7200%'
    ) THEN
        ALTER TABLE public.productions DROP CONSTRAINT IF EXISTS chk_target_duration_range_v2;
        ALTER TABLE public.productions
            ADD CONSTRAINT chk_target_duration_range_v2
            CHECK (target_duration_sec BETWEEN 15 AND 7200) NOT VALID;
        ALTER TABLE public.productions VALIDATE CONSTRAINT chk_target_duration_range_v2;
        ALTER TABLE public.productions DROP CONSTRAINT IF EXISTS chk_target_duration_range;
        ALTER TABLE public.productions RENAME CONSTRAINT chk_target_duration_range_v2 TO chk_target_duration_range;
    END IF;

    -- 2. Non-empty format_profile_version
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'public.productions'::regclass
          AND conname = 'chk_productions_format_version_nonempty'
    ) THEN
        ALTER TABLE public.productions
            ADD CONSTRAINT chk_productions_format_version_nonempty
            CHECK (format_profile_version <> '') NOT VALID;
        ALTER TABLE public.productions VALIDATE CONSTRAINT chk_productions_format_version_nonempty;
    END IF;

    -- 3. JSON object guards on snapshot and renderer_metadata
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'public.productions'::regclass
          AND conname = 'chk_productions_format_snapshot_obj'
    ) THEN
        ALTER TABLE public.productions
            ADD CONSTRAINT chk_productions_format_snapshot_obj
            CHECK (jsonb_typeof(format_config_snapshot) = 'object') NOT VALID;
        ALTER TABLE public.productions VALIDATE CONSTRAINT chk_productions_format_snapshot_obj;
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'public.productions'::regclass
          AND conname = 'chk_productions_renderer_metadata_obj'
    ) THEN
        ALTER TABLE public.productions
            ADD CONSTRAINT chk_productions_renderer_metadata_obj
            CHECK (jsonb_typeof(renderer_metadata) = 'object') NOT VALID;
        ALTER TABLE public.productions VALIDATE CONSTRAINT chk_productions_renderer_metadata_obj;
    END IF;
END $$;
