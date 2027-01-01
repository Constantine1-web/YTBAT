-- YouTube Automation Studio - Migration 0011: Asset Foreign-Key Deletion Semantics (Epic 1B)
-- NOTE: This migration REPLACES foreign-key ON DELETE actions (NOT purely additive):
--   - final_video_asset_id: ON DELETE SET NULL -> ON DELETE RESTRICT
--   - thumbnail_asset_id:   ON DELETE SET NULL -> ON DELETE RESTRICT
--   - music_asset_id:       ON DELETE SET NULL -> ON DELETE RESTRICT (3 shared live tracks verified)
--   - captions_asset_id:    remains ON DELETE SET NULL (regenerable from script + narration)
--   - production_scenes.selected_asset_id (fk_scene_selected_asset): already exists in SQL from 0001
-- Preflight verified 0 orphans across all 6 pointer columns before creating this migration.
-- Uses NOT VALID + VALIDATE CONSTRAINT to minimize table locks.

DO $$
BEGIN
    -- 1. final_video_asset_id -> ON DELETE RESTRICT
    IF EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'public.productions'::regclass
          AND conname = 'fk_productions_final_video_asset'
          AND pg_get_constraintdef(oid) LIKE '%SET NULL%'
    ) THEN
        ALTER TABLE public.productions DROP CONSTRAINT IF EXISTS fk_productions_final_video_asset_v2;
        ALTER TABLE public.productions
            ADD CONSTRAINT fk_productions_final_video_asset_v2
            FOREIGN KEY (final_video_asset_id) REFERENCES public.media_assets(id) ON DELETE RESTRICT NOT VALID;
        ALTER TABLE public.productions VALIDATE CONSTRAINT fk_productions_final_video_asset_v2;
        ALTER TABLE public.productions DROP CONSTRAINT fk_productions_final_video_asset;
        ALTER TABLE public.productions RENAME CONSTRAINT fk_productions_final_video_asset_v2 TO fk_productions_final_video_asset;
    END IF;

    -- 2. thumbnail_asset_id -> ON DELETE RESTRICT
    IF EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'public.productions'::regclass
          AND conname = 'fk_productions_thumbnail_asset'
          AND pg_get_constraintdef(oid) LIKE '%SET NULL%'
    ) THEN
        ALTER TABLE public.productions DROP CONSTRAINT IF EXISTS fk_productions_thumbnail_asset_v2;
        ALTER TABLE public.productions
            ADD CONSTRAINT fk_productions_thumbnail_asset_v2
            FOREIGN KEY (thumbnail_asset_id) REFERENCES public.media_assets(id) ON DELETE RESTRICT NOT VALID;
        ALTER TABLE public.productions VALIDATE CONSTRAINT fk_productions_thumbnail_asset_v2;
        ALTER TABLE public.productions DROP CONSTRAINT fk_productions_thumbnail_asset;
        ALTER TABLE public.productions RENAME CONSTRAINT fk_productions_thumbnail_asset_v2 TO fk_productions_thumbnail_asset;
    END IF;

    -- 3. music_asset_id -> ON DELETE RESTRICT
    IF EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'public.productions'::regclass
          AND conname = 'productions_music_asset_id_fkey'
          AND pg_get_constraintdef(oid) LIKE '%SET NULL%'
    ) THEN
        ALTER TABLE public.productions DROP CONSTRAINT IF EXISTS productions_music_asset_id_fkey_v2;
        ALTER TABLE public.productions
            ADD CONSTRAINT productions_music_asset_id_fkey_v2
            FOREIGN KEY (music_asset_id) REFERENCES public.media_assets(id) ON DELETE RESTRICT NOT VALID;
        ALTER TABLE public.productions VALIDATE CONSTRAINT productions_music_asset_id_fkey_v2;
        ALTER TABLE public.productions DROP CONSTRAINT productions_music_asset_id_fkey;
        ALTER TABLE public.productions RENAME CONSTRAINT productions_music_asset_id_fkey_v2 TO productions_music_asset_id_fkey;
    END IF;
END $$;
