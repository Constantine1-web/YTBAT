"""Health check and system readiness endpoints."""

from datetime import datetime, timezone
import logging
import shutil

from fastapi import APIRouter, Depends
from sqlalchemy import case, func, select, text
from sqlalchemy.orm import Session

logger = logging.getLogger("ytbat.health")

from app.config import Settings, get_settings
from app.core.auth import AuthenticatedOwner, get_current_owner
from app.cost.engine import CostEngine
from app.db.models import AuditLog, Production, ProductionJob
from app.db.session import get_db
from app.schemas.common import HealthResponse, JobOut, OverviewStats

router = APIRouter(tags=["system"])


@router.get("/health", response_model=HealthResponse)
def health_check(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> HealthResponse:
    db_status = "ok"
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        logger.warning("Health check database probe failed: %s", type(exc).__name__)
        db_status = "error: database unavailable"

    return HealthResponse(
        status="ok" if db_status == "ok" else "degraded",
        app_name=settings.app_name,
        app_env=settings.app_env,
        database=db_status,
        ffmpeg_available=shutil.which(settings.ffmpeg_bin) is not None,
        ffprobe_available=shutil.which(settings.ffprobe_bin) is not None,
        timestamp=datetime.now(timezone.utc),
    )


@router.get("/overview", response_model=OverviewStats)
def get_overview(
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> OverviewStats:
    row = db.execute(
        select(
            func.count(Production.id),
            func.coalesce(func.sum(case((Production.final_video_asset_id.is_not(None), 1), else_=0)), 0),
            func.coalesce(func.sum(case((Production.state == "PUBLISHED", 1), else_=0)), 0),
            func.coalesce(
                func.sum(
                    case(
                        (
                            Production.state.in_(
                                [
                                    "AWAITING_OWNER_ACTION",
                                    "AWAITING_PRODUCTION_APPROVAL",
                                    "AWAITING_PUBLICATION_APPROVAL",
                                ]
                            ),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ),
            func.coalesce(
                func.sum(
                    case(
                        (
                            Production.state.in_(
                                [
                                    "RESEARCHING",
                                    "EDITORIAL_EVALUATION",
                                    "SCRIPT_DEVELOPMENT",
                                    "STORYBOARD_GENERATION",
                                    "MEDIA_GENERATION",
                                    "AUDIO_PRODUCTION",
                                    "VIDEO_EDITING",
                                    "QUALITY_ASSURANCE",
                                    "YOUTUBE_PROCESSING",
                                ]
                            ),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ),
        ).where(Production.owner_user_id == owner.user_id)
    ).one()

    total_productions = int(row[0] or 0)
    completed_videos = int(row[1] or 0)
    published_shorts = int(row[2] or 0)
    awaiting_approval = int(row[3] or 0)
    active_productions = int(row[4] or 0)
    failed_jobs = db.scalar(
        select(func.count(ProductionJob.id)).where(
            ProductionJob.owner_user_id == owner.user_id,
            ProductionJob.status == "failed",
        )
    ) or 0

    cost_engine = CostEngine(db)
    budget = cost_engine.get_or_create_budget_settings(owner.user_id)
    monthly_spend = float(cost_engine.get_monthly_spend_usd(owner.user_id))

    logs = list(
        db.scalars(
            select(AuditLog)
            .where(AuditLog.owner_user_id == owner.user_id)
            .order_by(AuditLog.created_at.desc())
            .limit(12)
        )
    )
    recent_activity = [
        {
            "id": str(log.id),
            "actor": log.actor,
            "action": log.action,
            "resource_type": log.resource_type,
            "resource_id": log.resource_id,
            "details": log.details,
            "created_at": log.created_at.isoformat(),
        }
        for log in logs
    ]

    return OverviewStats(
        total_productions=total_productions,
        completed_videos=completed_videos,
        published_shorts=published_shorts,
        awaiting_approval=awaiting_approval,
        active_productions=active_productions,
        failed_jobs=failed_jobs,
        monthly_expenditure_usd=round(monthly_spend, 4),
        monthly_budget_usd=float(budget.monthly_budget_usd),
        recent_activity=recent_activity,
    )


@router.get("/jobs", response_model=list[JobOut])
def list_jobs(
    status_filter: str | None = None,
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> list[JobOut]:
    stmt = select(ProductionJob).where(ProductionJob.owner_user_id == owner.user_id)
    if status_filter:
        stmt = stmt.where(ProductionJob.status == status_filter)
    jobs = list(db.scalars(stmt.order_by(ProductionJob.created_at.desc()).limit(100)))
    return [JobOut.model_validate(j) for j in jobs]
