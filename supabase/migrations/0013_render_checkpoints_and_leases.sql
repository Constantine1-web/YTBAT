-- YouTube Automation Studio - Migration 0013: Render Checkpoints, Slot Leases & Clean-Master Retention (EPIC 3)
-- Scope:
--   1. NOTE: REPLACES media_assets_asset_type_check (NOT purely additive) to include 'scene_normalized_clip'.
--      Uses NOT VALID + VALIDATE CONSTRAINT swap to minimize locks.
--   2. Additive retention columns on public.media_assets: pinned, superseded_at.
--   3. New host-level concurrency table public.render_slot_leases with monotonic fencing_token.
--   4. New DAG cache table public.render_checkpoints keyed by (production_id, stage, input_hash).

-- 1. Replace media_assets_asset_type_check to allow 'scene_normalized_clip'
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'public.media_assets'::regclass
          AND conname = 'media_assets_asset_type_check'
          AND pg_get_constraintdef(oid) LIKE '%scene_normalized_clip%'
    ) THEN
        ALTER TABLE public.media_assets DROP CONSTRAINT IF EXISTS media_assets_asset_type_check_v3;
        ALTER TABLE public.media_assets
            ADD CONSTRAINT media_assets_asset_type_check_v3
            CHECK (asset_type IN (
                'scene_video',
                'scene_image',
                'scene_normalized_clip',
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
        ALTER TABLE public.media_assets VALIDATE CONSTRAINT media_assets_asset_type_check_v3;
        ALTER TABLE public.media_assets DROP CONSTRAINT IF EXISTS media_assets_asset_type_check;
        ALTER TABLE public.media_assets RENAME CONSTRAINT media_assets_asset_type_check_v3 TO media_assets_asset_type_check;
    END IF;
END $$;

-- 2. Retention fields on media_assets (Decision B: 30d post-publish / 7d superseded grace unless pinned)
ALTER TABLE public.media_assets
    ADD COLUMN IF NOT EXISTS pinned BOOLEAN NOT NULL DEFAULT FALSE;

ALTER TABLE public.media_assets
    ADD COLUMN IF NOT EXISTS superseded_at TIMESTAMPTZ;

CREATE INDEX IF NOT EXISTS idx_media_assets_clean_master_retention
    ON public.media_assets (asset_type, pinned, superseded_at)
    WHERE asset_type = 'clean_master';

-- 3. Durable host-level render slot leases with monotonic fencing token (Decision E: MAX_RENDER_CONCURRENCY=1)
CREATE TABLE IF NOT EXISTS public.render_slot_leases (
    host_key VARCHAR(128) NOT NULL,
    slot_index INTEGER NOT NULL CHECK (slot_index >= 0),
    fencing_token BIGINT NOT NULL DEFAULT 1 CHECK (fencing_token >= 1),
    worker_id VARCHAR(128) NOT NULL,
    production_id UUID REFERENCES public.productions(id) ON DELETE SET NULL,
    lease_expires_at TIMESTAMPTZ NOT NULL,
    heartbeat_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (host_key, slot_index)
);

-- Backend/worker-only table (RLS enabled, deny-all to JWT clients)
ALTER TABLE public.render_slot_leases ENABLE ROW LEVEL SECURITY;

-- 4. Incremental DAG render checkpoints (reusable scene_normalized_clip, clean_master, final_video)
CREATE TABLE IF NOT EXISTS public.render_checkpoints (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_user_id UUID NOT NULL,
    production_id UUID NOT NULL REFERENCES public.productions(id) ON DELETE CASCADE,
    scene_id UUID REFERENCES public.production_scenes(id) ON DELETE CASCADE,
    stage VARCHAR(48) NOT NULL CHECK (stage IN ('scene_norm', 'clean_master', 'final_video')),
    input_hash VARCHAR(64) NOT NULL,
    asset_id UUID REFERENCES public.media_assets(id) ON DELETE SET NULL,
    format_profile_version VARCHAR(32) NOT NULL DEFAULT '1.0.0',
    fencing_token BIGINT,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_render_checkpoint_dag_key UNIQUE (production_id, stage, input_hash)
);

CREATE INDEX IF NOT EXISTS idx_render_checkpoints_prod_stage
    ON public.render_checkpoints (production_id, stage);

ALTER TABLE public.render_checkpoints ENABLE ROW LEVEL SECURITY;

DO $$
BEGIN
    IF to_regprocedure('auth.uid()') IS NOT NULL THEN
        DROP POLICY IF EXISTS owner_isolation_policy ON public.render_checkpoints;
        CREATE POLICY owner_isolation_policy ON public.render_checkpoints
            USING (owner_user_id = auth.uid())
            WITH CHECK (owner_user_id = auth.uid());
    END IF;
END $$;
