-- YouTube Automation Studio - Row Level Security & Performance Indexes

-- Indexes for queue claiming, cost aggregation, and production lookups
CREATE INDEX IF NOT EXISTS idx_production_jobs_claim
    ON production_jobs (status, available_at, priority, created_at);

CREATE INDEX IF NOT EXISTS idx_production_jobs_lease
    ON production_jobs (status, lease_expires_at)
    WHERE status = 'active';

CREATE INDEX IF NOT EXISTS idx_productions_owner_state
    ON productions (owner_user_id, state, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_content_ideas_owner_status
    ON content_ideas (owner_user_id, status, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_usage_ledger_monthly
    ON usage_ledger (owner_user_id, created_at DESC, provider, model);

CREATE INDEX IF NOT EXISTS idx_usage_ledger_production
    ON usage_ledger (production_id);

CREATE INDEX IF NOT EXISTS idx_media_assets_production
    ON media_assets (production_id, asset_type);

CREATE INDEX IF NOT EXISTS idx_approval_events_production
    ON approval_events (production_id, stage, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_audit_logs_owner_created
    ON audit_logs (owner_user_id, created_at DESC);

-- Enable Row Level Security across all owner-scoped tables
DO $$
DECLARE
    tbl TEXT;
BEGIN
    FOREACH tbl IN ARRAY ARRAY[
        'channel_profiles', 'content_ideas', 'research_sources', 'factual_claims',
        'productions', 'script_versions', 'storyboards', 'production_scenes',
        'asset_rights', 'media_assets', 'generation_jobs', 'production_jobs',
        'agent_runs', 'quality_reports', 'approval_events', 'youtube_uploads',
        'usage_ledger', 'audit_logs', 'budget_settings', 'oauth_credentials',
        'video_analytics_snapshots'
    ]
    LOOP
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY;', tbl);
        IF to_regprocedure('auth.uid()') IS NOT NULL THEN
            EXECUTE format('DROP POLICY IF EXISTS owner_isolation_policy ON %I;', tbl);
            EXECUTE format(
                'CREATE POLICY owner_isolation_policy ON %I USING (owner_user_id = auth.uid()) WITH CHECK (owner_user_id = auth.uid());',
                tbl
            );
        END IF;
    END LOOP;
END $$;
