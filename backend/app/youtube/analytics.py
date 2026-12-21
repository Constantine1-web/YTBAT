"""YouTube video performance sync and cost-efficiency analytics."""

from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

from googleapiclient.discovery import build
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Production, VideoAnalyticsSnapshot
from app.youtube.oauth import YouTubeOAuthManager


class YouTubeAnalyticsService:
    """Syncs public video statistics and computes cost-vs-engagement insights."""

    def __init__(self, db: Session):
        self.db = db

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

        stats_by_id: dict[str, dict] = {}
        if use_mock:
            for idx, prod in enumerate(published, start=1):
                stats_by_id[prod.published_youtube_id] = {
                    "viewCount": 1200 * idx,
                    "likeCount": 85 * idx,
                    "commentCount": 12 * idx,
                }
        else:
            creds = YouTubeOAuthManager(self.db).get_credentials(owner_user_id)
            yt = build("youtube", "v3", credentials=creds)
            ids = [p.published_youtube_id for p in published if p.published_youtube_id]
            resp = yt.videos().list(part="statistics", id=",".join(ids)).execute()
            for item in resp.get("items", []):
                stats_by_id[item["id"]] = item.get("statistics", {})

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
                avg_view_duration_sec=Decimal(str(st.get("avgViewDurationSec", 38.0))) if "avgViewDurationSec" in st else None,
                avg_view_percentage=Decimal(str(st.get("avgViewPercentage", 76.5))) if "avgViewPercentage" in st else None,
                captured_at=now,
            )
            self.db.add(snap)
            snapshots.append(snap)

        self.db.commit()
        for s in snapshots:
            self.db.refresh(s)
        return snapshots
