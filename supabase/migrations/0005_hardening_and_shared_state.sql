-- YouTube Automation Studio - Migration 0005: Hardening & Shared Runtime State
-- Backward-compatible, idempotent hardening changes:
--   1. Align provider_pricing RLS flag with live Supabase.
--   2. Safely null any orphan production asset pointers and add ON DELETE SET NULL FKs.
--   3. Align channel_profiles.default_voice_profile default to kokoro_tts / am_michael.
--   4. Add llm_model_cooldowns for cross-process cooldown sync (backend <-> worker).
--   5. Add autopilot_schedules table (owner-isolated RLS) replacing AuditLog config lookups.

-- 1. Ensure provider_pricing has RLS enabled (service/backend direct connection reads/writes it)
ALTER TABLE provider_pricing ENABLE ROW LEVEL SECURITY;

-- 2. Null any orphan references before attaching FKs safely
UPDATE productions p
SET final_video_asset_id = NULL
WHERE final_video_asset_id IS NOT NULL
  AND NOT EXISTS (SELECT 1 FROM media_assets m WHERE m.id = p.final_video_asset_id);

UPDATE productions p
SET thumbnail_asset_id = NULL
WHERE thumbnail_asset_id IS NOT NULL
  AND NOT EXISTS (SELECT 1 FROM media_assets m WHERE m.id = p.thumbnail_asset_id);

UPDATE productions p
SET captions_asset_id = NULL
WHERE captions_asset_id IS NOT NULL
  AND NOT EXISTS (SELECT 1 FROM media_assets m WHERE m.id = p.captions_asset_id);

UPDATE productions p
SET music_asset_id = NULL
WHERE music_asset_id IS NOT NULL
  AND NOT EXISTS (SELECT 1 FROM media_assets m WHERE m.id = p.music_asset_id);

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'fk_productions_final_video_asset' AND conrelid = 'productions'::regclass
    ) THEN
        ALTER TABLE productions
            ADD CONSTRAINT fk_productions_final_video_asset
            FOREIGN KEY (final_video_asset_id) REFERENCES media_assets(id) ON DELETE SET NULL;
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'fk_productions_thumbnail_asset' AND conrelid = 'productions'::regclass
    ) THEN
        ALTER TABLE productions
            ADD CONSTRAINT fk_productions_thumbnail_asset
            FOREIGN KEY (thumbnail_asset_id) REFERENCES media_assets(id) ON DELETE SET NULL;
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'fk_productions_captions_asset' AND conrelid = 'productions'::regclass
    ) THEN
        ALTER TABLE productions
            ADD CONSTRAINT fk_productions_captions_asset
            FOREIGN KEY (captions_asset_id) REFERENCES media_assets(id) ON DELETE SET NULL;
    END IF;
END $$;

-- 3. Align channel_profiles default voice profile to $0 Kokoro-82M studio neural voice
ALTER TABLE channel_profiles
    ALTER COLUMN default_voice_profile
    SET DEFAULT '{"provider": "kokoro_tts", "voice_name": "am_michael", "speaking_rate": 1.0, "pitch": 0.0}'::jsonb;

-- 4. Cross-process LLM cooldown state shared between ytbat-backend and ytbat-worker
CREATE TABLE IF NOT EXISTS llm_model_cooldowns (
    key_fingerprint VARCHAR(32) NOT NULL,
    model_name VARCHAR(128) NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    reason TEXT NOT NULL DEFAULT 'rate_limited',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (key_fingerprint, model_name)
);

CREATE INDEX IF NOT EXISTS idx_llm_model_cooldowns_expires
    ON llm_model_cooldowns (expires_at);

ALTER TABLE llm_model_cooldowns ENABLE ROW LEVEL SECURITY;

-- 5. Dedicated owner-scoped autopilot schedules table
CREATE TABLE IF NOT EXISTS autopilot_schedules (
    owner_user_id UUID PRIMARY KEY,
    enabled BOOLEAN NOT NULL DEFAULT false,
    target_script_buffer INTEGER NOT NULL DEFAULT 2 CHECK (target_script_buffer BETWEEN 0 AND 6),
    cooldown_minutes INTEGER NOT NULL DEFAULT 180 CHECK (cooldown_minutes BETWEEN 1 AND 1440),
    max_pitches_per_day INTEGER NOT NULL DEFAULT 3 CHECK (max_pitches_per_day BETWEEN 1 AND 10),
    auto_sync_scheduled_publishes BOOLEAN NOT NULL DEFAULT true,
    auto_cleanup_intermediates BOOLEAN NOT NULL DEFAULT true,
    use_mock BOOLEAN NOT NULL DEFAULT false,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

ALTER TABLE autopilot_schedules ENABLE ROW LEVEL SECURITY;

DO $$
BEGIN
    IF to_regprocedure('auth.uid()') IS NOT NULL THEN
        DROP POLICY IF EXISTS owner_isolation_policy ON autopilot_schedules;
        CREATE POLICY owner_isolation_policy ON autopilot_schedules
            USING (owner_user_id = auth.uid())
            WITH CHECK (owner_user_id = auth.uid());
    END IF;
END $$;
