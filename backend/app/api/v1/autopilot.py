"""Autopilot Studio API: 1-click AI topic + script pitching and unified Command Studio inbox."""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import AuthenticatedOwner, get_current_owner
from app.core.rate_limit import rate_limit_owner
from app.workers.autopilot_scheduler import AutopilotScheduleUpdate
from app.db.models import (
    AuditLog,
    ChannelProfile,
    ContentIdea,
    Production,
    ResearchSource,
    ScriptVersion,
    Storyboard,
)
from app.db.session import get_db
from app.queue.postgres_queue import PostgresJobQueue

router = APIRouter(prefix="/autopilot", tags=["autopilot"])

ACTIVE_RUN_STATES = {
    "IDEA_CREATED",
    "RESEARCHING",
    "EDITORIAL_EVALUATION",
    "SCRIPT_DEVELOPMENT",
    "STORYBOARD_GENERATION",
    "MEDIA_GENERATION",
    "AUDIO_PRODUCTION",
    "VIDEO_EDITING",
    "QUALITY_ASSURANCE",
}


class AutopilotPitchRequest(BaseModel):
    seed_theme: str = Field(default="", max_length=300)
    pause_at_script: bool = False
    output_format: str = Field(default="shorts_9x16", pattern="^(shorts_9x16|longform_16x9)$")
    target_duration_sec: int | None = Field(default=None, ge=15, le=1800)
    use_mock: bool = False


def _serialize_pitch_cards_batch(db: Session, prods: list[Production]) -> dict[str, dict[str, Any]]:
    """Serialize productions using 3 batched IN queries instead of 3*N sequential round-trips."""
    if not prods:
        return {}
    prod_ids = [p.id for p in prods]

    scripts_by_prod: dict[Any, ScriptVersion] = {}
    for s in db.scalars(
        select(ScriptVersion)
        .where(ScriptVersion.production_id.in_(prod_ids), ScriptVersion.is_active.is_(True))
        .order_by(ScriptVersion.version_number.desc())
    ):
        if s.production_id not in scripts_by_prod:
            scripts_by_prod[s.production_id] = s

    sources_by_prod: dict[Any, list[ResearchSource]] = {}
    for src in db.scalars(select(ResearchSource).where(ResearchSource.production_id.in_(prod_ids))):
        bucket = sources_by_prod.setdefault(src.production_id, [])
        if len(bucket) < 5:
            bucket.append(src)

    sb_by_prod: dict[Any, Storyboard] = {}
    for sb in db.scalars(
        select(Storyboard)
        .where(Storyboard.production_id.in_(prod_ids))
        .order_by(Storyboard.version_number.desc())
    ):
        if sb.production_id not in sb_by_prod:
            sb_by_prod[sb.production_id] = sb

    result: dict[str, dict[str, Any]] = {}
    for prod in prods:
        script = scripts_by_prod.get(prod.id)
        sources = sources_by_prod.get(prod.id, [])
        sb = sb_by_prod.get(prod.id)
        result[str(prod.id)] = {
            "id": str(prod.id),
            "title": prod.title,
            "working_topic": prod.working_topic,
            "state": prod.state,
            "output_format": prod.output_format or "shorts_9x16",
            "paused_reason": prod.paused_reason,
            "originality_score": float(prod.originality_score) if prod.originality_score is not None else None,
            "editorial_verdict": prod.editorial_verdict,
            "proposed_youtube_title": prod.proposed_youtube_title or prod.title,
            "estimated_cost_usd": float(prod.estimated_cost_usd),
            "actual_duration_sec": float(prod.actual_duration_sec) if prod.actual_duration_sec is not None else None,
            "final_video_asset_id": str(prod.final_video_asset_id) if prod.final_video_asset_id else None,
            "thumbnail_asset_id": str(prod.thumbnail_asset_id) if prod.thumbnail_asset_id else None,
            "music_asset_id": str(prod.music_asset_id) if prod.music_asset_id else None,
            "has_storyboard": sb is not None,
            "has_script": script is not None,
            "last_error": prod.last_error,
            "published_url": prod.published_url,
            "updated_at": prod.updated_at.isoformat(),
            "script": (
                {
                    "id": str(script.id),
                    "version_number": script.version_number,
                    "hook": script.hook,
                    "context": script.context,
                    "development": script.development,
                    "supporting_facts": script.supporting_facts,
                    "conclusion": script.conclusion,
                    "full_narration": script.full_narration,
                    "estimated_duration_sec": float(script.estimated_duration_sec),
                }
                if script is not None
                else None
            ),
            "sources": [
                {
                    "id": str(s.id),
                    "title": s.title,
                    "url": s.url,
                    "source_tier": s.source_tier,
                    "credibility_score": float(s.credibility_score),
                }
                for s in sources
            ],
        }
    return result


@router.get("/inbox")
def get_autopilot_inbox(
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Unified owner inbox grouping Scripts to Approve, Shorts Ready for Upload, Active Runs, and Suggestions."""
    channel = db.scalar(select(ChannelProfile).where(ChannelProfile.owner_user_id == owner.user_id))
    productions = list(
        db.scalars(
            select(Production)
            .where(Production.owner_user_id == owner.user_id)
            .order_by(Production.updated_at.desc())
            .limit(30)
        )
    )
    ideas = list(
        db.scalars(
            select(ContentIdea)
            .where(ContentIdea.owner_user_id == owner.user_id, ContentIdea.status == "draft")
            .order_by(ContentIdea.created_at.desc())
            .limit(10)
        )
    )

    visible_prods = [p for p in productions if p.state != "CANCELLED"]
    cards_by_id = _serialize_pitch_cards_batch(db, visible_prods)

    scripts_to_approve: list[dict[str, Any]] = []
    ready_for_upload: list[dict[str, Any]] = []
    youtube_review: list[dict[str, Any]] = []
    active_pipelines: list[dict[str, Any]] = []
    attention_needed: list[dict[str, Any]] = []

    for prod in visible_prods:
        card = cards_by_id[str(prod.id)]
        if prod.state == "AWAITING_OWNER_ACTION" and card["has_script"] and not card["has_storyboard"]:
            scripts_to_approve.append(card)
        elif prod.state == "AWAITING_PRODUCTION_APPROVAL":
            ready_for_upload.append(card)
        elif prod.state in {"APPROVED_FOR_UPLOAD", "UPLOADED_AS_PRIVATE", "YOUTUBE_PROCESSING", "AWAITING_PUBLICATION_APPROVAL", "PUBLICATION_APPROVED"}:
            youtube_review.append(card)
        elif prod.state in ACTIVE_RUN_STATES:
            active_pipelines.append(card)
        elif prod.state in {"AWAITING_OWNER_ACTION", "FAILED", "PAUSED", "BUDGET_EXCEEDED"}:
            attention_needed.append(card)

    return {
        "channel": (
            {
                "id": str(channel.id),
                "channel_name": channel.channel_name,
                "niche": channel.niche,
                "youtube_channel_title": channel.youtube_channel_title,
                "default_duration_target_sec": channel.default_duration_target_sec,
            }
            if channel
            else None
        ),
        "scripts_to_approve": scripts_to_approve,
        "ready_for_upload": ready_for_upload,
        "youtube_review": youtube_review,
        "active_pipelines": active_pipelines,
        "attention_needed": attention_needed,
        "suggested_ideas": [
            {
                "id": str(i.id),
                "title": i.title,
                "topic": i.topic,
                "editorial_angle": i.editorial_angle,
                "source_type": i.source_type,
                "audience_interest_score": float(i.audience_interest_score) if i.audience_interest_score else None,
            }
            for i in ideas
        ],
    }


@router.post("/pitch", status_code=status.HTTP_201_CREATED, dependencies=[Depends(rate_limit_owner("autopilot_pitch", 12, 60))])
def pitch_next_short(
    payload: AutopilotPitchRequest | None = None,
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Immediately create a Short production and enqueue autonomous research/script/media/render work."""
    req = payload or AutopilotPitchRequest()
    channel = db.scalar(select(ChannelProfile).where(ChannelProfile.owner_user_id == owner.user_id))
    if channel is None:
        raise HTTPException(
            status_code=400,
            detail="Configure your YouTube channel profile in Onboarding before pitching Shorts.",
        )

    seed = req.seed_theme.strip()
    idea: ContentIdea | None = None
    discover_in_worker = False

    if seed:
        title = seed[:120]
        working_topic = seed
    else:
        idea = db.scalar(
            select(ContentIdea)
            .where(ContentIdea.owner_user_id == owner.user_id, ContentIdea.status == "draft")
            .order_by(ContentIdea.audience_interest_score.desc().nullslast(), ContentIdea.created_at.desc())
        )
        if idea is not None:
            idea.status = "in_production"
            title = idea.title
            working_topic = idea.topic
        else:
            title = f"Pitching {channel.niche} Short..."[:120]
            working_topic = f"Trending {channel.niche} Short"
            discover_in_worker = True

    from app.core.formats import (
        FORMAT_PROFILE_VERSION,
        clamp_duration_for_format,
        get_format_profile,
        serialize_format_snapshot,
        validate_duration_for_format,
    )

    fmt = get_format_profile(req.output_format)
    if req.target_duration_sec is not None:
        try:
            target_dur = validate_duration_for_format(req.target_duration_sec, fmt.format_id)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    else:
        target_dur = clamp_duration_for_format(
            channel.default_duration_target_sec
            if channel.default_output_format == fmt.format_id
            else fmt.default_duration_sec,
            fmt.format_id,
        )
    production = Production(
        owner_user_id=owner.user_id,
        channel_id=channel.id,
        idea_id=idea.id if idea is not None else None,
        title=title,
        working_topic=working_topic,
        state="IDEA_CREATED",
        output_format=fmt.format_id,
        format_profile_version=FORMAT_PROFILE_VERSION,
        format_config_snapshot=serialize_format_snapshot(fmt.format_id),
        renderer_metadata={},
        target_duration_sec=target_dur,
        contains_synthetic_media=channel.default_contains_synthetic_media,
        made_for_kids=channel.default_made_for_kids,
    )
    db.add(production)
    db.flush()

    db.add(
        AuditLog(
            owner_user_id=owner.user_id,
            actor="autopilot",
            action="autopilot_pitch_started",
            resource_type="production",
            resource_id=str(production.id),
            details={
                "idea_id": str(idea.id) if idea is not None else None,
                "title": production.title,
                "pause_at_script": req.pause_at_script,
                "discover_topic_in_worker": discover_in_worker,
            },
        )
    )
    db.commit()

    job = PostgresJobQueue(db).enqueue(
        owner_user_id=owner.user_id,
        production_id=production.id,
        job_type="run_pipeline",
        payload={
            "use_mock": req.use_mock,
            "autopilot": True,
            "pause_at_script": req.pause_at_script,
            "skip_storyboard_pause": not req.pause_at_script,
            "discover_topic_in_worker": discover_in_worker,
        },
        idempotency_key=f"autopilot:{production.id}",
    )
    return {
        "production_id": str(production.id),
        "idea_id": str(idea.id) if idea is not None else None,
        "title": production.title,
        "job_id": str(job.id),
        "state": production.state,
        "pause_at_script": req.pause_at_script,
        "discover_topic_in_worker": discover_in_worker,
    }


@router.get("/schedule")
def get_autopilot_schedule_settings(
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Inspect hands-free Autopilot script buffer settings and current ready/running buffer count."""
    from app.workers.autopilot_scheduler import get_autopilot_schedule

    cfg = get_autopilot_schedule(db, owner.user_id)
    buffered = list(
        db.scalars(
            select(Production.id).where(
                Production.owner_user_id == owner.user_id,
                Production.state.in_(
                    [
                        "IDEA_CREATED",
                        "RESEARCHING",
                        "EDITORIAL_EVALUATION",
                        "SCRIPT_DEVELOPMENT",
                        "AWAITING_OWNER_ACTION",
                    ]
                ),
            )
        )
    )
    return {**cfg, "current_script_buffer": len(buffered)}


@router.put("/schedule")
def update_autopilot_schedule_settings(
    payload: AutopilotScheduleUpdate,
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Configure autonomous daily/buffered pitch replenishment and scheduled-publish watcher."""
    from app.workers.autopilot_scheduler import (
        AutopilotScheduleConfig,
        get_autopilot_schedule,
        save_autopilot_schedule,
    )

    updates = payload.model_dump(exclude_unset=True, exclude_none=True)
    merged = {**get_autopilot_schedule(db, owner.user_id), **updates}
    cfg = AutopilotScheduleConfig(**merged)
    saved = save_autopilot_schedule(db, owner.user_id, cfg)
    return saved


@router.post("/tick")
def trigger_autopilot_maintenance_tick(
    force_replenish: bool = False,
    use_mock: bool = False,
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Run one Autopilot maintenance cycle (scheduled publish check, asset cleanup, buffer refill)."""
    from app.workers.autopilot_scheduler import AutopilotSchedulerWorker

    return AutopilotSchedulerWorker(db).run_maintenance_tick(
        owner_user_id=owner.user_id,
        use_mock=use_mock,
        force_replenish=force_replenish,
    )
