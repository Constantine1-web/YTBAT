"""Analytics and cost-efficiency API endpoints."""

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import AuthenticatedOwner, get_current_owner
from app.db.models import Production, VideoAnalyticsSnapshot
from app.db.session import get_db
from app.youtube.analytics import YouTubeAnalyticsService

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("")
def get_analytics_overview(
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> dict:
    productions = list(
        db.scalars(
            select(Production)
            .where(Production.owner_user_id == owner.user_id)
            .order_by(Production.created_at.desc())
        )
    )
    snapshots = list(
        db.scalars(
            select(VideoAnalyticsSnapshot)
            .where(VideoAnalyticsSnapshot.owner_user_id == owner.user_id)
            .order_by(VideoAnalyticsSnapshot.captured_at.desc())
        )
    )
    latest_by_prod: dict[str, VideoAnalyticsSnapshot] = {}
    for s in snapshots:
        pid = str(s.production_id)
        if pid not in latest_by_prod:
            latest_by_prod[pid] = s

    rows = []
    for p in productions:
        snap = latest_by_prod.get(str(p.id))
        rows.append(
            {
                "production_id": str(p.id),
                "title": p.title,
                "state": p.state,
                "originality_score": float(p.originality_score) if p.originality_score is not None else None,
                "cost_usd": float(p.actual_cost_usd or p.estimated_cost_usd),
                "views": snap.views if snap else 0,
                "likes": snap.likes if snap else 0,
                "comments": snap.comments if snap else 0,
                "avg_view_percentage": float(snap.avg_view_percentage) if snap and snap.avg_view_percentage else None,
                "youtube_url": p.published_url,
            }
        )
    return {"videos": rows}


@router.get("/insights")
def get_analytics_insights(
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> dict:
    """Expose performance-informed editorial feedback insights used by Content Director & Scriptwriter."""
    return YouTubeAnalyticsService(db).get_channel_performance_summary(owner.user_id)


@router.post("/sync")
def sync_youtube_analytics(
    use_mock: bool = False,
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> dict:
    snaps = YouTubeAnalyticsService(db).sync_published_stats(owner.user_id, use_mock=use_mock)
    return {"synced_count": len(snaps)}
