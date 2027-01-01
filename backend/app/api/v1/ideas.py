"""Content Planner API: topic creation, AI suggestions, and launching productions."""

from datetime import datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import AuthenticatedOwner, get_current_owner
from app.db.models import AuditLog, ChannelProfile, ContentIdea, Production
from app.db.session import get_db
from app.queue.postgres_queue import PostgresJobQueue
from app.workers.content_director import ContentDirectorWorker

router = APIRouter(prefix="/ideas", tags=["content-planner"])


class IdeaCreateRequest(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    topic: str = Field(min_length=3, max_length=1000)
    editorial_angle: str | None = Field(default=None, max_length=1000)


class IdeaSuggestRequest(BaseModel):
    seed_theme: str = Field(default="", max_length=300)
    count: int = Field(default=3, ge=1, le=6)
    use_mock: bool = False


class IdeaOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    channel_id: UUID
    title: str
    topic: str
    editorial_angle: str | None
    source_type: str
    status: str
    audience_interest_score: float | None
    originality_score: float | None
    editorial_verdict: str | None
    brief: dict[str, Any]
    rejection_reason: str | None
    created_at: datetime


class StartProductionResponse(BaseModel):
    production_id: UUID
    job_id: UUID
    state: str


def _require_channel(db: Session, owner_user_id: UUID) -> ChannelProfile:
    channel = db.scalar(select(ChannelProfile).where(ChannelProfile.owner_user_id == owner_user_id))
    if channel is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Configure your YouTube channel onboarding profile before creating content ideas.",
        )
    return channel


@router.get("", response_model=list[IdeaOut])
def list_ideas(
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> list[IdeaOut]:
    ideas = list(
        db.scalars(
            select(ContentIdea)
            .where(ContentIdea.owner_user_id == owner.user_id)
            .order_by(ContentIdea.created_at.desc())
        )
    )
    return [IdeaOut.model_validate(i) for i in ideas]


@router.post("", response_model=IdeaOut, status_code=status.HTTP_201_CREATED)
def create_idea(
    payload: IdeaCreateRequest,
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> IdeaOut:
    channel = _require_channel(db, owner.user_id)
    idea = ContentIdea(
        owner_user_id=owner.user_id,
        channel_id=channel.id,
        title=payload.title.strip(),
        topic=payload.topic.strip(),
        editorial_angle=payload.editorial_angle.strip() if payload.editorial_angle else None,
        source_type="manual",
        status="draft",
    )
    db.add(idea)
    db.commit()
    db.refresh(idea)
    return IdeaOut.model_validate(idea)


@router.post("/suggest", response_model=list[IdeaOut])
def suggest_ideas(
    payload: IdeaSuggestRequest,
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> list[IdeaOut]:
    channel = _require_channel(db, owner.user_id)
    director = ContentDirectorWorker(db, use_mock=payload.use_mock)
    created = director.suggest_topics(
        owner_user_id=owner.user_id,
        channel=channel,
        seed_theme=payload.seed_theme,
        count=payload.count,
    )
    return [IdeaOut.model_validate(i) for i in created]


@router.post("/{idea_id}/reject", response_model=IdeaOut)
def reject_idea(
    idea_id: UUID,
    reason: str = "Rejected by owner",
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> IdeaOut:
    idea = db.scalar(
        select(ContentIdea).where(ContentIdea.id == idea_id, ContentIdea.owner_user_id == owner.user_id)
    )
    if idea is None:
        raise HTTPException(status_code=404, detail="Content idea not found.")
    idea.status = "rejected"
    idea.rejection_reason = reason
    db.commit()
    db.refresh(idea)
    return IdeaOut.model_validate(idea)


@router.post("/{idea_id}/start-production", response_model=StartProductionResponse, status_code=status.HTTP_201_CREATED)
def start_production_from_idea(
    idea_id: UUID,
    use_mock: bool = False,
    autopilot: bool = False,
    pause_at_script: bool = False,
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> StartProductionResponse:
    channel = _require_channel(db, owner.user_id)
    idea = db.scalar(
        select(ContentIdea).where(ContentIdea.id == idea_id, ContentIdea.owner_user_id == owner.user_id)
    )
    if idea is None:
        raise HTTPException(status_code=404, detail="Content idea not found.")

    from app.core.formats import FORMAT_PROFILE_VERSION, clamp_duration_for_format, get_format_profile, serialize_format_snapshot

    fmt = get_format_profile(getattr(channel, "default_output_format", "shorts_9x16"))
    idea.status = "in_production"
    production = Production(
        owner_user_id=owner.user_id,
        channel_id=channel.id,
        idea_id=idea.id,
        title=idea.title,
        working_topic=idea.topic,
        state="IDEA_CREATED",
        output_format=fmt.format_id,
        format_profile_version=FORMAT_PROFILE_VERSION,
        format_config_snapshot=serialize_format_snapshot(fmt.format_id),
        renderer_metadata={},
        target_duration_sec=clamp_duration_for_format(channel.default_duration_target_sec, fmt.format_id),
        contains_synthetic_media=channel.default_contains_synthetic_media,
        made_for_kids=channel.default_made_for_kids,
    )
    db.add(production)
    db.flush()

    db.add(
        AuditLog(
            owner_user_id=owner.user_id,
            actor="owner",
            action="production_started",
            resource_type="production",
            resource_id=str(production.id),
            details={
                "idea_id": str(idea.id),
                "title": production.title,
                "autopilot": autopilot,
                "pause_at_script": pause_at_script,
            },
        )
    )
    db.commit()

    queue = PostgresJobQueue(db)
    job = queue.enqueue(
        owner_user_id=owner.user_id,
        production_id=production.id,
        job_type="run_pipeline",
        payload={
            "use_mock": use_mock,
            "autopilot": autopilot,
            "pause_at_script": pause_at_script,
            "skip_storyboard_pause": bool(autopilot and not pause_at_script),
        },
        idempotency_key=f"start:{production.id}",
    )
    return StartProductionResponse(production_id=production.id, job_id=job.id, state=production.state)
