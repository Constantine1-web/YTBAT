-- YouTube Automation Studio - Initial PostgreSQL / Supabase Schema
-- Compatible with Supabase PostgreSQL 15/16+ and local PostgreSQL 16+

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- Utility trigger function for automatic updated_at maintenance
CREATE OR REPLACE FUNCTION set_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- 1. Channel Profiles (single configurable channel per owner)
CREATE TABLE IF NOT EXISTS channel_profiles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_user_id UUID NOT NULL,
    channel_name TEXT NOT NULL,
    channel_handle TEXT,
    niche TEXT NOT NULL,
    target_audience TEXT NOT NULL,
    editorial_direction TEXT NOT NULL,
    brand_voice_tone TEXT NOT NULL DEFAULT 'clear, authoritative, engaging',
    visual_style_guide TEXT NOT NULL DEFAULT '',
    brand_colors JSONB NOT NULL DEFAULT '{"primary": "#0F172A", "accent": "#EF4444", "text": "#F8FAFC"}'::jsonb,
    default_voice_profile JSONB NOT NULL DEFAULT '{"provider": "google_cloud_tts", "voice_name": "en-US-Neural2-J", "speaking_rate": 1.02, "pitch": 0.0}'::jsonb,
    default_duration_target_sec INTEGER NOT NULL DEFAULT 55 CHECK (default_duration_target_sec BETWEEN 15 AND 180),
    require_storyboard_approval BOOLEAN NOT NULL DEFAULT TRUE,
    default_contains_synthetic_media BOOLEAN NOT NULL DEFAULT TRUE,
    default_made_for_kids BOOLEAN NOT NULL DEFAULT FALSE,
    youtube_channel_id TEXT,
    youtube_channel_title TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_channel_profiles_owner UNIQUE (owner_user_id)
);

-- 2. Content Ideas
CREATE TABLE IF NOT EXISTS content_ideas (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_user_id UUID NOT NULL,
    channel_id UUID NOT NULL REFERENCES channel_profiles(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    topic TEXT NOT NULL,
    editorial_angle TEXT,
    source_type TEXT NOT NULL DEFAULT 'manual' CHECK (source_type IN ('manual', 'ai_suggested', 'analytics_feedback')),
    status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'researching', 'evaluated', 'approved', 'rejected', 'in_production', 'archived')),
    audience_interest_score NUMERIC(5,2),
    originality_score NUMERIC(5,2),
    editorial_verdict TEXT CHECK (editorial_verdict IN ('approved', 'requires_improvement', 'rejected')),
    brief JSONB NOT NULL DEFAULT '{}'::jsonb,
    rejection_reason TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 3. Research Sources
CREATE TABLE IF NOT EXISTS research_sources (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_user_id UUID NOT NULL,
    idea_id UUID REFERENCES content_ideas(id) ON DELETE CASCADE,
    production_id UUID,
    title TEXT NOT NULL,
    url TEXT NOT NULL,
    publisher TEXT,
    source_tier TEXT NOT NULL DEFAULT 'secondary' CHECK (source_tier IN ('primary', 'authoritative', 'secondary', 'unverified')),
    summary TEXT NOT NULL DEFAULT '',
    excerpt TEXT,
    accessed_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    credibility_score NUMERIC(5,2) NOT NULL DEFAULT 0.0,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 4. Factual Claims
CREATE TABLE IF NOT EXISTS factual_claims (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_user_id UUID NOT NULL,
    idea_id UUID REFERENCES content_ideas(id) ON DELETE CASCADE,
    production_id UUID,
    claim_text TEXT NOT NULL,
    verification_status TEXT NOT NULL DEFAULT 'unverified' CHECK (verification_status IN ('verified', 'disputed', 'speculation', 'unverified')),
    supporting_source_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
    conflict_notes TEXT,
    confidence NUMERIC(5,2) NOT NULL DEFAULT 0.0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 5. Productions (Central Production State Machine Record)
CREATE TABLE IF NOT EXISTS productions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_user_id UUID NOT NULL,
    channel_id UUID NOT NULL REFERENCES channel_profiles(id) ON DELETE CASCADE,
    idea_id UUID REFERENCES content_ideas(id) ON DELETE SET NULL,
    title TEXT NOT NULL,
    working_topic TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'IDEA_CREATED' CHECK (state IN (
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
        'PUBLISHED',
        'CANCELLED',
        'FAILED',
        'PAUSED',
        'BUDGET_EXCEEDED',
        'AWAITING_OWNER_ACTION'
    )),
    previous_state TEXT,
    target_duration_sec INTEGER NOT NULL DEFAULT 55 CHECK (target_duration_target_check IS NULL OR TRUE),
    actual_duration_sec NUMERIC(7,2),
    originality_score NUMERIC(5,2),
    originality_breakdown JSONB NOT NULL DEFAULT '{}'::jsonb,
    editorial_verdict TEXT CHECK (editorial_verdict IN ('approved', 'requires_improvement', 'rejected')),
    proposed_youtube_title TEXT,
    proposed_youtube_description TEXT,
    proposed_tags JSONB NOT NULL DEFAULT '[]'::jsonb,
    contains_synthetic_media BOOLEAN NOT NULL DEFAULT TRUE,
    made_for_kids BOOLEAN NOT NULL DEFAULT FALSE,
    sponsorship_disclosure BOOLEAN NOT NULL DEFAULT FALSE,
    estimated_cost_usd NUMERIC(10,4) NOT NULL DEFAULT 0.0000,
    actual_cost_usd NUMERIC(10,4) NOT NULL DEFAULT 0.0000,
    budget_cap_usd NUMERIC(10,4),
    last_error TEXT,
    paused_reason TEXT,
    final_video_asset_id UUID,
    thumbnail_asset_id UUID,
    captions_asset_id UUID,
    published_youtube_id TEXT,
    published_url TEXT,
    published_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_target_duration_range CHECK (target_duration_sec BETWEEN 15 AND 180)
);

-- Link research_sources and factual_claims to productions cleanly
ALTER TABLE research_sources
    DROP CONSTRAINT IF EXISTS fk_research_sources_production,
    ADD CONSTRAINT fk_research_sources_production FOREIGN KEY (production_id) REFERENCES productions(id) ON DELETE CASCADE;

ALTER TABLE factual_claims
    DROP CONSTRAINT IF EXISTS fk_factual_claims_production,
    ADD CONSTRAINT fk_factual_claims_production FOREIGN KEY (production_id) REFERENCES productions(id) ON DELETE CASCADE;

-- 6. Script Versions
CREATE TABLE IF NOT EXISTS script_versions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_user_id UUID NOT NULL,
    production_id UUID NOT NULL REFERENCES productions(id) ON DELETE CASCADE,
    version_number INTEGER NOT NULL CHECK (version_number >= 1),
    hook TEXT NOT NULL,
    context TEXT NOT NULL,
    development TEXT NOT NULL,
    supporting_facts TEXT NOT NULL,
    conclusion TEXT NOT NULL,
    full_narration TEXT NOT NULL,
    scene_allocations JSONB NOT NULL DEFAULT '[]'::jsonb,
    on_screen_text JSONB NOT NULL DEFAULT '[]'::jsonb,
    pronunciation_notes JSONB NOT NULL DEFAULT '{}'::jsonb,
    estimated_duration_sec NUMERIC(6,2) NOT NULL DEFAULT 50.0,
    source_references JSONB NOT NULL DEFAULT '[]'::jsonb,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_by TEXT NOT NULL DEFAULT 'scriptwriter',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_script_version_num UNIQUE (production_id, version_number)
);

-- 7. Storyboards
CREATE TABLE IF NOT EXISTS storyboards (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_user_id UUID NOT NULL,
    production_id UUID NOT NULL REFERENCES productions(id) ON DELETE CASCADE,
    script_version_id UUID REFERENCES script_versions(id) ON DELETE SET NULL,
    version_number INTEGER NOT NULL DEFAULT 1,
    creative_treatment TEXT NOT NULL DEFAULT '',
    pacing_notes TEXT NOT NULL DEFAULT '',
    owner_approved BOOLEAN NOT NULL DEFAULT FALSE,
    approved_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_storyboard_version UNIQUE (production_id, version_number)
);

-- 8. Production Scenes
CREATE TABLE IF NOT EXISTS production_scenes (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_user_id UUID NOT NULL,
    production_id UUID NOT NULL REFERENCES productions(id) ON DELETE CASCADE,
    storyboard_id UUID NOT NULL REFERENCES storyboards(id) ON DELETE CASCADE,
    scene_number INTEGER NOT NULL CHECK (scene_number >= 1),
    duration_sec NUMERIC(6,2) NOT NULL CHECK (duration_sec > 0),
    narrative_purpose TEXT NOT NULL,
    visual_description TEXT NOT NULL,
    generation_prompt TEXT NOT NULL,
    camera_direction TEXT NOT NULL DEFAULT 'static',
    lighting TEXT NOT NULL DEFAULT 'natural',
    aspect_ratio TEXT NOT NULL DEFAULT '9:16',
    narration_segment TEXT NOT NULL,
    on_screen_text TEXT,
    transition TEXT NOT NULL DEFAULT 'cut',
    visual_type TEXT NOT NULL CHECK (visual_type IN (
        'ai_video',
        'ai_image',
        'licensed_stock',
        'animated_map',
        'motion_graphic',
        'data_viz',
        'historical_illustration'
    )),
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'generating', 'ready', 'failed', 'skipped')),
    regen_count INTEGER NOT NULL DEFAULT 0,
    selected_asset_id UUID,
    last_error TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_scene_number_per_storyboard UNIQUE (storyboard_id, scene_number)
);

-- 9. Asset Rights (Mandatory licensing / provenance record)
CREATE TABLE IF NOT EXISTS asset_rights (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_user_id UUID NOT NULL,
    source_type TEXT NOT NULL CHECK (source_type IN (
        'ai_generated',
        'youtube_audio_library',
        'channel_owned',
        'explicitly_licensed',
        'pixabay_licensed',
        'public_domain'
    )),
    licensor_name TEXT,
    license_name TEXT NOT NULL,
    license_url TEXT,
    attribution_required BOOLEAN NOT NULL DEFAULT FALSE,
    attribution_text TEXT,
    commercial_use_allowed BOOLEAN NOT NULL DEFAULT TRUE,
    verified_by_owner BOOLEAN NOT NULL DEFAULT FALSE,
    notes TEXT,
    evidence_metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 10. Media Assets (metadata + object storage URI only; no binary blobs in Postgres)
CREATE TABLE IF NOT EXISTS media_assets (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_user_id UUID NOT NULL,
    production_id UUID REFERENCES productions(id) ON DELETE CASCADE,
    scene_id UUID REFERENCES production_scenes(id) ON DELETE SET NULL,
    rights_id UUID NOT NULL REFERENCES asset_rights(id) ON DELETE RESTRICT,
    asset_type TEXT NOT NULL CHECK (asset_type IN (
        'scene_video',
        'scene_image',
        'stock_video',
        'narration_audio',
        'music_track',
        'sfx',
        'mixed_audio',
        'captions_srt',
        'captions_ass',
        'final_video',
        'thumbnail'
    )),
    storage_backend TEXT NOT NULL DEFAULT 'local' CHECK (storage_backend IN ('local', 'r2')),
    storage_key TEXT NOT NULL,
    mime_type TEXT NOT NULL,
    file_size_bytes BIGINT NOT NULL DEFAULT 0,
    duration_sec NUMERIC(8,3),
    width INTEGER,
    height INTEGER,
    fps NUMERIC(6,2),
    codec_video TEXT,
    codec_audio TEXT,
    sha256 TEXT,
    prompt TEXT,
    provider TEXT,
    model TEXT,
    is_intermediate BOOLEAN NOT NULL DEFAULT TRUE,
    expires_at TIMESTAMPTZ,
    ffprobe_metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE production_scenes
    DROP CONSTRAINT IF EXISTS fk_scene_selected_asset,
    ADD CONSTRAINT fk_scene_selected_asset FOREIGN KEY (selected_asset_id) REFERENCES media_assets(id) ON DELETE SET NULL;

-- 11. Generation Jobs (External AI provider async jobs)
CREATE TABLE IF NOT EXISTS generation_jobs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_user_id UUID NOT NULL,
    production_id UUID NOT NULL REFERENCES productions(id) ON DELETE CASCADE,
    scene_id UUID REFERENCES production_scenes(id) ON DELETE SET NULL,
    job_kind TEXT NOT NULL CHECK (job_kind IN ('video', 'image', 'voice', 'llm', 'transcription')),
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    external_operation_id TEXT,
    request_payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'submitted', 'polling', 'completed', 'failed', 'cancelled')),
    attempt_count INTEGER NOT NULL DEFAULT 0,
    estimated_cost_usd NUMERIC(10,4) NOT NULL DEFAULT 0.0000,
    actual_cost_usd NUMERIC(10,4),
    output_asset_id UUID REFERENCES media_assets(id) ON DELETE SET NULL,
    error_message TEXT,
    submitted_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 12. Production Jobs (PostgreSQL-backed Job Queue with Leases & Heartbeats)
CREATE TABLE IF NOT EXISTS production_jobs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_user_id UUID NOT NULL,
    production_id UUID REFERENCES productions(id) ON DELETE CASCADE,
    job_type TEXT NOT NULL,
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'active', 'completed', 'failed', 'cancelled')),
    priority INTEGER NOT NULL DEFAULT 100,
    attempt_count INTEGER NOT NULL DEFAULT 0,
    max_attempts INTEGER NOT NULL DEFAULT 3,
    available_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    locked_by TEXT,
    lease_expires_at TIMESTAMPTZ,
    heartbeat_at TIMESTAMPTZ,
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    last_error TEXT,
    idempotency_key TEXT UNIQUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 13. Agent Runs (Bounded AI worker execution telemetry)
CREATE TABLE IF NOT EXISTS agent_runs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_user_id UUID NOT NULL,
    production_id UUID REFERENCES productions(id) ON DELETE CASCADE,
    idea_id UUID REFERENCES content_ideas(id) ON DELETE CASCADE,
    worker_name TEXT NOT NULL,
    stage TEXT NOT NULL,
    provider TEXT,
    model TEXT,
    status TEXT NOT NULL DEFAULT 'running' CHECK (status IN ('running', 'completed', 'failed', 'cancelled')),
    input_summary JSONB NOT NULL DEFAULT '{}'::jsonb,
    output_summary JSONB NOT NULL DEFAULT '{}'::jsonb,
    logs JSONB NOT NULL DEFAULT '[]'::jsonb,
    duration_ms INTEGER,
    error_message TEXT,
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at TIMESTAMPTZ
);

-- 14. Quality Reports (Technical, Editorial, Originality & Compliance QA)
CREATE TABLE IF NOT EXISTS quality_reports (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_user_id UUID NOT NULL,
    production_id UUID NOT NULL REFERENCES productions(id) ON DELETE CASCADE,
    overall_passed BOOLEAN NOT NULL DEFAULT FALSE,
    technical_checks JSONB NOT NULL DEFAULT '{}'::jsonb,
    editorial_checks JSONB NOT NULL DEFAULT '{}'::jsonb,
    originality_checks JSONB NOT NULL DEFAULT '{}'::jsonb,
    compliance_checks JSONB NOT NULL DEFAULT '{}'::jsonb,
    synthetic_media_recommended BOOLEAN NOT NULL DEFAULT TRUE,
    issues JSONB NOT NULL DEFAULT '[]'::jsonb,
    warnings JSONB NOT NULL DEFAULT '[]'::jsonb,
    advisory_notice TEXT NOT NULL DEFAULT 'Automated QA is advisory only and does not replace mandatory human owner review.',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 15. Approval Events (Mandatory Owner Decisions for Stage 1 & Stage 2)
CREATE TABLE IF NOT EXISTS approval_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_user_id UUID NOT NULL,
    production_id UUID NOT NULL REFERENCES productions(id) ON DELETE CASCADE,
    stage TEXT NOT NULL CHECK (stage IN ('storyboard', 'production', 'publication')),
    decision TEXT NOT NULL CHECK (decision IN ('approved', 'revision_requested', 'rejected')),
    notes TEXT,
    reviewed_snapshot JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 16. YouTube Uploads (Idempotent Upload & Processing Tracker)
CREATE TABLE IF NOT EXISTS youtube_uploads (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_user_id UUID NOT NULL,
    production_id UUID NOT NULL REFERENCES productions(id) ON DELETE CASCADE,
    production_approval_id UUID NOT NULL REFERENCES approval_events(id) ON DELETE RESTRICT,
    publication_approval_id UUID REFERENCES approval_events(id) ON DELETE RESTRICT,
    idempotency_key TEXT NOT NULL UNIQUE,
    youtube_video_id TEXT UNIQUE,
    privacy_status TEXT NOT NULL DEFAULT 'private' CHECK (privacy_status IN ('private', 'unlisted', 'public')),
    processing_status TEXT NOT NULL DEFAULT 'pending' CHECK (processing_status IN ('pending', 'uploading', 'processing', 'succeeded', 'failed', 'terminated')),
    contains_synthetic_media BOOLEAN NOT NULL DEFAULT TRUE,
    made_for_kids BOOLEAN NOT NULL DEFAULT FALSE,
    submitted_title TEXT NOT NULL,
    submitted_description TEXT NOT NULL,
    submitted_tags JSONB NOT NULL DEFAULT '[]'::jsonb,
    thumbnail_uploaded BOOLEAN NOT NULL DEFAULT FALSE,
    youtube_url TEXT,
    upload_response JSONB NOT NULL DEFAULT '{}'::jsonb,
    processing_response JSONB NOT NULL DEFAULT '{}'::jsonb,
    last_error TEXT,
    uploaded_at TIMESTAMPTZ,
    published_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 17. Usage Ledger (Cost Management & Credit-Bucket Accounting)
CREATE TABLE IF NOT EXISTS usage_ledger (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_user_id UUID NOT NULL,
    production_id UUID REFERENCES productions(id) ON DELETE SET NULL,
    generation_job_id UUID REFERENCES generation_jobs(id) ON DELETE SET NULL,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    operation_type TEXT NOT NULL,
    credit_bucket TEXT NOT NULL CHECK (credit_bucket IN (
        'flow_consumer_credits',
        'gemini_developer_credits',
        'paid_api',
        'free_tier',
        'cloud_infra'
    )),
    usage_units NUMERIC(14,4) NOT NULL DEFAULT 0,
    unit_type TEXT NOT NULL,
    estimated_cost_usd NUMERIC(10,6) NOT NULL DEFAULT 0,
    actual_cost_usd NUMERIC(10,6),
    is_estimated BOOLEAN NOT NULL DEFAULT TRUE,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 18. Audit Logs (Security, State Transitions & Gate Enforcement)
CREATE TABLE IF NOT EXISTS audit_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_user_id UUID NOT NULL,
    actor TEXT NOT NULL DEFAULT 'owner',
    action TEXT NOT NULL,
    resource_type TEXT NOT NULL,
    resource_id TEXT,
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Supporting Tables: Configurable Provider Pricing, Budget Settings, Encrypted OAuth Credentials, Video Analytics
CREATE TABLE IF NOT EXISTS provider_pricing (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    operation_type TEXT NOT NULL,
    unit_type TEXT NOT NULL,
    unit_price_usd NUMERIC(12,8) NOT NULL DEFAULT 0,
    free_monthly_units NUMERIC(14,2) NOT NULL DEFAULT 0,
    is_estimated BOOLEAN NOT NULL DEFAULT TRUE,
    source_url TEXT,
    last_verified_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_provider_model_op UNIQUE (provider, model, operation_type)
);

CREATE TABLE IF NOT EXISTS budget_settings (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_user_id UUID NOT NULL UNIQUE,
    monthly_budget_usd NUMERIC(10,2) NOT NULL DEFAULT 10.00,
    max_cost_per_video_usd NUMERIC(10,2) NOT NULL DEFAULT 2.00,
    max_generated_video_seconds INTEGER NOT NULL DEFAULT 60,
    max_regens_per_scene INTEGER NOT NULL DEFAULT 2,
    max_image_attempts_per_production INTEGER NOT NULL DEFAULT 12,
    max_narration_cost_usd NUMERIC(10,2) NOT NULL DEFAULT 0.50,
    max_worker_execution_seconds INTEGER NOT NULL DEFAULT 600,
    allow_paid_api_calls BOOLEAN NOT NULL DEFAULT FALSE,
    video_generation_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    tts_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    image_generation_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    flow_consumer_credits_balance NUMERIC(10,2) NOT NULL DEFAULT 0,
    gemini_developer_credits_balance_usd NUMERIC(10,2) NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS oauth_credentials (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_user_id UUID NOT NULL,
    provider TEXT NOT NULL DEFAULT 'youtube',
    encrypted_refresh_token TEXT NOT NULL,
    encrypted_access_token TEXT,
    scopes JSONB NOT NULL DEFAULT '[]'::jsonb,
    expires_at TIMESTAMPTZ,
    channel_id TEXT,
    channel_title TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_oauth_owner_provider UNIQUE (owner_user_id, provider)
);

CREATE TABLE IF NOT EXISTS video_analytics_snapshots (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_user_id UUID NOT NULL,
    production_id UUID NOT NULL REFERENCES productions(id) ON DELETE CASCADE,
    youtube_video_id TEXT NOT NULL,
    views BIGINT NOT NULL DEFAULT 0,
    likes BIGINT NOT NULL DEFAULT 0,
    comments BIGINT NOT NULL DEFAULT 0,
    avg_view_duration_sec NUMERIC(8,2),
    avg_view_percentage NUMERIC(5,2),
    captured_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Updated-at triggers
DO $$
DECLARE
    tbl TEXT;
BEGIN
    FOREACH tbl IN ARRAY ARRAY[
        'channel_profiles', 'content_ideas', 'productions', 'storyboards',
        'production_scenes', 'generation_jobs', 'production_jobs',
        'youtube_uploads', 'provider_pricing', 'budget_settings', 'oauth_credentials'
    ]
    LOOP
        EXECUTE format('DROP TRIGGER IF EXISTS trg_%I_updated_at ON %I;', tbl, tbl);
        EXECUTE format(
            'CREATE TRIGGER trg_%I_updated_at BEFORE UPDATE ON %I FOR EACH ROW EXECUTE FUNCTION set_updated_at();',
            tbl, tbl
        );
    END LOOP;
END $$;
