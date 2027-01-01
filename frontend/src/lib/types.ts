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
  | "SCHEDULED"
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
  default_output_format?: "shorts_9x16" | "longform_16x9";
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
  output_format?: "shorts_9x16" | "longform_16x9";
  format_profile_version?: string;
  format_config_snapshot?: Record<string, any>;
  renderer_metadata?: Record<string, any>;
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
  music_asset_id?: string | null;
  published_youtube_id: string | null;
  published_url: string | null;
  published_at: string | null;
  created_at: string;
  updated_at: string;
  pipeline_progress?: PipelineProgress | null;
}

export interface PipelineProgressStep {
  key: string;
  label: string;
  status: "done" | "active" | "pending";
  est_sec: number;
}

export interface PipelineProgress {
  is_active: boolean;
  percent: number;
  current_step_index: number;
  total_steps: number;
  current_stage_key: string;
  current_stage_label: string;
  next_stage_label: string | null;
  elapsed_sec: number;
  stage_elapsed_sec: number;
  estimated_remaining_sec: number | null;
  estimated_total_sec: number;
  eta_range?: {
    min_sec: number | null;
    max_sec: number | null;
    sample_count: number;
    basis: string;
  };
  eta_label: string;
  scene_progress: { completed: number; total: number } | null;
  computed_at: string;
  steps: PipelineProgressStep[];
}

export interface NicheStyleSource {
  title: string;
  url: string;
  source: string;
  duration?: string;
  snippet?: string;
}

export interface NicheBlueprint {
  niche: string;
  archetype: string;
  detected_category: string;
  style_summary: string;
  target_audience: string;
  editorial_direction: string;
  hook_formula: string;
  reference_style?: string;
  animation_preset?: string;
  palette_colors?: Record<string, string>;
  visual_treatment_notes?: string;
  style_sources?: NicheStyleSource[];
  analysis_source?: string;
  pacing_profile: {
    avg_scene_duration_sec: number;
    target_duration_sec: number;
    cut_style: string;
    xfade_duration_sec: number;
    preferred_transitions: string[];
    preferred_motions: string[];
    zoom_intensity: number;
  };
  voice_profile: {
    provider: string;
    voice_name: string;
    speaking_rate: number;
    pitch: number;
    tone_keywords: string;
  };
  visual_style: {
    visual_style_guide: string;
    color_grade_key?: string;
    color_grade_ffmpeg: string;
    progress_bar_hex: string;
    is_voxel: boolean;
    is_vox?: boolean;
  };
  audio_and_sfx: {
    music_mood_query: string;
    sfx_palette: string;
    music_volume: number;
  };
  caption_style: {
    highlight_color_bgr: string;
    words_per_beat: number;
    uppercase: boolean;
  };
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

export interface VisualAlignment {
  aligned?: boolean;
  match_score?: number;
  reason?: string;
  has_watermark_or_text_clutter?: boolean;
  model_used?: string;
}

export interface ProductionScene {
  id: string;
  storyboard_id?: string;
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
  visual_source_tier?: string;
  asset_type?: string | null;
  asset_provider?: string | null;
  asset_model?: string | null;
  asset_mime_type?: string | null;
  visual_alignment?: VisualAlignment | null;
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
  monthly_spend_usd?: number;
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

export interface InboxCard {
  id: string;
  title: string;
  working_topic: string;
  state: ProductionState | string;
  output_format?: "shorts_9x16" | "longform_16x9";
  paused_reason?: string | null;
  originality_score?: number | null;
  editorial_verdict?: string | null;
  proposed_youtube_title?: string | null;
  estimated_cost_usd: number;
  actual_cost_usd?: number | null;
  actual_duration_sec?: number | null;
  final_video_asset_id?: string | null;
  thumbnail_asset_id?: string | null;
  music_asset_id?: string | null;
  has_storyboard: boolean;
  has_script: boolean;
  last_error?: string | null;
  published_url?: string | null;
  updated_at: string;
  script?: {
    id: string;
    version_number: number;
    hook: string;
    context: string;
    development: string;
    supporting_facts: string;
    conclusion: string;
    full_narration: string;
    estimated_duration_sec: number;
  } | null;
  sources: Array<{
    id: string;
    title: string;
    url: string;
    source_tier: string;
    credibility_score: number;
  }>;
}

export interface SuggestedIdeaItem {
  id: string;
  title: string;
  topic: string;
  editorial_angle?: string | null;
  source_type: string;
  audience_interest_score?: number | null;
}

export interface AutopilotInbox {
  channel: {
    id: string;
    channel_name: string;
    niche: string;
    youtube_channel_title?: string | null;
    default_duration_target_sec: number;
  default_output_format?: "shorts_9x16" | "longform_16x9";
  } | null;
  scripts_to_approve: InboxCard[];
  ready_for_upload: InboxCard[];
  youtube_review: InboxCard[];
  active_pipelines: InboxCard[];
  attention_needed: InboxCard[];
  suggested_ideas: SuggestedIdeaItem[];
}

export interface MusicTrackItem {
  id: string;
  storage_key: string;
  mime_type: string;
  file_size_bytes: number;
  source_type?: string | null;
  license_name?: string | null;
  licensor_name?: string | null;
  commercial_use_allowed?: boolean;
  attribution_required?: boolean;
  attribution_text?: string | null;
  rights?: {
    source_type?: string | null;
    license_name?: string | null;
    licensor_name?: string | null;
    commercial_use_allowed?: boolean;
    attribution_required?: boolean;
    attribution_text?: string | null;
  } | null;
}

export interface PeakSlot {
  datetime_local_input?: string;
  publish_at?: string;
  label: string;
  score: number | string;
  reason: string;
}

export interface CalendarEntry {
  id: string;
  production_id: string;
  title: string;
  youtube_video_id?: string | null;
  youtube_url?: string | null;
  privacy_status: string;
  processing_status: string;
  scheduled_publish_at?: string | null;
  published_at?: string | null;
}

export interface CalendarData {
  scheduled: CalendarEntry[];
  private_ready: CalendarEntry[];
  published: CalendarEntry[];
  recommended_peak_slots: PeakSlot[];
  dna_summary?: string | null;
}

export interface AnalyticsVideoRow {
  production_id: string;
  title: string;
  state: ProductionState | string;
  originality_score: number | null;
  cost_usd: number;
  views: number;
  likes: number;
  comments: number;
  avg_view_percentage: number | null;
  youtube_url: string | null;
}

export interface AlgorithmProfileResponse {
  dna: {
    has_channel_history: boolean;
    published_count: number;
    winning_duration_bucket: string;
    recommended_target_duration_sec: number;
    winning_hook_style: string;
    ideal_title_length_chars: number;
    top_viewer_countries: Array<{
      country: string;
      views: number;
      avg_view_percentage: number;
    }>;
    posting_style_tone: string;
    top_videos: Array<Record<string, unknown>>;
    hour_performance: Record<string, number>;
    summary: string;
  };
  peak_slots: PeakSlot[];
}
