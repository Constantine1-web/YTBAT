"""YouTube video performance sync, retention analytics, and editorial feedback loop."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any
from uuid import UUID

from googleapiclient.discovery import build
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Production, ScriptVersion, VideoAnalyticsSnapshot
from app.youtube.oauth import YouTubeOAuthManager


class YouTubeAnalyticsService:
    """Syncs YouTube Data + optional Analytics v2 retention stats and feeds insights into ideation/scripting."""

    def __init__(self, db: Session):
        self.db = db

    def _fetch_retention_by_video(self, creds, video_ids: list[str]) -> dict[str, dict[str, float]]:
        """Query optional YouTube Analytics API v2 for averageViewDuration & averageViewPercentage.

        Gracefully returns {} when yt-analytics.readonly scope or YouTube Analytics API is not enabled.
        """
        if not video_ids:
            return {}
        try:
            yta = build("youtubeAnalytics", "v2", credentials=creds)
            end_date = datetime.now(timezone.utc).date()
            start_date = end_date - timedelta(days=365)
            resp = (
                yta.reports()
                .query(
                    ids="channel==MINE",
                    startDate=start_date.isoformat(),
                    endDate=end_date.isoformat(),
                    metrics="averageViewDuration,averageViewPercentage",
                    dimensions="video",
                    filters=f"video=={','.join(video_ids[:50])}",
                )
                .execute()
            )
            retention: dict[str, dict[str, float]] = {}
            for row in resp.get("rows", []):
                if len(row) >= 3:
                    vid_id = str(row[0])
                    retention[vid_id] = {
                        "avgViewDurationSec": float(row[1]),
                        "avgViewPercentage": float(row[2]),
                    }
            return retention
        except Exception:
            return {}

    def sync_published_stats(self, owner_user_id: UUID, use_mock: bool = False) -> list[VideoAnalyticsSnapshot]:
        published = list(
            self.db.scalars(
                select(Production).where(
                    Production.owner_user_id == owner_user_id,
                    Production.state == "PUBLISHED",
                    Production.published_youtube_id.is_not(None),
                )
            )
        )
        snapshots: list[VideoAnalyticsSnapshot] = []
        if not published:
            return snapshots

        stats_by_id: dict[str, dict[str, Any]] = {}
        if use_mock:
            for idx, prod in enumerate(published, start=1):
                stats_by_id[prod.published_youtube_id] = {
                    "viewCount": 1200 * idx,
                    "likeCount": 85 * idx,
                    "commentCount": 12 * idx,
                    "avgViewDurationSec": round(34.0 + idx * 3.5, 2),
                    "avgViewPercentage": round(min(98.0, 68.0 + idx * 6.5), 2),
                }
        else:
            creds = YouTubeOAuthManager(self.db).get_credentials(owner_user_id)
            yt = build("youtube", "v3", credentials=creds)
            ids = [p.published_youtube_id for p in published if p.published_youtube_id]
            resp = yt.videos().list(part="statistics", id=",".join(ids)).execute()
            for item in resp.get("items", []):
                stats_by_id[item["id"]] = dict(item.get("statistics", {}))

            # Optional YouTube Analytics API v2 retention lookup (falls back seamlessly to Data API stats)
            retention_map = self._fetch_retention_by_video(creds, ids)
            for vid_id, ret in retention_map.items():
                stats_by_id.setdefault(vid_id, {}).update(ret)

        now = datetime.now(timezone.utc)
        for prod in published:
            st = stats_by_id.get(prod.published_youtube_id, {})
            snap = VideoAnalyticsSnapshot(
                owner_user_id=owner_user_id,
                production_id=prod.id,
                youtube_video_id=prod.published_youtube_id,
                views=int(st.get("viewCount", 0)),
                likes=int(st.get("likeCount", 0)),
                comments=int(st.get("commentCount", 0)),
                avg_view_duration_sec=(
                    Decimal(str(st["avgViewDurationSec"])) if "avgViewDurationSec" in st else None
                ),
                avg_view_percentage=(
                    Decimal(str(st["avgViewPercentage"])) if "avgViewPercentage" in st else None
                ),
                captured_at=now,
            )
            self.db.add(snap)
            snapshots.append(snap)

        self.db.commit()
        for s in snapshots:
            self.db.refresh(s)
        return snapshots

    def get_channel_performance_summary(self, owner_user_id: UUID, limit: int = 4) -> dict[str, Any]:
        """Summarize top-performing and underperforming published Shorts to inform future ideation & hooks."""
        snapshots = list(
            self.db.scalars(
                select(VideoAnalyticsSnapshot)
                .where(VideoAnalyticsSnapshot.owner_user_id == owner_user_id)
                .order_by(VideoAnalyticsSnapshot.captured_at.desc())
            )
        )
        if not snapshots:
            return {
                "has_data": False,
                "top_performers": [],
                "underperformers": [],
                "insights": "No published analytics snapshots yet; focus on crisp pattern-interrupt hooks and clear storytelling.",
            }

        latest_by_prod: dict[UUID, VideoAnalyticsSnapshot] = {}
        for snap in snapshots:
            if snap.production_id not in latest_by_prod:
                latest_by_prod[snap.production_id] = snap

        records: list[dict[str, Any]] = []
        for prod_id, snap in latest_by_prod.items():
            prod = self.db.get(Production, prod_id)
            if prod is None:
                continue
            script = self.db.scalar(
                select(ScriptVersion).where(
                    ScriptVersion.production_id == prod.id,
                    ScriptVersion.is_active.is_(True),
                )
            )
            views = int(snap.views or 0)
            likes = int(snap.likes or 0)
            like_ratio = round((likes / views) * 100.0, 2) if views > 0 else 0.0
            avg_pct = float(snap.avg_view_percentage) if snap.avg_view_percentage is not None else None
            # Composite score combines views, like ratio, and retention when available
            score = views * (1.0 + like_ratio / 15.0) * (1.0 + (avg_pct or 65.0) / 100.0)
            records.append(
                {
                    "title": prod.proposed_youtube_title or prod.title,
                    "topic": prod.working_topic,
                    "hook": (script.hook[:140] if script else ""),
                    "views": views,
                    "likes": likes,
                    "like_ratio_pct": like_ratio,
                    "avg_view_percentage": avg_pct,
                    "_score": score,
                }
            )

        if not records:
            return {
                "has_data": False,
                "top_performers": [],
                "underperformers": [],
                "insights": "No linked published videos found yet.",
            }

        records.sort(key=lambda r: r["_score"], reverse=True)
        top_count = 1 if len(records) == 1 else min(limit, max(1, (len(records) + 1) // 2))
        top = [{k: v for k, v in r.items() if k != "_score"} for r in records[:top_count]]
        under: list[dict[str, Any]] = []
        if len(records) >= 2:
            remaining = records[top_count:]
            under = [{k: v for k, v in r.items() if k != "_score"} for r in reversed(remaining[-limit:])]

        avg_views = round(sum(r["views"] for r in records) / len(records), 1)
        best = top[0]
        insights = (
            f"Channel benchmark across {len(records)} tracked Short(s): avg {avg_views} views. "
            f"Strongest performer: '{best['title']}' ({best['views']} views, {best['like_ratio_pct']}% like ratio"
            + (f", {best['avg_view_percentage']}% avg retention" if best["avg_view_percentage"] is not None else "")
            + "). Learn structural hook and pacing patterns from top performers WITHOUT cloning or repeating their topics."
        )
        return {
            "has_data": True,
            "top_performers": top,
            "underperformers": under,
            "insights": insights,
        }
