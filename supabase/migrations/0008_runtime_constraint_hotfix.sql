-- YouTube Automation Studio - Migration 0008: Runtime Constraint Hotfix
-- Scope (strictly minimal — resolves two verified live runtime incompatibilities):
--   1. Allow 'clean_master' in media_assets_asset_type_check so full FFmpeg renders
--      can persist cached pre-caption masters without PostgreSQL CheckViolation.
--      ('scene_normalized_clip' is intentionally deferred to 0013.)
--   2. Expand channel_profiles_default_duration_target_sec_check from 15..180 to 15..1800
--      matching approved Long-Form v1 max duration (application validates per format).
-- Note: Constraint replacement takes brief locks; uses NOT VALID + VALIDATE CONSTRAINT
-- to minimize lock duration while preserving all existing rows.

-- 1. Replace media_assets_asset_type_check cleanly
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'public.media_assets'::regclass
          AND conname = 'media_assets_asset_type_check'
          AND pg_get_constraintdef(oid) LIKE '%clean_master%'
    ) THEN
        ALTER TABLE public.media_assets
            DROP CONSTRAINT IF EXISTS media_assets_asset_type_check_v2;

        ALTER TABLE public.media_assets
            ADD CONSTRAINT media_assets_asset_type_check_v2
            CHECK (asset_type IN (
                'scene_video',
                'scene_image',
                'stock_video',
                'narration_audio',
                'music_track',
                'sfx',
                'mixed_audio',
                'captions_srt',
                'captions_ass',
                'clean_master',
                'final_video',
                'thumbnail'
            )) NOT VALID;

        ALTER TABLE public.media_assets
            VALIDATE CONSTRAINT media_assets_asset_type_check_v2;

        ALTER TABLE public.media_assets
            DROP CONSTRAINT IF EXISTS media_assets_asset_type_check;

        ALTER TABLE public.media_assets
            RENAME CONSTRAINT media_assets_asset_type_check_v2 TO media_assets_asset_type_check;
    END IF;
END $$;

-- 2. Replace channel_profiles_default_duration_target_sec_check cleanly (15..1800)
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'public.channel_profiles'::regclass
          AND conname = 'channel_profiles_default_duration_target_sec_check'
          AND pg_get_constraintdef(oid) LIKE '%1800%'
    ) THEN
        ALTER TABLE public.channel_profiles
            DROP CONSTRAINT IF EXISTS channel_profiles_default_duration_target_sec_check_v2;

        ALTER TABLE public.channel_profiles
            ADD CONSTRAINT channel_profiles_default_duration_target_sec_check_v2
            CHECK (default_duration_target_sec BETWEEN 15 AND 1800) NOT VALID;

        ALTER TABLE public.channel_profiles
            VALIDATE CONSTRAINT channel_profiles_default_duration_target_sec_check_v2;

        ALTER TABLE public.channel_profiles
            DROP CONSTRAINT IF EXISTS channel_profiles_default_duration_target_sec_check;

        ALTER TABLE public.channel_profiles
            RENAME CONSTRAINT channel_profiles_default_duration_target_sec_check_v2
            TO channel_profiles_default_duration_target_sec_check;
    END IF;
END $$;
