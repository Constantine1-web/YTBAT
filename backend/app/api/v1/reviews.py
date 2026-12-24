"""Stage 1 (Production) and Stage 2 (Publication) mandatory owner review endpoints."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import AuthenticatedOwner, get_current_owner
from app.core.state_machine import ProductionState, validate_transition
from app.db.models import ApprovalEvent, AuditLog, Production, Storyboard
from app.db.session import get_db
from app.queue.postgres_queue import PostgresJobQueue

router = APIRouter(prefix="/reviews", tags=["reviews"])


class StageOneDecisionRequest(BaseModel):
    decision: Literal["approved", "revision_requested", "rejected"]
    notes: str = Field(default="", max_length=2000)
    revision_target_stage: Literal[
        "SCRIPT_DEVELOPMENT",
        "STORYBOARD_GENERATION",
        "MEDIA_GENERATION",
        "AUDIO_PRODUCTION",
        "VIDEO_EDITING",
    ] = "SCRIPT_DEVELOPMENT"
    contains_synthetic_media: bool | None = None
    made_for_kids: bool | None = None
    sponsorship_disclosure: bool | None = None
    use_mock: bool = False


class StageTwoDecisionRequest(BaseModel):
    decision: Literal["approved", "rejected"]
    notes: str = Field(default="", max_length=2000)


@router.get("/queue")
def get_review_queue(
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> list[dict]:
    items = list(
        db.scalars(
            select(Production)
            .where(
                Production.owner_user_id == owner.user_id,
                Production.state.in_(
                    [
                        "AWAITING_OWNER_ACTION",
                        "AWAITING_PRODUCTION_APPROVAL",
                        "AWAITING_PUBLICATION_APPROVAL",
                    ]
                ),
            )
            .order_by(Production.updated_at.desc())
        )
    )
    prod_ids = [p.id for p in items]
    sb_prod_ids = (
        set(db.scalars(select(Storyboard.production_id).where(Storyboard.production_id.in_(prod_ids))))
        if prod_ids
        else set()
    )
    return [
        {
            "id": str(p.id),
            "title": p.title,
            "working_topic": p.working_topic,
            "state": p.state,
            "paused_reason": p.paused_reason,
            "has_storyboard": p.id in sb_prod_ids,
            "originality_score": float(p.originality_score) if p.originality_score is not None else None,
            "editorial_verdict": p.editorial_verdict,
            "estimated_cost_usd": float(p.estimated_cost_usd),
            "contains_synthetic_media": p.contains_synthetic_media,
            "final_video_asset_id": str(p.final_video_asset_id) if p.final_video_asset_id else None,
            "youtube_url": p.published_url,
            "updated_at": p.updated_at.isoformat(),
        }
        for p in items
    ]


@router.post("/{production_id}/stage-one")
def submit_stage_one_review(
    production_id: UUID,
    payload: StageOneDecisionRequest,
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> dict:
    """Stage 1 Gate: Owner approves finished Short for private upload, requests revisions, or rejects."""
    prod = db.scalar(
        select(Production).where(Production.id == production_id, Production.owner_user_id == owner.user_id)
    )
    if prod is None:
        raise HTTPException(status_code=404, detail="Production not found.")
    if prod.state != ProductionState.AWAITING_PRODUCTION_APPROVAL.value:
        raise HTTPException(
            status_code=409,
            detail=f"Production must be in AWAITING_PRODUCTION_APPROVAL (currently {prod.state}).",
        )

    if payload.contains_synthetic_media is not None:
        prod.contains_synthetic_media = payload.contains_synthetic_media
    if payload.made_for_kids is not None:
        prod.made_for_kids = payload.made_for_kids
    if payload.sponsorship_disclosure is not None:
        prod.sponsorship_disclosure = payload.sponsorship_disclosure

    approval = ApprovalEvent(
        owner_user_id=owner.user_id,
        production_id=prod.id,
        stage="production",
        decision=payload.decision,
        notes=payload.notes,
        reviewed_snapshot={
            "final_video_asset_id": str(prod.final_video_asset_id) if prod.final_video_asset_id else None,
            "proposed_title": prod.proposed_youtube_title,
            "contains_synthetic_media": prod.contains_synthetic_media,
            "made_for_kids": prod.made_for_kids,
        },
    )
    db.add(approval)

    if payload.decision == "approved":
        target = ProductionState.APPROVED_FOR_UPLOAD
    elif payload.decision == "revision_requested":
        target = ProductionState(payload.revision_target_stage)
    else:
        target = ProductionState.CANCELLED

    validate_transition(prod.state, target)
    prod.previous_state = prod.state
    prod.state = target.value

    db.add(
        AuditLog(
            owner_user_id=owner.user_id,
            actor="owner",
            action=f"stage_one_{payload.decision}",
            resource_type="production",
            resource_id=str(prod.id),
            details={"approval_id": str(approval.id), "target_state": target.value},
        )
    )
    db.commit()

    enqueued_job_id: str | None = None
    if payload.decision == "revision_requested":
        job_type = (
            "rebuild_edit"
            if target in {ProductionState.AUDIO_PRODUCTION, ProductionState.VIDEO_EDITING}
            else "run_pipeline"
        )
        job = PostgresJobQueue(db).enqueue(
            owner_user_id=owner.user_id,
            production_id=prod.id,
            job_type=job_type,
            payload={
                "use_mock": payload.use_mock,
                "revision_notes": payload.notes.strip(),
            },
        )
        enqueued_job_id = str(job.id)

    return {"approval_id": str(approval.id), "state": prod.state, "job_id": enqueued_job_id}


@router.post("/{production_id}/stage-two")
def submit_stage_two_publication_approval(
    production_id: UUID,
    payload: StageTwoDecisionRequest,
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> dict:
    """Stage 2 Gate: Owner explicitly authorizes public publication after inspecting private YouTube upload."""
    prod = db.scalar(
        select(Production).where(Production.id == production_id, Production.owner_user_id == owner.user_id)
    )
    if prod is None:
        raise HTTPException(status_code=404, detail="Production not found.")
    if prod.state != ProductionState.AWAITING_PUBLICATION_APPROVAL.value:
        raise HTTPException(
            status_code=409,
            detail=f"Production must be in AWAITING_PUBLICATION_APPROVAL (currently {prod.state}).",
        )

    approval = ApprovalEvent(
        owner_user_id=owner.user_id,
        production_id=prod.id,
        stage="publication",
        decision=payload.decision,
        notes=payload.notes,
        reviewed_snapshot={
            "proposed_title": prod.proposed_youtube_title,
            "contains_synthetic_media": prod.contains_synthetic_media,
        },
    )
    db.add(approval)

    target = ProductionState.PUBLICATION_APPROVED if payload.decision == "approved" else ProductionState.CANCELLED
    validate_transition(prod.state, target)
    prod.previous_state = prod.state
    prod.state = target.value

    db.add(
        AuditLog(
            owner_user_id=owner.user_id,
            actor="owner",
            action=f"stage_two_{payload.decision}",
            resource_type="production",
            resource_id=str(prod.id),
            details={"approval_id": str(approval.id), "target_state": target.value},
        )
    )
    db.commit()
    return {"approval_id": str(approval.id), "state": prod.state}
