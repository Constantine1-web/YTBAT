"""Productions, Storyboard, Script, Scene Regeneration, and Caption Editing API routes."""

from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import AuthenticatedOwner, get_current_owner
from app.core.state_machine import ProductionState, validate_transition
from app.db.models import (
    AgentRun,
    ApprovalEvent,
    AssetRights,
    AuditLog,
    FactualClaim,
    MediaAsset,
    Production,
    ProductionScene,
    QualityReport,
    ResearchSource,
    ScriptVersion,
    Storyboard,
)
from app.db.session import get_db
from app.queue.postgres_queue import PostgresJobQueue
from app.workers.caption_worker import CaptionWorker, parse_captions_to_segments

router = APIRouter(prefix="/productions", tags=["productions"])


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


class MetadataPatchRequest(BaseModel):
    proposed_youtube_title: str | None = Field(default=None, max_length=100)
    proposed_youtube_description: str | None = Field(default=None, max_length=5000)
    proposed_tags: list[str] | None = None
    contains_synthetic_media: bool | None = None
    made_for_kids: bool | None = None
    sponsorship_disclosure: bool | None = None


class ScenePatchRequest(BaseModel):
    generation_prompt: str | None = None
    visual_type: str | None = None
    duration_sec: float | None = Field(default=None, gt=1.0, le=30.0)
    on_screen_text: str | None = None


class CaptionUpdateRequest(BaseModel):
    segments: list[dict[str, Any]]


class ThumbnailSelectRequest(BaseModel):
    thumbnail_asset_id: UUID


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
    return [ProductionOut.model_validate(p) for p in prods]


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
    thumb_candidates.sort(key=lambda a: (0 if a.model == "bold_cover_variant" else 1, a.created_at))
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

    return {
        "production": ProductionOut.model_validate(prod),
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
                "scenes": [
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
                        "last_error": sc.last_error,
                    }
                    for sc in scenes
                ],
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
