"""YouTube OAuth connection, private upload, processing status polling, and gated public publishing."""

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Body, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import AuthenticatedOwner, get_current_owner
from app.core.rate_limit import rate_limit_owner
from app.db.models import OAuthCredential, YouTubeUpload
from app.db.session import get_db
from app.queue.postgres_queue import PostgresJobQueue
from app.youtube.analyzer import YouTubeChannelAnalyzer, get_latest_channel_analysis
from app.youtube.client import YouTubeService
from app.youtube.oauth import YouTubeOAuthManager

router = APIRouter(prefix="/youtube", tags=["youtube"])


class OAuthCallbackRequest(BaseModel):
    code: str
    state: str


class PublishRequest(BaseModel):
    publish_at: datetime | None = None


@router.get("/connection")
def get_youtube_connection(
    verify: bool = False,
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> dict:
    cred = db.scalar(
        select(OAuthCredential).where(
            OAuthCredential.owner_user_id == owner.user_id,
            OAuthCredential.provider == "youtube",
        )
    )
    if cred is None:
        return {
            "connected": False,
            "needs_reauth": False,
            "auth_error": None,
            "channel_id": None,
            "channel_title": None,
            "scopes": [],
            "latest_analysis": None,
        }

    needs_reauth = False
    auth_error: str | None = None
    if verify:
        try:
            YouTubeOAuthManager(db).get_credentials(owner.user_id, force_refresh=True)
        except Exception as exc:
            needs_reauth = True
            auth_error = (
                "YouTube OAuth refresh token expired or was revoked (common every 7 days in Testing mode). "
                "Click Reconnect YouTube to authorize again."
                if "invalid_grant" in str(exc).lower()
                else str(exc)[:220]
            )
            if "invalid_grant" in str(exc).lower():
                from app.core.notifications import send_alert_webhook

                send_alert_webhook(
                    "youtube_oauth_expired",
                    "YouTube Connection Expired",
                    "Stored OAuth refresh token expired or was revoked. Reconnect YouTube in YTBAT Studio.",
                    details={"channel_id": cred.channel_id},
                )

    return {
        "connected": True,
        "needs_reauth": needs_reauth,
        "auth_error": auth_error,
        "channel_id": cred.channel_id,
        "channel_title": cred.channel_title,
        "scopes": cred.scopes,
        "updated_at": cred.updated_at.isoformat(),
        "latest_analysis": get_latest_channel_analysis(db, owner.user_id),
    }


@router.get("/oauth/start", dependencies=[Depends(rate_limit_owner("youtube_oauth_start", 10, 60))])
def start_youtube_oauth(
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> dict:
    mgr = YouTubeOAuthManager(db)
    state = mgr.issue_oauth_state(owner.user_id)
    url = mgr.build_authorization_url(state=state)
    return {"authorization_url": url, "state": state}


@router.post("/oauth/callback")
def complete_youtube_oauth(
    payload: OAuthCallbackRequest,
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> dict:
    mgr = YouTubeOAuthManager(db)
    try:
        mgr.verify_and_consume_oauth_state(owner.user_id, payload.state)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    cred = mgr.exchange_code_and_store(owner.user_id, payload.code)
    analysis: dict | None = None
    try:
        analysis = YouTubeChannelAnalyzer(db).analyze(owner.user_id)
    except Exception:
        analysis = None
    return {
        "connected": True,
        "channel_id": cred.channel_id,
        "channel_title": cred.channel_title,
        "analysis": analysis,
    }


@router.post("/analyze-channel")
def analyze_connected_youtube_channel(
    use_mock: bool = False,
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> dict:
    """Analyze the synced YouTube channel and recent uploads to detect niche and suggest content directions."""
    try:
        analysis = YouTubeChannelAnalyzer(db, use_mock=use_mock).analyze(owner.user_id)
        return analysis
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/uploads")
def list_youtube_uploads(
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> list[dict]:
    uploads = list(
        db.scalars(
            select(YouTubeUpload)
            .where(YouTubeUpload.owner_user_id == owner.user_id)
            .order_by(YouTubeUpload.created_at.desc())
        )
    )
    return [
        {
            "id": str(u.id),
            "production_id": str(u.production_id),
            "youtube_video_id": u.youtube_video_id,
            "privacy_status": u.privacy_status,
            "processing_status": u.processing_status,
            "contains_synthetic_media": u.contains_synthetic_media,
            "made_for_kids": u.made_for_kids,
            "submitted_title": u.submitted_title,
            "youtube_url": u.youtube_url,
            "uploaded_at": u.uploaded_at.isoformat() if u.uploaded_at else None,
            "scheduled_publish_at": u.scheduled_publish_at.isoformat() if u.scheduled_publish_at else None,
            "published_at": u.published_at.isoformat() if u.published_at else None,
        }
        for u in uploads
    ]


@router.post("/productions/{production_id}/upload-private")
def upload_production_privately(
    production_id: UUID,
    use_mock: bool = False,
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> dict:
    service = YouTubeService(db, use_mock=use_mock)
    upload_rec = service.upload_private(production_id, owner.user_id)
    poll_job_id: str | None = None
    if upload_rec.processing_status != "succeeded":
        poll_job = PostgresJobQueue(db).enqueue(
            owner_user_id=owner.user_id,
            production_id=production_id,
            job_type="poll_youtube_processing",
            payload={"use_mock": use_mock},
        )
        poll_job_id = str(poll_job.id)
    return {
        "upload_id": str(upload_rec.id),
        "youtube_video_id": upload_rec.youtube_video_id,
        "privacy_status": upload_rec.privacy_status,
        "processing_status": upload_rec.processing_status,
        "youtube_url": upload_rec.youtube_url,
        "studio_url": f"https://studio.youtube.com/video/{upload_rec.youtube_video_id}/edit" if upload_rec.youtube_video_id else None,
        "poll_job_id": poll_job_id,
    }


@router.post("/productions/{production_id}/poll-processing")
def poll_youtube_processing(
    production_id: UUID,
    use_mock: bool = False,
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> dict:
    upload_rec = db.scalar(
        select(YouTubeUpload).where(
            YouTubeUpload.production_id == production_id,
            YouTubeUpload.owner_user_id == owner.user_id,
        )
    )
    if upload_rec is None:
        raise HTTPException(status_code=404, detail="Upload record not found.")
    updated = YouTubeService(db, use_mock=use_mock).poll_processing_status(production_id)
    return {
        "youtube_video_id": updated.youtube_video_id,
        "processing_status": updated.processing_status,
        "privacy_status": updated.privacy_status,
    }


@router.post("/productions/{production_id}/publish")
def publish_production_publicly(
    production_id: UUID,
    use_mock: bool = False,
    payload: PublishRequest | None = Body(default=None),
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> dict:
    """Explicit Stage 2 server-gated public publish (or future scheduled publishAt) endpoint."""
    service = YouTubeService(db, use_mock=use_mock)
    try:
        published = service.publish_public(
            production_id,
            owner.user_id,
            publish_at=payload.publish_at if payload else None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {
        "youtube_video_id": published.youtube_video_id,
        "privacy_status": published.privacy_status,
        "youtube_url": published.youtube_url,
        "scheduled_publish_at": published.scheduled_publish_at.isoformat() if published.scheduled_publish_at else None,
        "published_at": published.published_at.isoformat() if published.published_at else None,
    }


@router.get("/calendar")
def get_publishing_calendar(
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> dict:
    """Return scheduled release calendar, private ready items, recent drops, and recommended peak slots."""
    from app.db.models import Production
    from app.youtube.algorithm_intel import ChannelAlgorithmAdvisor

    uploads = list(
        db.scalars(
            select(YouTubeUpload)
            .where(YouTubeUpload.owner_user_id == owner.user_id)
            .order_by(YouTubeUpload.created_at.desc())
            .limit(40)
        )
    )
    scheduled: list[dict] = []
    private_ready: list[dict] = []
    published: list[dict] = []

    for u in uploads:
        entry = {
            "id": str(u.id),
            "production_id": str(u.production_id),
            "title": u.submitted_title,
            "youtube_video_id": u.youtube_video_id,
            "youtube_url": u.youtube_url,
            "privacy_status": u.privacy_status,
            "processing_status": u.processing_status,
            "scheduled_publish_at": u.scheduled_publish_at.isoformat() if u.scheduled_publish_at else None,
            "published_at": u.published_at.isoformat() if u.published_at else None,
        }
        if u.scheduled_publish_at and u.privacy_status != "public":
            scheduled.append(entry)
        elif u.privacy_status == "public":
            published.append(entry)
        else:
            private_ready.append(entry)

    scheduled.sort(key=lambda x: x["scheduled_publish_at"] or "")
    advisor = ChannelAlgorithmAdvisor(db)
    return {
        "scheduled": scheduled,
        "private_ready": private_ready,
        "published": published,
        "recommended_peak_slots": advisor.recommend_peak_publish_slots(owner.user_id, count=4),
        "dna_summary": advisor.analyze_channel_dna(owner.user_id).get("summary"),
    }
