export type ProductionState =
  | "IDEA_CREATED"
  | "RESEARCHING"
  | "EDITORIAL_EVALUATION"
  | "SCRIPT_DEVELOPMENT"
  | "STORYBOARD_GENERATION"
  | "MEDIA_GENERATION"
  | "AUDIO_PRODUCTION"
  | "VIDEO_EDITING"
  | "QUALITY_ASSURANCE"
  | "AWAITING_PRODUCTION_APPROVAL"
  | "APPROVED_FOR_UPLOAD"
  | "UPLOADED_AS_PRIVATE"
  | "YOUTUBE_PROCESSING"
  | "AWAITING_PUBLICATION_APPROVAL"
  | "PUBLICATION_APPROVED"
  | "PUBLISHED"
  | "CANCELLED"
  | "FAILED"
  | "PAUSED"
  | "BUDGET_EXCEEDED"
  | "AWAITING_OWNER_ACTION";

export interface HealthResponse {
  status: string;
  app_name: string;
  app_env: string;
  database: string;
  ffmpeg_available: boolean;
  ffprobe_available: boolean;
  timestamp: string;
}

export interface OverviewStats {
  total_productions: number;
  completed_videos: number;
  published_shorts: number;
  awaiting_approval: number;
  active_productions: number;
  failed_jobs: number;
  monthly_expenditure_usd: number;
  monthly_budget_usd: number;
  recent_activity: Array<{
    id: string;
    actor: string;
    action: string;
    resource_type: string;
    resource_id: string | null;
    details: Record<string, unknown>;
    created_at: string;
  }>;
}

export interface ChannelProfile {
  id: string;
  owner_user_id: string;
  channel_name: string;
  channel_handle: string | null;
  niche: string;
  target_audience: string;
  editorial_direction: string;
  brand_voice_tone: string;
  visual_style_guide: string;
  brand_colors: Record<string, string>;
  default_voice_profile: Record<string, unknown>;
  default_duration_target_sec: number;
  require_storyboard_approval: boolean;
  default_contains_synthetic_media: boolean;
  default_made_for_kids: boolean;
  youtube_channel_id: string | null;
  youtube_channel_title: string | null;
  created_at: string;
  updated_at: string;
}

export interface ContentIdea {
  id: string;
  channel_id: string;
  title: string;
  topic: string;
  editorial_angle: string | null;
  source_type: string;
  status: string;
  audience_interest_score: number | null;
  originality_score: number | null;
  editorial_verdict: string | null;
  brief: Record<string, unknown>;
  rejection_reason: string | null;
  created_at: string;
}

export interface ResearchSource {
  id: string;
  idea_id: string | null;
  production_id: string | null;
  title: string;
  url: string;
  publisher: string | null;
  source_tier: string;
  summary: string;
  excerpt: string | null;
  accessed_at: string;
  credibility_score: number;
}

export interface FactualClaim {
  id: string;
  claim_text: string;
  verification_status: string;
  supporting_source_ids: string[];
  conflict_notes: string | null;
  confidence: number;
}

export interface Production {
  id: string;
  channel_id: string;
  idea_id: string | null;
  title: string;
  working_topic: string;
  state: ProductionState;
  previous_state: string | null;
  target_duration_sec: number;
  actual_duration_sec: number | null;
  originality_score: number | null;
  originality_breakdown: Record<string, number>;
  editorial_verdict: string | null;
  proposed_youtube_title: string | null;
  proposed_youtube_description: string | null;
  proposed_tags: string[];
  contains_synthetic_media: boolean;
  made_for_kids: boolean;
  sponsorship_disclosure: boolean;
  estimated_cost_usd: number;
  actual_cost_usd: number;
  budget_cap_usd: number | null;
  last_error: string | null;
  paused_reason: string | null;
  final_video_asset_id: string | null;
  thumbnail_asset_id: string | null;
  captions_asset_id: string | null;
  published_youtube_id: string | null;
  published_url: string | null;
  published_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface ScriptVersion {
  id: string;
  production_id: string;
  version_number: number;
  hook: string;
  context: string;
  development: string;
  supporting_facts: string;
  conclusion: string;
  full_narration: string;
  scene_allocations: Array<Record<string, unknown>>;
  on_screen_text: Array<Record<string, unknown>>;
  pronunciation_notes: Record<string, string>;
  estimated_duration_sec: number;
  source_references: string[];
  is_active: boolean;
  created_at: string;
}

export interface ProductionScene {
  id: string;
  storyboard_id: string;
  scene_number: number;
  duration_sec: number;
  narrative_purpose: string;
  visual_description: string;
  generation_prompt: string;
  camera_direction: string;
  lighting: string;
  aspect_ratio: string;
  narration_segment: string;
  on_screen_text: string | null;
  transition: string;
  visual_type: string;
  status: string;
  regen_count: number;
  selected_asset_id: string | null;
  last_error: string | null;
}

export interface Storyboard {
  id: string;
  production_id: string;
  version_number: number;
  creative_treatment: string;
  pacing_notes: string;
  owner_approved: boolean;
  approved_at: string | null;
  scenes: ProductionScene[];
}

export interface QualityReport {
  id: string;
  production_id: string;
  overall_passed: boolean;
  technical_checks: Record<string, unknown>;
  editorial_checks: Record<string, unknown>;
  originality_checks: Record<string, unknown>;
  compliance_checks: Record<string, unknown>;
  synthetic_media_recommended: boolean;
  issues: string[];
  warnings: string[];
  advisory_notice: string;
  created_at: string;
}

export interface BudgetSettings {
  monthly_budget_usd: number;
  max_cost_per_video_usd: number;
  max_generated_video_seconds: number;
  max_regens_per_scene: number;
  max_image_attempts_per_production: number;
  max_narration_cost_usd: number;
  max_worker_execution_seconds: number;
  allow_paid_api_calls: boolean;
  video_generation_enabled: boolean;
  tts_enabled: boolean;
  image_generation_enabled: boolean;
  flow_consumer_credits_balance: number;
  gemini_developer_credits_balance_usd: number;
}
