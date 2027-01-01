"""Productions, Storyboard, Script, Scene Regeneration, and Caption Editing API routes."""

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.auth import AuthenticatedOwner, get_current_owner
from app.core.state_machine import ProductionState, validate_transition
from app.db.models import (
    AgentRun,
    ApprovalEvent,
    AssetRights,
    AuditLog,
    ChannelProfile,
    ContentIdea,
    FactualClaim,
    MediaAsset,
    Production,
    ProductionScene,
    QualityReport,
    ResearchSource,
    ScriptVersion,
    Storyboard,
    YouTubeUpload,
)
from app.db.session import get_db
from app.queue.postgres_queue import PostgresJobQueue
from app.workers.audio_worker import AudioWorker
from app.workers.caption_worker import CaptionWorker, parse_captions_to_segments
from app.workers.progress import compute_pipeline_progress
from app.workers.scriptwriter import join_spoken_script_sections

router = APIRouter(prefix="/productions", tags=["productions"])


def _aware_dt(dt: datetime | None) -> datetime:
    if dt is None:
        return datetime.min.replace(tzinfo=timezone.utc)
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


class ProductionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    channel_id: UUID
    idea_id: UUID | None
    title: str
    working_topic: str
    state: str
    previous_state: str | None
    target_duration_sec: int
    output_format: str = "shorts_9x16"
    format_profile_version: str = "1.0.0"
    format_config_snapshot: dict[str, Any] = Field(default_factory=dict)
    renderer_metadata: dict[str, Any] = Field(default_factory=dict)
    actual_duration_sec: float | None
    originality_score: float | None
    originality_breakdown: dict[str, Any]
    editorial_verdict: str | None
    proposed_youtube_title: str | None
    proposed_youtube_description: str | None
    proposed_tags: list[str]
    contains_synthetic_media: bool
    made_for_kids: bool
    sponsorship_disclosure: bool
    estimated_cost_usd: float
    actual_cost_usd: float
    budget_cap_usd: float | None
    last_error: str | None
    paused_reason: str | None
    final_video_asset_id: UUID | None
    thumbnail_asset_id: UUID | None
    captions_asset_id: UUID | None
    music_asset_id: UUID | None = None
    published_youtube_id: str | None
    published_url: str | None
    published_at: datetime | None
    created_at: datetime
    updated_at: datetime
    pipeline_progress: dict[str, Any] | None = None


class MetadataPatchRequest(BaseModel):
    proposed_youtube_title: str | None = Field(default=None, max_length=100)
    proposed_youtube_description: str | None = Field(default=None, max_length=5000)
    proposed_tags: list[str] | None = None
    contains_synthetic_media: bool | None = None
    made_for_kids: bool | None = None
    sponsorship_disclosure: bool | None = None


class ScenePatchRequest(BaseModel):
    generation_prompt: str | None = None
    visual_description: str | None = None
    visual_type: str | None = None
    camera_direction: str | None = None
    transition: str | None = None
    duration_sec: float | None = Field(default=None, gt=1.0, le=30.0)
    on_screen_text: str | None = None


class CaptionUpdateRequest(BaseModel):
    segments: list[dict[str, Any]]


class ThumbnailSelectRequest(BaseModel):
    thumbnail_asset_id: UUID


class SceneCandidateSelectRequest(BaseModel):
    candidate: dict[str, Any]
    use_mock: bool = False


class EditorialReviseRequest(BaseModel):
    editorial_angle: str | None = Field(default=None, max_length=1000)
    working_topic: str | None = Field(default=None, max_length=500)
    rerun_research: bool = False
    use_mock: bool = False


class EditorialOverrideRequest(BaseModel):
    notes: str = Field(default="", max_length=2000)
    use_mock: bool = False


class CancelProductionRequest(BaseModel):
    reason: str = Field(default="Cancelled by owner", max_length=1000)


class MusicSelectRequest(BaseModel):
    music_asset_id: UUID | None = None


class AIOptimizeEditRequest(BaseModel):
    re_render: bool = True
    use_mock: bool = False


class ScriptManualEditRequest(BaseModel):
    hook: str = Field(min_length=2, max_length=500)
    context: str = Field(default="", max_length=2000)
    development: str = Field(default="", max_length=2500)
    supporting_facts: str = Field(default="", max_length=2000)
    conclusion: str = Field(default="", max_length=800)


class ApproveScriptRequest(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    proposed_youtube_title: str | None = Field(default=None, max_length=100)
    hook: str | None = Field(default=None, max_length=500)
    context: str | None = Field(default=None, max_length=2000)
    development: str | None = Field(default=None, max_length=2500)
    supporting_facts: str | None = Field(default=None, max_length=2000)
    conclusion: str | None = Field(default=None, max_length=800)
    use_mock: bool = False


ORIGINAL_AI_IMAGE_PROVIDERS = {
    "google_veo",
    "google_omni",
    "google_gemini",
    "gemini_vox_svg",
    "procedural_vox_svg",
    "cloudflare_flux",
    "huggingface_flux",
    "pollinations_flux",
}


def classify_visual_source_tier(asset: MediaAsset | None, rights: AssetRights | None = None) -> str:
    """Explicitly distinguish AI visuals, stock footage/photos, and degraded FFmpeg fallback cards."""
    if asset is None:
        return "missing"
    if asset.provider == "ffmpeg_editorial":
        return "degraded_fallback_card"
    if asset.asset_type == "stock_video":
        return "stock_video"
    if (rights is not None and rights.source_type == "ai_generated") or (
        asset.provider in ORIGINAL_AI_IMAGE_PROVIDERS
    ):
        return "ai_generated"
    return "stock_photo"


@router.get("", response_model=list[ProductionOut])
def list_productions(
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> list[ProductionOut]:
    prods = list(
        db.scalars(
            select(Production)
            .where(Production.owner_user_id == owner.user_id)
            .order_by(Production.created_at.desc())
        )
    )
    prod_ids = [p.id for p in prods]
    scene_counts_map: dict[UUID, tuple[int, int]] = {}
    if prod_ids:
        rows = db.execute(
            select(
                ProductionScene.production_id,
                func.count(ProductionScene.id),
                func.count(ProductionScene.selected_asset_id),
            )
            .where(ProductionScene.production_id.in_(prod_ids))
            .group_by(ProductionScene.production_id)
        ).all()
        for pid, total_cnt, done_cnt in rows:
            scene_counts_map[pid] = (int(done_cnt or 0), int(total_cnt or 0))

    results: list[ProductionOut] = []
    eta_cache: dict[str, dict[str, Any]] = {}
    for p in prods:
        out = ProductionOut.model_validate(p)
        out.pipeline_progress = compute_pipeline_progress(
            p,
            scene_counts=scene_counts_map.get(p.id),
            db=db,
            eta_cache=eta_cache,
        )
        results.append(out)
    return results


def _get_owned_production(db: Session, production_id: UUID, owner_user_id: UUID) -> Production:
    prod = db.scalar(
        select(Production).where(Production.id == production_id, Production.owner_user_id == owner_user_id)
    )
    if prod is None:
        raise HTTPException(status_code=404, detail="Production not found.")
    return prod


@router.get("/{production_id}")
def get_production_detail(
    production_id: UUID,
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    prod = _get_owned_production(db, production_id, owner.user_id)
    sources = list(db.scalars(select(ResearchSource).where(ResearchSource.production_id == prod.id)))
    claims = list(db.scalars(select(FactualClaim).where(FactualClaim.production_id == prod.id)))
    scripts = list(
        db.scalars(
            select(ScriptVersion)
            .where(ScriptVersion.production_id == prod.id)
            .order_by(ScriptVersion.version_number.desc())
        )
    )
    storyboard = db.scalar(
        select(Storyboard)
        .where(Storyboard.production_id == prod.id)
        .order_by(Storyboard.version_number.desc())
    )
    scenes = (
        list(
            db.scalars(
                select(ProductionScene)
                .where(ProductionScene.storyboard_id == storyboard.id)
                .order_by(ProductionScene.scene_number.asc())
            )
        )
        if storyboard
        else []
    )
    assets = list(db.scalars(select(MediaAsset).where(MediaAsset.production_id == prod.id)))
    if prod.music_asset_id:
        linked_music = db.get(MediaAsset, prod.music_asset_id)
        if linked_music is not None and all(a.id != linked_music.id for a in assets):
            assets.append(linked_music)
    rights_ids = {a.rights_id for a in assets}
    rights_map = (
        {r.id: r for r in db.scalars(select(AssetRights).where(AssetRights.id.in_(rights_ids)))}
        if rights_ids
        else {}
    )
    thumb_candidates = [a for a in assets if a.asset_type == "thumbnail"]
    thumb_candidates.sort(key=lambda a: (0 if a.model == "bold_cover_variant" else 1, _aware_dt(a.created_at)))
    qa_reports = list(
        db.scalars(
            select(QualityReport)
            .where(QualityReport.production_id == prod.id)
            .order_by(QualityReport.created_at.desc())
        )
    )
    runs = list(
        db.scalars(
            select(AgentRun)
            .where(AgentRun.production_id == prod.id)
            .order_by(AgentRun.started_at.desc())
        )
    )
    approvals = list(
        db.scalars(
            select(ApprovalEvent)
            .where(ApprovalEvent.production_id == prod.id)
            .order_by(ApprovalEvent.created_at.desc())
        )
    )
    uploads = list(
        db.scalars(
            select(YouTubeUpload)
            .where(YouTubeUpload.production_id == prod.id)
            .order_by(YouTubeUpload.created_at.desc())
        )
    )
    asset_map = {a.id: a for a in assets}
    assets_desc = sorted(assets, key=lambda x: _aware_dt(x.created_at), reverse=True)
    narration_asset = next(
        (a for a in assets_desc if a.asset_type == "narration_audio"),
        None,
    )
    mixed_audio_asset = next(
        (a for a in assets_desc if a.asset_type == "mixed_audio"),
        None,
    )
    music_asset = asset_map.get(prod.music_asset_id) if prod.music_asset_id else None
    final_video_asset = asset_map.get(prod.final_video_asset_id) if prod.final_video_asset_id else None

    tier_counts = {
        "ai_generated": 0,
        "stock_video": 0,
        "stock_photo": 0,
        "degraded_fallback_card": 0,
        "missing": 0,
    }
    scene_payloads: list[dict[str, Any]] = []
    latest_input_change: datetime | None = None
    for sc in scenes:
        sc_asset = asset_map.get(sc.selected_asset_id) if sc.selected_asset_id else None
        sc_rights = rights_map.get(sc_asset.rights_id) if sc_asset else None
        tier = classify_visual_source_tier(sc_asset, sc_rights)
        tier_counts[tier] += 1
        if sc_asset and (latest_input_change is None or _aware_dt(sc_asset.created_at) > latest_input_change):
            latest_input_change = _aware_dt(sc_asset.created_at)
        scene_payloads.append(
            {
                "id": str(sc.id),
                "scene_number": sc.scene_number,
                "duration_sec": float(sc.duration_sec),
                "narrative_purpose": sc.narrative_purpose,
                "visual_description": sc.visual_description,
                "generation_prompt": sc.generation_prompt,
                "camera_direction": sc.camera_direction,
                "lighting": sc.lighting,
                "aspect_ratio": sc.aspect_ratio,
                "narration_segment": sc.narration_segment,
                "on_screen_text": sc.on_screen_text,
                "transition": sc.transition,
                "visual_type": sc.visual_type,
                "status": sc.status,
                "regen_count": sc.regen_count,
                "selected_asset_id": str(sc.selected_asset_id) if sc.selected_asset_id else None,
                "visual_source_tier": tier,
                "asset_type": sc_asset.asset_type if sc_asset else None,
                "asset_provider": sc_asset.provider if sc_asset else None,
                "asset_model": sc_asset.model if sc_asset else None,
                "asset_mime_type": sc_asset.mime_type if sc_asset else None,
                "visual_alignment": (sc_asset.ffprobe_metadata or {}).get("visual_alignment") if sc_asset else None,
                "last_error": sc.last_error,
            }
        )

    captions_asset = asset_map.get(prod.captions_asset_id) if prod.captions_asset_id else None
    if captions_asset and (latest_input_change is None or _aware_dt(captions_asset.created_at) > latest_input_change):
        latest_input_change = _aware_dt(captions_asset.created_at)
    render_is_stale = bool(
        final_video_asset is not None
        and latest_input_change is not None
        and latest_input_change > _aware_dt(final_video_asset.created_at)
    )
    total_scenes = len(scenes)
    fallback_ratio = round(tier_counts["degraded_fallback_card"] / total_scenes, 3) if total_scenes else 0.0
    pipeline_progress = compute_pipeline_progress(prod, scenes=scenes, runs=runs, db=db)
    prod_out = ProductionOut.model_validate(prod)
    prod_out.pipeline_progress = pipeline_progress

    return {
        "production": prod_out,
        "pipeline_progress": pipeline_progress,
        "media_summary": {
            "total_scenes": total_scenes,
            "counts": tier_counts,
            "fallback_ratio": fallback_ratio,
            "narration_asset_id": str(narration_asset.id) if narration_asset else None,
            "mixed_audio_asset_id": str(mixed_audio_asset.id) if mixed_audio_asset else None,
            "music_asset_id": str(music_asset.id) if music_asset else None,
            "music_track": (
                {
                    "id": str(music_asset.id),
                    "provider": music_asset.provider,
                    "model": music_asset.model,
                    "duration_sec": float(music_asset.duration_sec) if music_asset.duration_sec else None,
                    "license_name": rights_map[music_asset.rights_id].license_name if music_asset.rights_id in rights_map else None,
                    "licensor_name": rights_map[music_asset.rights_id].licensor_name if music_asset.rights_id in rights_map else None,
                }
                if music_asset
                else None
            ),
            "render_is_stale": render_is_stale,
        },
        "youtube_uploads": [
            {
                "id": str(u.id),
                "youtube_video_id": u.youtube_video_id,
                "privacy_status": u.privacy_status,
                "processing_status": u.processing_status,
                "youtube_url": u.youtube_url or (f"https://youtube.com/shorts/{u.youtube_video_id}" if u.youtube_video_id else None),
                "studio_url": f"https://studio.youtube.com/video/{u.youtube_video_id}/edit" if u.youtube_video_id else None,
                "scheduled_publish_at": u.scheduled_publish_at.isoformat() if u.scheduled_publish_at else None,
                "published_at": u.published_at.isoformat() if u.published_at else None,
            }
            for u in uploads
        ],
        "sources": [
            {
                "id": str(s.id),
                "title": s.title,
                "url": s.url,
                "publisher": s.publisher,
                "source_tier": s.source_tier,
                "summary": s.summary,
                "accessed_at": s.accessed_at.isoformat(),
                "credibility_score": float(s.credibility_score),
            }
            for s in sources
        ],
        "claims": [
            {
                "id": str(c.id),
                "claim_text": c.claim_text,
                "verification_status": c.verification_status,
                "supporting_source_ids": c.supporting_source_ids,
                "conflict_notes": c.conflict_notes,
                "confidence": float(c.confidence),
            }
            for c in claims
        ],
        "scripts": [
            {
                "id": str(sv.id),
                "version_number": sv.version_number,
                "hook": sv.hook,
                "context": sv.context,
                "development": sv.development,
                "supporting_facts": sv.supporting_facts,
                "conclusion": sv.conclusion,
                "full_narration": sv.full_narration,
                "on_screen_text": sv.on_screen_text,
                "pronunciation_notes": sv.pronunciation_notes,
                "estimated_duration_sec": float(sv.estimated_duration_sec),
                "is_active": sv.is_active,
            }
            for sv in scripts
        ],
        "storyboard": (
            {
                "id": str(storyboard.id),
                "version_number": storyboard.version_number,
                "creative_treatment": storyboard.creative_treatment,
                "pacing_notes": storyboard.pacing_notes,
                "owner_approved": storyboard.owner_approved,
                "scenes": scene_payloads,
            }
            if storyboard
            else None
        ),
        "assets": [
            {
                "id": str(a.id),
                "asset_type": a.asset_type,
                "mime_type": a.mime_type,
                "storage_backend": a.storage_backend,
                "storage_key": a.storage_key,
                "file_size_bytes": a.file_size_bytes,
                "duration_sec": float(a.duration_sec) if a.duration_sec else None,
                "width": a.width,
                "height": a.height,
                "provider": a.provider,
                "model": a.model,
                "rights": (
                    {
                        "source_type": rights_map[a.rights_id].source_type,
                        "license_name": rights_map[a.rights_id].license_name,
                        "licensor_name": rights_map[a.rights_id].licensor_name,
                        "commercial_use_allowed": rights_map[a.rights_id].commercial_use_allowed,
                    }
                    if a.rights_id in rights_map
                    else None
                ),
            }
            for a in assets
        ],
        "candidate_thumbnails": [
            {
                "id": str(t.id),
                "model": t.model or "frame_extract",
                "is_selected": t.id == prod.thumbnail_asset_id,
                "width": t.width,
                "height": t.height,
            }
            for t in thumb_candidates
        ],
        "quality_reports": [
            {
                "id": str(qr.id),
                "overall_passed": qr.overall_passed,
                "technical_checks": qr.technical_checks,
                "editorial_checks": qr.editorial_checks,
                "originality_checks": qr.originality_checks,
                "compliance_checks": qr.compliance_checks,
                "synthetic_media_recommended": qr.synthetic_media_recommended,
                "issues": qr.issues,
                "warnings": qr.warnings,
                "advisory_notice": qr.advisory_notice,
                "created_at": qr.created_at.isoformat(),
            }
            for qr in qa_reports
        ],
        "agent_runs": [
            {
                "id": str(r.id),
                "worker_name": r.worker_name,
                "stage": r.stage,
                "provider": r.provider,
                "model": r.model,
                "status": r.status,
                "output_summary": r.output_summary,
                "error_message": r.error_message,
                "started_at": r.started_at.isoformat(),
            }
            for r in runs
        ],
        "latest_ai_edit_report": next(
            (
                r.output_summary
                for r in sorted(runs, key=lambda x: _aware_dt(x.started_at), reverse=True)
                if r.worker_name == "ai_edit_director" and r.status == "completed" and r.output_summary
            ),
            None,
        ),
        "approvals": [
            {
                "id": str(ap.id),
                "stage": ap.stage,
                "decision": ap.decision,
                "notes": ap.notes,
                "created_at": ap.created_at.isoformat(),
            }
            for ap in approvals
        ],
    }


@router.patch("/{production_id}/thumbnail", response_model=ProductionOut)
def select_production_thumbnail(
    production_id: UUID,
    payload: ThumbnailSelectRequest,
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> ProductionOut:
    """Switch the active cover thumbnail among extracted candidate frames / cover variants."""
    prod = _get_owned_production(db, production_id, owner.user_id)
    thumb = db.scalar(
        select(MediaAsset).where(
            MediaAsset.id == payload.thumbnail_asset_id,
            MediaAsset.owner_user_id == owner.user_id,
            MediaAsset.production_id == prod.id,
            MediaAsset.asset_type == "thumbnail",
        )
    )
    if thumb is None:
        raise HTTPException(status_code=404, detail="Thumbnail candidate not found for this production.")

    prod.thumbnail_asset_id = thumb.id
    db.add(
        AuditLog(
            owner_user_id=owner.user_id,
            actor="owner",
            action="thumbnail_selected",
            resource_type="production",
            resource_id=str(prod.id),
            details={"thumbnail_asset_id": str(thumb.id), "model": thumb.model},
        )
    )
    db.commit()
    db.refresh(prod)
    return ProductionOut.model_validate(prod)


@router.patch("/{production_id}/script")
def edit_production_script(
    production_id: UUID,
    payload: ScriptManualEditRequest,
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Create a new owner-edited active ScriptVersion preserving full script version history."""
    prod = _get_owned_production(db, production_id, owner.user_id)
    prev = db.scalar(
        select(ScriptVersion)
        .where(ScriptVersion.production_id == prod.id, ScriptVersion.is_active.is_(True))
        .order_by(ScriptVersion.version_number.desc())
    )
    max_ver = db.scalar(
        select(func.coalesce(func.max(ScriptVersion.version_number), 0)).where(
            ScriptVersion.production_id == prod.id
        )
    )
    next_ver = int(max_ver or 0) + 1
    db.execute(update(ScriptVersion).where(ScriptVersion.production_id == prod.id).values(is_active=False))

    parts = [
        payload.hook.strip(),
        payload.context.strip(),
        payload.development.strip(),
        payload.supporting_facts.strip(),
        payload.conclusion.strip(),
    ]
    full_narration = join_spoken_script_sections(parts)
    est_dur = round(max(10.0, len(full_narration.split()) / 2.4), 2)

    sv = ScriptVersion(
        owner_user_id=owner.user_id,
        production_id=prod.id,
        version_number=next_ver,
        hook=parts[0],
        context=parts[1],
        development=parts[2],
        supporting_facts=parts[3],
        conclusion=parts[4],
        full_narration=full_narration,
        scene_allocations=(prev.scene_allocations if prev else []),
        on_screen_text=(prev.on_screen_text if prev else []),
        pronunciation_notes=(prev.pronunciation_notes if prev else {}),
        estimated_duration_sec=Decimal(str(est_dur)),
        source_references=(prev.source_references if prev else []),
        is_active=True,
        created_by="owner",
    )
    db.add(sv)
    db.add(
        AuditLog(
            owner_user_id=owner.user_id,
            actor="owner",
            action="script_edited_manually",
            resource_type="production",
            resource_id=str(prod.id),
            details={"version_number": next_ver, "word_count": len(full_narration.split())},
        )
    )
    db.commit()
    db.refresh(sv)
    return {
        "id": str(sv.id),
        "version_number": sv.version_number,
        "word_count": len(full_narration.split()),
        "estimated_duration_sec": float(sv.estimated_duration_sec),
    }


@router.post("/{production_id}/ai-optimize-edit")
def ai_optimize_production_edit(
    production_id: UUID,
    payload: AIOptimizeEditRequest = AIOptimizeEditRequest(),
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Run Smart AI Editing Director analysis (clips, captions contrast, audio & YouTube policy) and optionally re-render."""
    from app.workers.ai_edit_director import AIEditDirectorWorker

    prod = _get_owned_production(db, production_id, owner.user_id)
    storyboard = db.scalar(
        select(Storyboard)
        .where(Storyboard.production_id == prod.id)
        .order_by(Storyboard.version_number.desc())
    )
    if storyboard is None:
        raise HTTPException(status_code=400, detail="Create a storyboard before running AI Edit Optimization.")

    report = AIEditDirectorWorker(db, use_mock=payload.use_mock).optimize_and_audit(
        prod, storyboard.id, apply_changes=True
    )
    if prod.captions_asset_id and isinstance(report.get("caption_style"), dict):
        CaptionWorker(db).restyle_existing_captions(prod, report["caption_style"])

    has_audio = (
        db.scalar(
            select(MediaAsset.id)
            .where(
                MediaAsset.production_id == prod.id,
                MediaAsset.asset_type.in_(["mixed_audio", "narration_audio"]),
            )
            .limit(1)
        )
        is not None
    )
    job_id: str | None = None
    re_render_queued = False
    if payload.re_render and has_audio and prod.state in {
        ProductionState.AWAITING_PRODUCTION_APPROVAL.value,
        ProductionState.VIDEO_EDITING.value,
        ProductionState.FAILED.value,
        ProductionState.PAUSED.value,
    }:
        if prod.state != ProductionState.VIDEO_EDITING.value:
            validate_transition(prod.state, ProductionState.VIDEO_EDITING)
            prod.previous_state = prod.state
            prod.state = ProductionState.VIDEO_EDITING.value
            prod.paused_reason = None
            prod.last_error = None
            db.commit()
        job = PostgresJobQueue(db).enqueue(
            owner_user_id=owner.user_id,
            production_id=prod.id,
            job_type="rebuild_edit",
            payload={"use_mock": payload.use_mock},
        )
        job_id = str(job.id)
        re_render_queued = True

    return {
        "status": "optimized_and_queued" if re_render_queued else "optimized",
        "re_render_queued": re_render_queued,
        "job_id": job_id,
        "state": prod.state,
        "report": report,
    }


@router.patch("/{production_id}/metadata", response_model=ProductionOut)
def update_production_metadata(
    production_id: UUID,
    payload: MetadataPatchRequest,
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> ProductionOut:
    prod = _get_owned_production(db, production_id, owner.user_id)
    for field, val in payload.model_dump(exclude_unset=True).items():
        setattr(prod, field, val)
    db.commit()
    db.refresh(prod)
    return ProductionOut.model_validate(prod)


@router.post("/{production_id}/approve-script")
def approve_script_and_produce(
    production_id: UUID,
    payload: ApproveScriptRequest | None = None,
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Approve the active script (applying any owner edits) and autonomously build the Short through QA."""
    req = payload or ApproveScriptRequest()
    prod = _get_owned_production(db, production_id, owner.user_id)
    if prod.state not in {
        ProductionState.AWAITING_OWNER_ACTION.value,
        ProductionState.SCRIPT_DEVELOPMENT.value,
        ProductionState.STORYBOARD_GENERATION.value,
        ProductionState.PAUSED.value,
    }:
        raise HTTPException(
            status_code=409,
            detail=f"Production must be awaiting script approval or paused (currently {prod.state}).",
        )

    active_script = db.scalar(
        select(ScriptVersion)
        .where(ScriptVersion.production_id == prod.id, ScriptVersion.is_active.is_(True))
        .order_by(ScriptVersion.version_number.desc())
    )
    if active_script is None:
        raise HTTPException(status_code=404, detail="Active script not found for this production.")

    if req.title and req.title.strip():
        prod.title = req.title.strip()
    if req.proposed_youtube_title and req.proposed_youtube_title.strip():
        prod.proposed_youtube_title = req.proposed_youtube_title.strip()[:100]

    edited_beats = [req.hook, req.context, req.development, req.supporting_facts, req.conclusion]
    if any(b is not None for b in edited_beats):
        parts = [
            (req.hook if req.hook is not None else active_script.hook).strip(),
            (req.context if req.context is not None else active_script.context).strip(),
            (req.development if req.development is not None else active_script.development).strip(),
            (req.supporting_facts if req.supporting_facts is not None else active_script.supporting_facts).strip(),
            (req.conclusion if req.conclusion is not None else active_script.conclusion).strip(),
        ]
        changed = (
            parts[0] != active_script.hook
            or parts[1] != active_script.context
            or parts[2] != active_script.development
            or parts[3] != active_script.supporting_facts
            or parts[4] != active_script.conclusion
        )
        if changed:
            max_ver = db.scalar(
                select(func.coalesce(func.max(ScriptVersion.version_number), 0)).where(
                    ScriptVersion.production_id == prod.id
                )
            )
            next_ver = int(max_ver or 0) + 1
            db.execute(update(ScriptVersion).where(ScriptVersion.production_id == prod.id).values(is_active=False))
            full_narration = join_spoken_script_sections(parts)
            est_dur = round(max(10.0, len(full_narration.split()) / 2.4), 2)
            active_script = ScriptVersion(
                owner_user_id=owner.user_id,
                production_id=prod.id,
                version_number=next_ver,
                hook=parts[0],
                context=parts[1],
                development=parts[2],
                supporting_facts=parts[3],
                conclusion=parts[4],
                full_narration=full_narration,
                scene_allocations=active_script.scene_allocations,
                on_screen_text=active_script.on_screen_text,
                pronunciation_notes=active_script.pronunciation_notes,
                estimated_duration_sec=Decimal(str(est_dur)),
                source_references=active_script.source_references,
                is_active=True,
                created_by="owner",
            )
            db.add(active_script)
            db.flush()

    validate_transition(prod.state, ProductionState.STORYBOARD_GENERATION)
    prod.previous_state = prod.state
    prod.state = ProductionState.STORYBOARD_GENERATION.value
    prod.paused_reason = None
    prod.last_error = None
    db.add(
        AuditLog(
            owner_user_id=owner.user_id,
            actor="owner",
            action="script_approved_for_autopilot",
            resource_type="production",
            resource_id=str(prod.id),
            details={"script_version": active_script.version_number, "skip_storyboard_pause": True},
        )
    )
    db.commit()

    job = PostgresJobQueue(db).enqueue(
        owner_user_id=owner.user_id,
        production_id=prod.id,
        job_type="run_pipeline",
        payload={"use_mock": req.use_mock, "skip_storyboard_pause": True},
    )
    return {
        "status": "queued",
        "state": prod.state,
        "script_version": active_script.version_number,
        "job_id": str(job.id),
    }


@router.post("/{production_id}/approve-storyboard")
def approve_storyboard(
    production_id: UUID,
    use_mock: bool = False,
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    prod = _get_owned_production(db, production_id, owner.user_id)
    storyboard = db.scalar(
        select(Storyboard)
        .where(Storyboard.production_id == prod.id)
        .order_by(Storyboard.version_number.desc())
    )
    if storyboard is None:
        raise HTTPException(status_code=404, detail="Storyboard not found.")
    storyboard.owner_approved = True
    storyboard.approved_at = datetime.now(timezone.utc)
    db.add(
        ApprovalEvent(
            owner_user_id=owner.user_id,
            production_id=prod.id,
            stage="storyboard",
            decision="approved",
            reviewed_snapshot={"storyboard_id": str(storyboard.id)},
        )
    )
    db.commit()

    job = PostgresJobQueue(db).enqueue(
        owner_user_id=owner.user_id,
        production_id=prod.id,
        job_type="resume_after_storyboard",
        payload={"use_mock": use_mock},
    )
    return {"status": "queued", "job_id": str(job.id)}


@router.patch("/{production_id}/scenes/{scene_id}")
def update_scene_spec(
    production_id: UUID,
    scene_id: UUID,
    payload: ScenePatchRequest,
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    prod = _get_owned_production(db, production_id, owner.user_id)
    scene = db.scalar(
        select(ProductionScene).where(ProductionScene.id == scene_id, ProductionScene.production_id == prod.id)
    )
    if scene is None:
        raise HTTPException(status_code=404, detail="Scene not found.")
    for field, val in payload.model_dump(exclude_unset=True).items():
        setattr(scene, field, val)
    db.commit()
    return {"status": "updated", "scene_id": str(scene.id)}


@router.post("/{production_id}/scenes/{scene_id}/regenerate")
def regenerate_scene(
    production_id: UUID,
    scene_id: UUID,
    use_mock: bool = False,
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    prod = _get_owned_production(db, production_id, owner.user_id)
    scene = db.scalar(
        select(ProductionScene).where(ProductionScene.id == scene_id, ProductionScene.production_id == prod.id)
    )
    if scene is None:
        raise HTTPException(status_code=404, detail="Scene not found.")
    job = PostgresJobQueue(db).enqueue(
        owner_user_id=owner.user_id,
        production_id=prod.id,
        job_type="regenerate_scene",
        payload={"scene_id": str(scene.id), "use_mock": use_mock},
    )
    return {"status": "queued", "job_id": str(job.id)}


@router.get("/{production_id}/scenes/{scene_id}/candidates")
def list_scene_visual_candidates(
    production_id: UUID,
    scene_id: UUID,
    q: str | None = None,
    limit: int = 6,
    use_mock: bool = False,
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """Return previewable commercial-use alternative stock/archival visual candidates for a scene."""
    from app.providers.free_media import FreeMediaProvider

    prod = _get_owned_production(db, production_id, owner.user_id)
    scene = db.scalar(
        select(ProductionScene).where(ProductionScene.id == scene_id, ProductionScene.production_id == prod.id)
    )
    if scene is None:
        raise HTTPException(status_code=404, detail="Scene not found.")

    search_q = (q or "").strip() or f"{scene.generation_prompt} {prod.working_topic}"
    if use_mock:
        return [
            {
                "id": f"mock_cand_{scene.scene_number}_{i}",
                "title": f"Candidate {i}: {search_q[:40]}",
                "preview_url": "",
                "download_url": "mock://visual-candidate",
                "asset_type": "scene_image",
                "mime_type": "image/png",
                "width": 1080,
                "height": 1920,
                "provider": "openverse",
                "source_type": "public_domain",
                "licensor_name": "Mock Archive",
                "license_name": "CC0-1.0",
                "license_url": None,
                "attribution_required": False,
                "attribution_text": None,
            }
            for i in range(1, min(5, max(2, limit)) + 1)
        ]

    if not use_mock:
        channel = db.get(ChannelProfile, prod.channel_id) if prod.channel_id else None
        vp = (channel.default_voice_profile or {}) if channel else {}
        configured_mode = str(vp.get("visual_source_mode") or "").strip().lower()
        if configured_mode not in {"original_ai_only", "stock_archive"}:
            configured_mode = "original_ai_only" if get_settings().original_visuals_only else "stock_archive"
        if configured_mode == "original_ai_only":
            return []

    return FreeMediaProvider().search_visual_candidates(
        query=search_q,
        visual_type=scene.visual_type,
        limit=min(12, max(2, limit)),
    )


@router.post("/{production_id}/scenes/{scene_id}/select-candidate")
def select_scene_visual_candidate(
    production_id: UUID,
    scene_id: UUID,
    payload: SceneCandidateSelectRequest,
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Download, verify licensing, vision-score, and bind a chosen candidate visual onto a scene."""
    from app.providers.free_media import FreeMediaProvider
    from app.providers.mocks import build_minimal_png
    from app.workers.video_worker import VideoGenerationWorker

    prod = _get_owned_production(db, production_id, owner.user_id)
    scene = db.scalar(
        select(ProductionScene).where(ProductionScene.id == scene_id, ProductionScene.production_id == prod.id)
    )
    if scene is None:
        raise HTTPException(status_code=404, detail="Scene not found.")

    cand = payload.candidate
    if payload.use_mock or str(cand.get("download_url", "")).startswith("mock://"):
        raw = build_minimal_png(1080, 1920, color=(34, 48, 72))
        asset = VideoGenerationWorker(db, use_mock=True).bind_custom_scene_media(
            prod,
            scene,
            raw_bytes=raw,
            asset_type="scene_image",
            mime_type="image/png",
            ext="png",
            width=1080,
            height=1920,
            provider_label=str(cand.get("provider") or "openverse"),
            model_label="owner-candidate-swap",
            source_type=str(cand.get("source_type") or "public_domain"),
            licensor_name=str(cand.get("licensor_name") or "Archive"),
            license_name=str(cand.get("license_name") or "CC0-1.0"),
            license_url=cand.get("license_url"),
            attribution_required=bool(cand.get("attribution_required", False)),
            attribution_text=cand.get("attribution_text"),
        )
    else:
        fetched = FreeMediaProvider().fetch_candidate_by_metadata(cand)
        asset = VideoGenerationWorker(db, use_mock=False).bind_custom_scene_media(
            prod,
            scene,
            raw_bytes=fetched.media_bytes,
            asset_type=fetched.asset_type,
            mime_type=fetched.mime_type,
            ext=fetched.ext,
            width=fetched.width,
            height=fetched.height,
            provider_label=fetched.provider,
            model_label=fetched.model,
            source_type=fetched.source_type,
            licensor_name=fetched.licensor_name,
            license_name=fetched.license_name,
            license_url=fetched.license_url,
            attribution_required=fetched.attribution_required,
            attribution_text=fetched.attribution_text,
        )

    db.add(
        AuditLog(
            owner_user_id=owner.user_id,
            actor="owner",
            action="scene_visual_swapped",
            resource_type="production_scene",
            resource_id=str(scene.id),
            details={"asset_id": str(asset.id), "provider": asset.provider},
        )
    )
    db.commit()
    return {
        "status": "swapped",
        "asset_id": str(asset.id),
        "visual_alignment": (asset.ffprobe_metadata or {}).get("visual_alignment"),
    }


@router.post("/{production_id}/scenes/{scene_id}/upload")
async def upload_custom_scene_clip(
    production_id: UUID,
    scene_id: UUID,
    file: UploadFile = File(...),
    use_mock: bool = False,
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Upload a custom owner-provided image or video clip directly onto a storyboard scene."""
    from pathlib import Path
    import tempfile
    from app.workers.ai_edit_director import _probe_image_dimensions_from_bytes
    from app.workers.video_worker import VideoGenerationWorker

    prod = _get_owned_production(db, production_id, owner.user_id)
    scene = db.scalar(
        select(ProductionScene).where(ProductionScene.id == scene_id, ProductionScene.production_id == prod.id)
    )
    if scene is None:
        raise HTTPException(status_code=404, detail="Scene not found.")

    chunks: list[bytes] = []
    total = 0
    max_bytes = 52_428_800
    while True:
        chunk = await file.read(1024 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(status_code=413, detail="Uploaded scene clip exceeds the 50 MB safety limit.")
        chunks.append(chunk)
    raw = b"".join(chunks)
    if not raw:
        raise HTTPException(status_code=400, detail="Uploaded scene clip must be non-empty and under 50 MB.")

    mime = (file.content_type or "application/octet-stream").split(";")[0].strip().lower()
    fname_low = (file.filename or "").lower()
    is_video = mime.startswith("video/") or fname_low.endswith((".mp4", ".webm", ".mov"))
    is_image = mime.startswith("image/") or fname_low.endswith((".png", ".jpg", ".jpeg", ".webp"))
    if not (is_video or is_image):
        raise HTTPException(status_code=400, detail="Supported formats: MP4/WebM/MOV video or PNG/JPG/WebP image.")

    # Verify binary magic bytes match declared media type
    if is_image:
        is_png = raw.startswith(b"\x89PNG\r\n\x1a\n")
        is_jpeg = raw.startswith(b"\xff\xd8\xff")
        is_webp = len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP"
        if not (is_png or is_jpeg or is_webp):
            raise HTTPException(status_code=400, detail="File contents do not match a valid PNG, JPEG, or WebP image.")
        with tempfile.NamedTemporaryFile(suffix=".img", delete=True) as tf:
            tf.write(raw)
            tf.flush()
            dims = _probe_image_dimensions_from_bytes(Path(tf.name))
            width, height = dims if dims else (1080, 1920)
        ext = "png" if is_png else ("webp" if is_webp else "jpg")
        norm_mime = f"image/{'jpeg' if ext == 'jpg' else ext}"
        asset_type = "scene_image"
    else:
        is_mp4_or_mov = len(raw) >= 12 and raw[4:8] == b"ftyp"
        is_webm = raw.startswith(b"\x1a\x45\xdf\xa3")
        if not (is_mp4_or_mov or is_webm):
            raise HTTPException(status_code=400, detail="File contents do not match a valid MP4, MOV, or WebM video.")
        width, height = 1080, 1920
        ext = "webm" if is_webm else "mp4"
        norm_mime = f"video/{ext}"
        asset_type = "stock_video"

    asset = VideoGenerationWorker(db, use_mock=use_mock).bind_custom_scene_media(
        prod,
        scene,
        raw_bytes=raw,
        asset_type=asset_type,
        mime_type=norm_mime,
        ext=ext,
        width=width,
        height=height,
        provider_label="owner_upload",
        model_label=Path(file.filename or f"custom.{ext}").name[:80],
        source_type="channel_owned",
        licensor_name="channel_owner",
        license_name="Owner-uploaded custom scene media",
        verified_by_owner=True,
    )
    db.add(
        AuditLog(
            owner_user_id=owner.user_id,
            actor="owner",
            action="scene_custom_media_uploaded",
            resource_type="production_scene",
            resource_id=str(scene.id),
            details={"asset_id": str(asset.id), "asset_type": asset_type, "filename": file.filename},
        )
    )
    db.commit()
    return {
        "status": "uploaded",
        "asset_id": str(asset.id),
        "asset_type": asset_type,
        "visual_alignment": (asset.ffprobe_metadata or {}).get("visual_alignment"),
    }


@router.get("/{production_id}/captions")
def get_captions(
    production_id: UUID,
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    prod = _get_owned_production(db, production_id, owner.user_id)
    if not prod.captions_asset_id:
        return {"captions_asset_id": None, "segments": []}
    asset = db.get(MediaAsset, prod.captions_asset_id)
    if asset is None:
        return {"captions_asset_id": None, "segments": []}
    raw = CaptionWorker(db).storage.read_bytes(asset.storage_key).decode("utf-8")
    return {"captions_asset_id": str(asset.id), "segments": parse_captions_to_segments(raw)}


@router.put("/{production_id}/captions")
def update_captions(
    production_id: UUID,
    payload: CaptionUpdateRequest,
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    prod = _get_owned_production(db, production_id, owner.user_id)
    asset = CaptionWorker(db).update_captions_text(prod, payload.segments)
    return {"status": "updated", "captions_asset_id": str(asset.id)}


@router.post("/{production_id}/rebuild-edit")
def rebuild_production_edit(
    production_id: UUID,
    use_mock: bool = False,
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    prod = _get_owned_production(db, production_id, owner.user_id)
    validate_transition(prod.state, ProductionState.VIDEO_EDITING)
    prod.previous_state = prod.state
    prod.state = ProductionState.VIDEO_EDITING.value
    db.commit()
    job = PostgresJobQueue(db).enqueue(
        owner_user_id=owner.user_id,
        production_id=prod.id,
        job_type="rebuild_edit",
        payload={"use_mock": use_mock},
    )
    return {"status": "queued", "job_id": str(job.id), "state": prod.state}


@router.post("/{production_id}/rebuild-captions")
def rebuild_production_captions_only(
    production_id: UUID,
    use_mock: bool = False,
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Fast-lane caption re-burn onto cached pre-caption clean_master without re-encoding scene transitions."""
    prod = _get_owned_production(db, production_id, owner.user_id)
    validate_transition(prod.state, ProductionState.VIDEO_EDITING)
    prod.previous_state = prod.state
    prod.state = ProductionState.VIDEO_EDITING.value
    db.commit()
    job = PostgresJobQueue(db).enqueue(
        owner_user_id=owner.user_id,
        production_id=prod.id,
        job_type="rebuild_captions",
        payload={"use_mock": use_mock},
    )
    return {"status": "queued", "job_id": str(job.id), "lane": job.lane, "state": prod.state}


@router.post("/{production_id}/retry")
def retry_production(
    production_id: UUID,
    use_mock: bool = False,
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    prod = _get_owned_production(db, production_id, owner.user_id)
    if prod.state in {ProductionState.FAILED.value, ProductionState.PAUSED.value, ProductionState.BUDGET_EXCEEDED.value}:
        target = prod.previous_state or ProductionState.RESEARCHING.value
        validate_transition(prod.state, target)
        prod.state = target
        prod.last_error = None
        prod.paused_reason = None
        db.commit()

    job = PostgresJobQueue(db).enqueue(
        owner_user_id=owner.user_id,
        production_id=prod.id,
        job_type="run_pipeline",
        payload={"use_mock": use_mock},
    )
    return {"status": "queued", "job_id": str(job.id), "state": prod.state}


@router.post("/{production_id}/revise-editorial")
def revise_editorial_hold(
    production_id: UUID,
    payload: EditorialReviseRequest,
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Update topic/editorial angle on an editorial hold (or failed run) and re-enqueue evaluation."""
    prod = _get_owned_production(db, production_id, owner.user_id)
    if payload.working_topic and payload.working_topic.strip():
        prod.working_topic = payload.working_topic.strip()
    if payload.editorial_angle is not None and prod.idea_id:
        idea = db.get(ContentIdea, prod.idea_id)
        if idea is not None:
            idea.editorial_angle = payload.editorial_angle.strip()

    target = ProductionState.RESEARCHING if payload.rerun_research else ProductionState.EDITORIAL_EVALUATION
    validate_transition(prod.state, target)
    prod.previous_state = prod.state
    prod.state = target.value
    prod.paused_reason = None
    prod.last_error = None
    db.add(
        AuditLog(
            owner_user_id=owner.user_id,
            actor="owner",
            action="editorial_hold_revised",
            resource_type="production",
            resource_id=str(prod.id),
            details={"target_state": target.value, "rerun_research": payload.rerun_research},
        )
    )
    db.commit()

    job = PostgresJobQueue(db).enqueue(
        owner_user_id=owner.user_id,
        production_id=prod.id,
        job_type="run_pipeline",
        payload={"use_mock": payload.use_mock},
    )
    return {"status": "queued", "job_id": str(job.id), "state": prod.state}


@router.post("/{production_id}/override-editorial")
def override_editorial_hold(
    production_id: UUID,
    payload: EditorialOverrideRequest,
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Allow owner to explicitly override a <80 originality hold and proceed to script development."""
    prod = _get_owned_production(db, production_id, owner.user_id)
    if prod.state != ProductionState.AWAITING_OWNER_ACTION.value:
        raise HTTPException(
            status_code=409,
            detail=f"Production must be in AWAITING_OWNER_ACTION to override editorial hold (currently {prod.state}).",
        )
    validate_transition(prod.state, ProductionState.SCRIPT_DEVELOPMENT)
    prod.previous_state = prod.state
    prod.state = ProductionState.SCRIPT_DEVELOPMENT.value
    prod.paused_reason = None
    prod.last_error = None
    db.add(
        AuditLog(
            owner_user_id=owner.user_id,
            actor="owner",
            action="editorial_hold_overridden",
            resource_type="production",
            resource_id=str(prod.id),
            details={
                "originality_score": float(prod.originality_score) if prod.originality_score is not None else None,
                "notes": payload.notes,
            },
        )
    )
    db.commit()

    job = PostgresJobQueue(db).enqueue(
        owner_user_id=owner.user_id,
        production_id=prod.id,
        job_type="run_pipeline",
        payload={"use_mock": payload.use_mock, "revision_notes": payload.notes.strip()},
    )
    return {"status": "queued", "job_id": str(job.id), "state": prod.state}


@router.post("/{production_id}/cancel")
def cancel_production(
    production_id: UUID,
    payload: CancelProductionRequest | None = None,
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Cancel an active or held production cleanly."""
    prod = _get_owned_production(db, production_id, owner.user_id)
    validate_transition(prod.state, ProductionState.CANCELLED)
    prod.previous_state = prod.state
    prod.state = ProductionState.CANCELLED.value
    prod.paused_reason = (payload.reason if payload else "Cancelled by owner").strip()
    db.add(
        AuditLog(
            owner_user_id=owner.user_id,
            actor="owner",
            action="production_cancelled",
            resource_type="production",
            resource_id=str(prod.id),
            details={"reason": prod.paused_reason},
        )
    )
    db.commit()
    return {"status": "cancelled", "state": prod.state}


class AssetUnlinkRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


_UNLINKABLE_ROLES: dict[str, str] = {
    "final_video": "final_video_asset_id",
    "thumbnail": "thumbnail_asset_id",
    "music": "music_asset_id",
    "captions": "captions_asset_id",
}
_UNLINK_ALLOWED_STATES = {"IDEA_CREATED", "CANCELLED", "FAILED"}


@router.post("/{production_id}/assets/{role}/unlink")
def unlink_production_asset(
    production_id: UUID,
    role: str,
    payload: AssetUnlinkRequest,
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Explicitly audited unlink of a production asset pointer for draft/cancelled/failed productions only."""
    col_name = _UNLINKABLE_ROLES.get(role)
    if col_name is None:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid asset role '{role}'. Allowed: {sorted(_UNLINKABLE_ROLES.keys())}.",
        )
    prod = _get_owned_production(db, production_id, owner.user_id)
    if prod.state not in _UNLINK_ALLOWED_STATES:
        raise HTTPException(
            status_code=409,
            detail=(
                f"Cannot unlink '{role}' while production is in state '{prod.state}'. "
                f"Allowed only in {sorted(_UNLINK_ALLOWED_STATES)}."
            ),
        )
    previous_asset_id = getattr(prod, col_name)
    if previous_asset_id is None:
        return {"status": "already_unlinked", "role": role, "previous_asset_id": None}

    # Check whether any OTHER production still references this exact asset
    other_refs = int(
        db.scalar(
            select(func.count(Production.id)).where(
                Production.id != prod.id,
                (
                    (Production.final_video_asset_id == previous_asset_id)
                    | (Production.thumbnail_asset_id == previous_asset_id)
                    | (Production.music_asset_id == previous_asset_id)
                    | (Production.captions_asset_id == previous_asset_id)
                ),
            )
        )
        or 0
    )
    if role in {"final_video", "thumbnail"} and other_refs > 0:
        raise HTTPException(
            status_code=409,
            detail=f"Asset {previous_asset_id} is referenced by {other_refs} other production(s); unlink refused.",
        )

    # AuditLog written atomically in the same transaction BEFORE clearing the FK pointer
    db.add(
        AuditLog(
            owner_user_id=owner.user_id,
            actor="owner",
            action="production_asset_unlinked",
            resource_type="production",
            resource_id=str(prod.id),
            details={
                "role": role,
                "previous_asset_id": str(previous_asset_id),
                "other_production_refs": other_refs,
                "reason": payload.reason.strip(),
                "production_state": prod.state,
            },
        )
    )
    setattr(prod, col_name, None)
    db.commit()
    return {
        "status": "unlinked",
        "role": role,
        "previous_asset_id": str(previous_asset_id),
        "other_production_refs": other_refs,
    }


@router.patch("/{production_id}/music", response_model=ProductionOut)
def select_production_music(
    production_id: UUID,
    payload: MusicSelectRequest,
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> ProductionOut:
    """Link or clear a rights-verified background music track for this production."""
    prod = _get_owned_production(db, production_id, owner.user_id)
    if payload.music_asset_id is None:
        prod.music_asset_id = None
    else:
        asset, rights = AudioWorker(db).validate_music_rights(payload.music_asset_id)
        if asset.owner_user_id != owner.user_id:
            raise HTTPException(status_code=404, detail="Music track not found.")
        prod.music_asset_id = asset.id
        if rights.attribution_required and rights.attribution_text:
            desc = prod.proposed_youtube_description or ""
            if rights.attribution_text not in desc:
                prod.proposed_youtube_description = f"{desc.rstrip()}\n\nMusic: {rights.attribution_text}".strip()
    db.add(
        AuditLog(
            owner_user_id=owner.user_id,
            actor="owner",
            action="music_track_selected",
            resource_type="production",
            resource_id=str(prod.id),
            details={"music_asset_id": str(payload.music_asset_id) if payload.music_asset_id else None},
        )
    )
    db.commit()
    db.refresh(prod)
    return ProductionOut.model_validate(prod)
