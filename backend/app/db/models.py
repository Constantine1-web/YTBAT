"""SQLAlchemy ORM models for all 18+ tables in YouTube Automation Studio."""

from datetime import datetime, timezone
from decimal import Decimal
import uuid

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ChannelProfile(Base):
    __tablename__ = "channel_profiles"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    owner_user_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False, unique=True)
    channel_name: Mapped[str] = mapped_column(Text, nullable=False)
    channel_handle: Mapped[str | None] = mapped_column(Text)
    niche: Mapped[str] = mapped_column(Text, nullable=False)
    target_audience: Mapped[str] = mapped_column(Text, nullable=False)
    editorial_direction: Mapped[str] = mapped_column(Text, nullable=False)
    brand_voice_tone: Mapped[str] = mapped_column(Text, nullable=False, default="clear, authoritative, engaging")
    visual_style_guide: Mapped[str] = mapped_column(Text, nullable=False, default="")
    brand_colors: Mapped[dict] = mapped_column(
        JSON, nullable=False, default=lambda: {"primary": "#0F172A", "accent": "#EF4444", "text": "#F8FAFC"}
    )
    default_voice_profile: Mapped[dict] = mapped_column(
        JSON,
        nullable=False,
        default=lambda: {
            "provider": "kokoro_tts",
            "voice_name": "am_michael",
            "speaking_rate": 1.0,
            "pitch": 0.0,
        },
    )
    default_duration_target_sec: Mapped[int] = mapped_column(Integer, nullable=False, default=55)
    default_output_format: Mapped[str] = mapped_column(String(32), nullable=False, default="shorts_9x16")
    require_storyboard_approval: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    default_contains_synthetic_media: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    default_made_for_kids: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    youtube_channel_id: Mapped[str | None] = mapped_column(Text)
    youtube_channel_title: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)


class ContentIdea(Base):
    __tablename__ = "content_ideas"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    owner_user_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    channel_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("channel_profiles.id", ondelete="CASCADE"), nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    topic: Mapped[str] = mapped_column(Text, nullable=False)
    editorial_angle: Mapped[str | None] = mapped_column(Text)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False, default="manual")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="draft")
    audience_interest_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    originality_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    editorial_verdict: Mapped[str | None] = mapped_column(String(32))
    brief: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    rejection_reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)


class ResearchSource(Base):
    __tablename__ = "research_sources"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    owner_user_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    idea_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("content_ideas.id", ondelete="CASCADE"))
    production_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("productions.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(Text, nullable=False)
    url: Mapped[str] = mapped_column(Text, nullable=False)
    publisher: Mapped[str | None] = mapped_column(Text)
    source_tier: Mapped[str] = mapped_column(String(32), nullable=False, default="secondary")
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    excerpt: Mapped[str | None] = mapped_column(Text)
    accessed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    credibility_score: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=Decimal("0.0"))
    metadata_json: Mapped[dict] = mapped_column("metadata", JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class FactualClaim(Base):
    __tablename__ = "factual_claims"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    owner_user_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    idea_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("content_ideas.id", ondelete="CASCADE"))
    production_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("productions.id", ondelete="CASCADE"))
    claim_text: Mapped[str] = mapped_column(Text, nullable=False)
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default="unverified")
    supporting_source_ids: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    conflict_notes: Mapped[str | None] = mapped_column(Text)
    confidence: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=Decimal("0.0"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class Production(Base):
    __tablename__ = "productions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    owner_user_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    channel_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("channel_profiles.id", ondelete="CASCADE"), nullable=False)
    idea_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("content_ideas.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(Text, nullable=False)
    working_topic: Mapped[str] = mapped_column(Text, nullable=False)
    state: Mapped[str] = mapped_column(String(48), nullable=False, default="IDEA_CREATED")
    previous_state: Mapped[str | None] = mapped_column(String(48))
    target_duration_sec: Mapped[int] = mapped_column(Integer, nullable=False, default=55)
    output_format: Mapped[str] = mapped_column(String(32), nullable=False, default="shorts_9x16")
    format_profile_version: Mapped[str] = mapped_column(String(32), nullable=False, default="1.0.0")
    format_config_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    renderer_metadata: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    actual_duration_sec: Mapped[Decimal | None] = mapped_column(Numeric(7, 2))
    originality_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    originality_breakdown: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    editorial_verdict: Mapped[str | None] = mapped_column(String(32))
    proposed_youtube_title: Mapped[str | None] = mapped_column(Text)
    proposed_youtube_description: Mapped[str | None] = mapped_column(Text)
    proposed_tags: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    contains_synthetic_media: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    made_for_kids: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    sponsorship_disclosure: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    estimated_cost_usd: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False, default=Decimal("0.0000"))
    actual_cost_usd: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False, default=Decimal("0.0000"))
    budget_cap_usd: Mapped[Decimal | None] = mapped_column(Numeric(10, 4))
    last_error: Mapped[str | None] = mapped_column(Text)
    paused_reason: Mapped[str | None] = mapped_column(Text)
    final_video_asset_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("media_assets.id", ondelete="RESTRICT", use_alter=True, name="fk_productions_final_video_asset"),
    )
    thumbnail_asset_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("media_assets.id", ondelete="RESTRICT", use_alter=True, name="fk_productions_thumbnail_asset"),
    )
    captions_asset_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("media_assets.id", ondelete="SET NULL", use_alter=True, name="fk_productions_captions_asset"),
    )
    music_asset_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("media_assets.id", ondelete="RESTRICT", use_alter=True, name="productions_music_asset_id_fkey"),
    )
    published_youtube_id: Mapped[str | None] = mapped_column(Text)
    published_url: Mapped[str | None] = mapped_column(Text)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    __table_args__ = (
        CheckConstraint("target_duration_sec BETWEEN 15 AND 7200", name="chk_target_duration_range"),
        CheckConstraint("output_format IN ('shorts_9x16', 'longform_16x9')", name="chk_productions_output_format"),
        CheckConstraint("format_profile_version <> ''", name="chk_productions_format_version_nonempty"),
        Index("idx_productions_owner_state", "owner_user_id", "state", "created_at"),
    )


class ScriptVersion(Base):
    __tablename__ = "script_versions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    owner_user_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    production_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("productions.id", ondelete="CASCADE"), nullable=False)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    hook: Mapped[str] = mapped_column(Text, nullable=False)
    context: Mapped[str] = mapped_column(Text, nullable=False)
    development: Mapped[str] = mapped_column(Text, nullable=False)
    supporting_facts: Mapped[str] = mapped_column(Text, nullable=False)
    conclusion: Mapped[str] = mapped_column(Text, nullable=False)
    full_narration: Mapped[str] = mapped_column(Text, nullable=False)
    scene_allocations: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    on_screen_text: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    pronunciation_notes: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    estimated_duration_sec: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False, default=Decimal("50.0"))
    source_references: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_by: Mapped[str] = mapped_column(Text, nullable=False, default="scriptwriter")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    __table_args__ = (UniqueConstraint("production_id", "version_number", name="uq_script_version_num"),)


class Storyboard(Base):
    __tablename__ = "storyboards"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    owner_user_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    production_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("productions.id", ondelete="CASCADE"), nullable=False)
    script_version_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("script_versions.id", ondelete="SET NULL"))
    version_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    creative_treatment: Mapped[str] = mapped_column(Text, nullable=False, default="")
    pacing_notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    owner_approved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    __table_args__ = (UniqueConstraint("production_id", "version_number", name="uq_storyboard_version"),)


class ProductionScene(Base):
    __tablename__ = "production_scenes"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    owner_user_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    production_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("productions.id", ondelete="CASCADE"), nullable=False)
    storyboard_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("storyboards.id", ondelete="CASCADE"), nullable=False)
    scene_number: Mapped[int] = mapped_column(Integer, nullable=False)
    duration_sec: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)
    narrative_purpose: Mapped[str] = mapped_column(Text, nullable=False)
    visual_description: Mapped[str] = mapped_column(Text, nullable=False)
    generation_prompt: Mapped[str] = mapped_column(Text, nullable=False)
    camera_direction: Mapped[str] = mapped_column(Text, nullable=False, default="static")
    lighting: Mapped[str] = mapped_column(Text, nullable=False, default="natural")
    aspect_ratio: Mapped[str] = mapped_column(String(16), nullable=False, default="9:16")
    narration_segment: Mapped[str] = mapped_column(Text, nullable=False)
    on_screen_text: Mapped[str | None] = mapped_column(Text)
    transition: Mapped[str] = mapped_column(String(32), nullable=False, default="cut")
    visual_type: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    regen_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    selected_asset_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("media_assets.id", ondelete="SET NULL", use_alter=True, name="fk_scene_selected_asset"),
    )
    last_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    __table_args__ = (UniqueConstraint("storyboard_id", "scene_number", name="uq_scene_number_per_storyboard"),)


class AssetRights(Base):
    __tablename__ = "asset_rights"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    owner_user_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    source_type: Mapped[str] = mapped_column(String(48), nullable=False)
    licensor_name: Mapped[str | None] = mapped_column(Text)
    license_name: Mapped[str] = mapped_column(Text, nullable=False)
    license_url: Mapped[str | None] = mapped_column(Text)
    attribution_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    attribution_text: Mapped[str | None] = mapped_column(Text)
    commercial_use_allowed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    verified_by_owner: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    notes: Mapped[str | None] = mapped_column(Text)
    evidence_metadata: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class MediaAsset(Base):
    __tablename__ = "media_assets"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    owner_user_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    production_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("productions.id", ondelete="CASCADE"))
    scene_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("production_scenes.id", ondelete="SET NULL"))
    rights_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("asset_rights.id", ondelete="RESTRICT"), nullable=False)
    asset_type: Mapped[str] = mapped_column(String(32), nullable=False)
    storage_backend: Mapped[str] = mapped_column(String(16), nullable=False, default="local")
    storage_key: Mapped[str] = mapped_column(Text, nullable=False)
    mime_type: Mapped[str] = mapped_column(String(128), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    duration_sec: Mapped[Decimal | None] = mapped_column(Numeric(8, 3))
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)
    fps: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    codec_video: Mapped[str | None] = mapped_column(String(64))
    codec_audio: Mapped[str | None] = mapped_column(String(64))
    sha256: Mapped[str | None] = mapped_column(String(64))
    prompt: Mapped[str | None] = mapped_column(Text)
    provider: Mapped[str | None] = mapped_column(String(64))
    model: Mapped[str | None] = mapped_column(String(128))
    is_intermediate: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    pinned: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    superseded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ffprobe_metadata: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class GenerationJob(Base):
    __tablename__ = "generation_jobs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    owner_user_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    production_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("productions.id", ondelete="CASCADE"), nullable=False)
    scene_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("production_scenes.id", ondelete="SET NULL"))
    job_kind: Mapped[str] = mapped_column(String(24), nullable=False)
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    model: Mapped[str] = mapped_column(String(128), nullable=False)
    external_operation_id: Mapped[str | None] = mapped_column(Text)
    request_payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    estimated_cost_usd: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False, default=Decimal("0.0000"))
    actual_cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(10, 4))
    output_asset_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("media_assets.id", ondelete="SET NULL"))
    error_message: Mapped[str | None] = mapped_column(Text)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)


class ProductionJob(Base):
    __tablename__ = "production_jobs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    owner_user_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    production_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("productions.id", ondelete="CASCADE"))
    job_type: Mapped[str] = mapped_column(String(64), nullable=False)
    lane: Mapped[str] = mapped_column(String(16), nullable=False, default="render")
    payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=100)
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    locked_by: Mapped[str | None] = mapped_column(Text)
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    idempotency_key: Mapped[str | None] = mapped_column(Text, unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    __table_args__ = (
        CheckConstraint("lane IN ('fast', 'render')", name="chk_production_jobs_lane"),
        Index("idx_production_jobs_claim", "status", "available_at", "priority", "created_at"),
        Index("idx_production_jobs_lane_claim", "status", "lane", "available_at", "priority", "created_at"),
    )


class AgentRun(Base):
    __tablename__ = "agent_runs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    owner_user_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    production_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("productions.id", ondelete="CASCADE"))
    idea_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("content_ideas.id", ondelete="CASCADE"))
    worker_name: Mapped[str] = mapped_column(String(64), nullable=False)
    stage: Mapped[str] = mapped_column(String(64), nullable=False)
    provider: Mapped[str | None] = mapped_column(String(64))
    model: Mapped[str | None] = mapped_column(String(128))
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="running")
    input_summary: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    output_summary: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    logs: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    error_message: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class QualityReport(Base):
    __tablename__ = "quality_reports"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    owner_user_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    production_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("productions.id", ondelete="CASCADE"), nullable=False)
    overall_passed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    technical_checks: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    editorial_checks: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    originality_checks: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    compliance_checks: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    synthetic_media_recommended: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    issues: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    warnings: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    advisory_notice: Mapped[str] = mapped_column(
        Text, nullable=False, default="Automated QA is advisory only and does not replace mandatory human owner review."
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class ApprovalEvent(Base):
    __tablename__ = "approval_events"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    owner_user_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    production_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("productions.id", ondelete="CASCADE"), nullable=False)
    stage: Mapped[str] = mapped_column(String(24), nullable=False)
    decision: Mapped[str] = mapped_column(String(32), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    reviewed_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class YouTubeUpload(Base):
    __tablename__ = "youtube_uploads"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    owner_user_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    production_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("productions.id", ondelete="CASCADE"), nullable=False)
    production_approval_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("approval_events.id", ondelete="RESTRICT"), nullable=False)
    publication_approval_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("approval_events.id", ondelete="RESTRICT"))
    idempotency_key: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    youtube_video_id: Mapped[str | None] = mapped_column(Text, unique=True)
    privacy_status: Mapped[str] = mapped_column(String(24), nullable=False, default="private")
    processing_status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    contains_synthetic_media: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    made_for_kids: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    submitted_title: Mapped[str] = mapped_column(Text, nullable=False)
    submitted_description: Mapped[str] = mapped_column(Text, nullable=False)
    submitted_tags: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    thumbnail_uploaded: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    youtube_url: Mapped[str | None] = mapped_column(Text)
    upload_response: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    processing_response: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    last_error: Mapped[str | None] = mapped_column(Text)
    uploaded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    scheduled_publish_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)


class UsageLedger(Base):
    __tablename__ = "usage_ledger"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    owner_user_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    production_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("productions.id", ondelete="SET NULL"))
    generation_job_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("generation_jobs.id", ondelete="SET NULL"))
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    model: Mapped[str] = mapped_column(String(128), nullable=False)
    operation_type: Mapped[str] = mapped_column(String(64), nullable=False)
    credit_bucket: Mapped[str] = mapped_column(String(32), nullable=False)
    usage_units: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False, default=Decimal("0"))
    unit_type: Mapped[str] = mapped_column(String(32), nullable=False)
    estimated_cost_usd: Mapped[Decimal] = mapped_column(Numeric(10, 6), nullable=False, default=Decimal("0"))
    actual_cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(10, 6))
    is_estimated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    metadata_json: Mapped[dict] = mapped_column("metadata", JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    owner_user_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    actor: Mapped[str] = mapped_column(String(64), nullable=False, default="owner")
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(64), nullable=False)
    resource_id: Mapped[str | None] = mapped_column(Text)
    details: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class ProviderPricing(Base):
    __tablename__ = "provider_pricing"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    model: Mapped[str] = mapped_column(String(128), nullable=False)
    operation_type: Mapped[str] = mapped_column(String(64), nullable=False)
    unit_type: Mapped[str] = mapped_column(String(32), nullable=False)
    unit_price_usd: Mapped[Decimal] = mapped_column(Numeric(12, 8), nullable=False, default=Decimal("0"))
    free_monthly_units: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0"))
    is_estimated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    source_url: Mapped[str | None] = mapped_column(Text)
    last_verified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    effective_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    effective_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    billing_tier: Mapped[str] = mapped_column(String(32), nullable=False, default="paid_api")
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    __table_args__ = (
        UniqueConstraint("provider", "model", "operation_type", name="uq_provider_model_op"),
        CheckConstraint(
            "billing_tier IN ('free_tier', 'local_free', 'paid_api', 'developer_credits')",
            name="chk_provider_pricing_billing_tier",
        ),
    )


class UsageReservation(Base):
    __tablename__ = "usage_reservations"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    idempotency_key: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    owner_user_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    production_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("productions.id", ondelete="SET NULL"))
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    model: Mapped[str] = mapped_column(String(128), nullable=False)
    operation_type: Mapped[str] = mapped_column(String(64), nullable=False)
    credit_bucket: Mapped[str] = mapped_column(String(32), nullable=False)
    expected_units: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False, default=Decimal("0"))
    unit_type: Mapped[str] = mapped_column(String(32), nullable=False)
    reserved_usd: Mapped[Decimal] = mapped_column(Numeric(10, 6), nullable=False, default=Decimal("0"))
    actual_cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(10, 6))
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="held")
    release_reason: Mapped[str | None] = mapped_column(Text)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    settled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    __table_args__ = (
        CheckConstraint("reserved_usd >= 0", name="usage_reservations_reserved_usd_check"),
        CheckConstraint("status IN ('held', 'settled', 'released', 'expired')", name="usage_reservations_status_check"),
        Index("idx_usage_reservations_owner_status", "owner_user_id", "status", "expires_at"),
    )


class ApiRateLimit(Base):
    __tablename__ = "api_rate_limits"

    bucket_key: Mapped[str] = mapped_column(Text, primary_key=True)
    window_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    hit_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    __table_args__ = (
        CheckConstraint("hit_count >= 1", name="api_rate_limits_hit_count_check"),
        Index("idx_api_rate_limits_expires", "expires_at"),
    )


class RenderSlotLease(Base):
    __tablename__ = "render_slot_leases"

    host_key: Mapped[str] = mapped_column(String(128), primary_key=True)
    slot_index: Mapped[int] = mapped_column(Integer, primary_key=True)
    fencing_token: Mapped[int] = mapped_column(BigInteger, nullable=False, default=1)
    worker_id: Mapped[str] = mapped_column(String(128), nullable=False)
    production_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("productions.id", ondelete="SET NULL"))
    lease_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    heartbeat_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    __table_args__ = (
        CheckConstraint("slot_index >= 0", name="render_slot_leases_slot_index_check"),
        CheckConstraint("fencing_token >= 1", name="render_slot_leases_fencing_token_check"),
    )


class RenderCheckpoint(Base):
    __tablename__ = "render_checkpoints"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    owner_user_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    production_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("productions.id", ondelete="CASCADE"), nullable=False)
    scene_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("production_scenes.id", ondelete="CASCADE"))
    stage: Mapped[str] = mapped_column(String(48), nullable=False)
    input_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    asset_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("media_assets.id", ondelete="SET NULL"))
    format_profile_version: Mapped[str] = mapped_column(String(32), nullable=False, default="1.0.0")
    fencing_token: Mapped[int | None] = mapped_column(BigInteger)
    metadata_json: Mapped[dict] = mapped_column("metadata", JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    __table_args__ = (
        UniqueConstraint("production_id", "stage", "input_hash", name="uq_render_checkpoint_dag_key"),
        CheckConstraint("stage IN ('scene_norm', 'clean_master', 'final_video')", name="render_checkpoints_stage_check"),
        Index("idx_render_checkpoints_prod_stage", "production_id", "stage"),
    )


class BudgetSettings(Base):
    __tablename__ = "budget_settings"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    owner_user_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False, unique=True)
    monthly_budget_usd: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=Decimal("10.00"))
    max_cost_per_video_usd: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=Decimal("2.00"))
    max_generated_video_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=60)
    max_regens_per_scene: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    max_image_attempts_per_production: Mapped[int] = mapped_column(Integer, nullable=False, default=12)
    max_narration_cost_usd: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=Decimal("0.50"))
    max_worker_execution_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=600)
    allow_paid_api_calls: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    video_generation_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    tts_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    image_generation_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    flow_consumer_credits_balance: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=Decimal("0"))
    gemini_developer_credits_balance_usd: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=Decimal("0"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)


class OAuthCredential(Base):
    __tablename__ = "oauth_credentials"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    owner_user_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    provider: Mapped[str] = mapped_column(String(32), nullable=False, default="youtube")
    encrypted_refresh_token: Mapped[str] = mapped_column(Text, nullable=False)
    encrypted_access_token: Mapped[str | None] = mapped_column(Text)
    scopes: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    channel_id: Mapped[str | None] = mapped_column(Text)
    channel_title: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    __table_args__ = (UniqueConstraint("owner_user_id", "provider", name="uq_oauth_owner_provider"),)


class VideoAnalyticsSnapshot(Base):
    __tablename__ = "video_analytics_snapshots"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    owner_user_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    production_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("productions.id", ondelete="CASCADE"), nullable=False)
    youtube_video_id: Mapped[str] = mapped_column(Text, nullable=False)
    views: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    likes: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    comments: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    avg_view_duration_sec: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))
    avg_view_percentage: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class LLMModelCooldown(Base):
    __tablename__ = "llm_model_cooldowns"

    key_fingerprint: Mapped[str] = mapped_column(String(32), primary_key=True)
    model_name: Mapped[str] = mapped_column(String(128), primary_key=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="rate_limited")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    __table_args__ = (Index("idx_llm_model_cooldowns_expires", "expires_at"),)


class AutopilotSchedule(Base):
    __tablename__ = "autopilot_schedules"

    owner_user_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    target_script_buffer: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    cooldown_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=180)
    max_pitches_per_day: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    auto_sync_scheduled_publishes: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    auto_cleanup_intermediates: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    use_mock: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)
