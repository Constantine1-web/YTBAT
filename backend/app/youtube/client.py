"""YouTube Data API v3 upload, processing monitoring, and server-gated two-stage publishing."""

from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol
from uuid import UUID

from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.core.exceptions import ApprovalRequiredError, InvalidTransitionError
from app.core.state_machine import ProductionState, validate_transition
from app.db.models import (
    ApprovalEvent,
    AuditLog,
    MediaAsset,
    Production,
    YouTubeUpload,
)
from app.providers.storage_r2 import get_storage_provider
from app.youtube.oauth import YouTubeOAuthManager


class YouTubeAPIClient(Protocol):
    def upload_private_video(
        self,
        video_path: str,
        title: str,
        description: str,
        tags: list[str],
        contains_synthetic_media: bool,
        made_for_kids: bool,
        thumbnail_path: str | None = None,
    ) -> dict:
        ...

    def get_processing_status(self, youtube_video_id: str) -> dict:
        ...

    def set_public_status(
        self,
        youtube_video_id: str,
        contains_synthetic_media: bool,
        made_for_kids: bool,
        publish_at: datetime | None = None,
    ) -> dict:
        ...


class MockYouTubeAPIClient:
    """Deterministic zero-network mock YouTube Data API v3 client for tests."""

    def __init__(self):
        self.uploads: list[dict] = []
        self.status_updates: list[dict] = []

    def upload_private_video(
        self,
        video_path: str,
        title: str,
        description: str,
        tags: list[str],
        contains_synthetic_media: bool,
        made_for_kids: bool,
        thumbnail_path: str | None = None,
    ) -> dict:
        vid_id = f"mock_yt_{len(self.uploads) + 1}"
        record = {
            "id": vid_id,
            "snippet": {"title": title, "description": description, "tags": tags},
            "status": {
                "privacyStatus": "private",
                "containsSyntheticMedia": contains_synthetic_media,
                "selfDeclaredMadeForKids": made_for_kids,
            },
            "thumbnail_uploaded": thumbnail_path is not None,
        }
        self.uploads.append(record)
        return record

    def get_processing_status(self, youtube_video_id: str) -> dict:
        return {
            "id": youtube_video_id,
            "processingDetails": {"processingStatus": "succeeded"},
            "status": {"privacyStatus": "private"},
        }

    def set_public_status(
        self,
        youtube_video_id: str,
        contains_synthetic_media: bool,
        made_for_kids: bool,
        publish_at: datetime | None = None,
    ) -> dict:
        status_block: dict = {
            "privacyStatus": "private" if publish_at is not None else "public",
            "containsSyntheticMedia": contains_synthetic_media,
            "selfDeclaredMadeForKids": made_for_kids,
        }
        if publish_at is not None:
            status_block["publishAt"] = publish_at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        payload = {"id": youtube_video_id, "status": status_block}
        self.status_updates.append(payload)
        return payload


class GoogleYouTubeAPIClient:
    """Official YouTube Data API v3 client using resumable uploads and OAuth credentials."""

    def __init__(self, credentials):
        self.youtube = build("youtube", "v3", credentials=credentials)

    def upload_private_video(
        self,
        video_path: str,
        title: str,
        description: str,
        tags: list[str],
        contains_synthetic_media: bool,
        made_for_kids: bool,
        thumbnail_path: str | None = None,
    ) -> dict:
        body = {
            "snippet": {
                "title": title[:100],
                "description": description[:5000],
                "tags": tags[:20],
                "categoryId": "27",  # Education / general configurable category
            },
            "status": {
                "privacyStatus": "private",
                "selfDeclaredMadeForKids": made_for_kids,
                "containsSyntheticMedia": contains_synthetic_media,
            },
        }
        media = MediaFileUpload(video_path, mimetype="video/mp4", chunksize=1024 * 1024 * 4, resumable=True)
        request = self.youtube.videos().insert(part="snippet,status", body=body, media_body=media)

        response = None
        while response is None:
            _status, response = request.next_chunk()

        vid_id = response["id"]
        thumb_ok = False
        if thumbnail_path and Path(thumbnail_path).exists():
            try:
                self.youtube.thumbnails().set(
                    videoId=vid_id,
                    media_body=MediaFileUpload(thumbnail_path, mimetype="image/png"),
                ).execute()
                thumb_ok = True
            except Exception:
                thumb_ok = False

        response["thumbnail_uploaded"] = thumb_ok
        return response

    def get_processing_status(self, youtube_video_id: str) -> dict:
        resp = (
            self.youtube.videos()
            .list(part="processingDetails,status", id=youtube_video_id)
            .execute()
        )
        items = resp.get("items", [])
        if not items:
            return {"id": youtube_video_id, "processingDetails": {"processingStatus": "processing"}}
        return items[0]

    def set_public_status(
        self,
        youtube_video_id: str,
        contains_synthetic_media: bool,
        made_for_kids: bool,
        publish_at: datetime | None = None,
    ) -> dict:
        # Must re-include containsSyntheticMedia & selfDeclaredMadeForKids because videos.update replaces status object.
        # Per YouTube Data API v3, scheduled videos MUST keep privacyStatus="private" alongside ISO-8601 UTC publishAt.
        status_block: dict = {
            "privacyStatus": "private" if publish_at is not None else "public",
            "selfDeclaredMadeForKids": made_for_kids,
            "containsSyntheticMedia": contains_synthetic_media,
        }
        if publish_at is not None:
            status_block["publishAt"] = publish_at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        body = {"id": youtube_video_id, "status": status_block}
        return self.youtube.videos().update(part="status", body=body).execute()


class YouTubeService:
    """Enforces two-stage human approval, idempotency, and private-to-public lifecycle."""

    def __init__(
        self,
        db: Session,
        settings: Settings | None = None,
        use_mock: bool = False,
        api_client: YouTubeAPIClient | None = None,
    ):
        self.db = db
        self.settings = settings or get_settings()
        self.use_mock = use_mock
        self.storage = get_storage_provider(self.settings)
        self._injected_client = api_client

    def _get_client(self, owner_user_id: UUID) -> YouTubeAPIClient:
        if self._injected_client is not None:
            return self._injected_client
        if self.use_mock:
            return MockYouTubeAPIClient()
        creds = YouTubeOAuthManager(self.db, self.settings).get_credentials(owner_user_id)
        return GoogleYouTubeAPIClient(creds)

    def _require_approval(self, production_id: UUID, stage: str) -> ApprovalEvent:
        approval = self.db.scalar(
            select(ApprovalEvent)
            .where(
                ApprovalEvent.production_id == production_id,
                ApprovalEvent.stage == stage,
                ApprovalEvent.decision == "approved",
            )
            .order_by(ApprovalEvent.created_at.desc())
        )
        if approval is None:
            raise ApprovalRequiredError(
                f"Cannot proceed: missing owner approval record for stage '{stage}'."
            )
        return approval

    def upload_private(self, production_id: UUID, owner_user_id: UUID) -> YouTubeUpload:
        """Upload approved final video as PRIVATE with idempotency protection."""
        production = self.db.get(Production, production_id)
        if production is None or production.owner_user_id != owner_user_id:
            raise ApprovalRequiredError("Production not found or unauthorized.")

        prod_approval = self._require_approval(production.id, "production")
        if production.state not in {
            ProductionState.APPROVED_FOR_UPLOAD.value,
            ProductionState.UPLOADED_AS_PRIVATE.value,
            ProductionState.YOUTUBE_PROCESSING.value,
        }:
            raise InvalidTransitionError(production.state, ProductionState.UPLOADED_AS_PRIVATE.value)

        idempotency_key = f"yt_upload:{production.id}:{prod_approval.id}"
        existing = self.db.scalar(
            select(YouTubeUpload).where(YouTubeUpload.idempotency_key == idempotency_key)
        )
        if existing is not None and existing.youtube_video_id:
            return existing

        if not production.final_video_asset_id:
            raise RuntimeError("Final video asset is missing.")
        video_asset = self.db.get(MediaAsset, production.final_video_asset_id)
        if video_asset is None:
            raise RuntimeError("Final video MediaAsset record not found.")

        video_path = self.storage.get_local_path(video_asset.storage_key)
        thumb_path = None
        if production.thumbnail_asset_id:
            t_asset = self.db.get(MediaAsset, production.thumbnail_asset_id)
            if t_asset is not None:
                thumb_path = self.storage.get_local_path(t_asset.storage_key)

        title = production.proposed_youtube_title or production.title
        description = production.proposed_youtube_description or production.working_topic
        tags = list(production.proposed_tags or [])

        upload_rec = existing or YouTubeUpload(
            owner_user_id=owner_user_id,
            production_id=production.id,
            production_approval_id=prod_approval.id,
            idempotency_key=idempotency_key,
            privacy_status="private",
            processing_status="uploading",
            contains_synthetic_media=production.contains_synthetic_media,
            made_for_kids=production.made_for_kids,
            submitted_title=title,
            submitted_description=description,
            submitted_tags=tags,
        )
        if existing is None:
            self.db.add(upload_rec)
            self.db.flush()

        client = self._get_client(owner_user_id)
        resp = client.upload_private_video(
            video_path=video_path,
            title=title,
            description=description,
            tags=tags,
            contains_synthetic_media=production.contains_synthetic_media,
            made_for_kids=production.made_for_kids,
            thumbnail_path=thumb_path,
        )

        vid_id = resp["id"]
        upload_rec.youtube_video_id = vid_id
        upload_rec.youtube_url = f"https://youtube.com/shorts/{vid_id}"
        upload_rec.processing_status = "processing"
        upload_rec.thumbnail_uploaded = bool(resp.get("thumbnail_uploaded", False))
        upload_rec.upload_response = resp
        upload_rec.uploaded_at = datetime.now(timezone.utc)

        validate_transition(production.state, ProductionState.UPLOADED_AS_PRIVATE)
        production.previous_state = production.state
        production.state = ProductionState.UPLOADED_AS_PRIVATE.value
        validate_transition(production.state, ProductionState.YOUTUBE_PROCESSING)
        production.previous_state = production.state
        production.state = ProductionState.YOUTUBE_PROCESSING.value

        self.db.add(
            AuditLog(
                owner_user_id=owner_user_id,
                actor="youtube_service",
                action="uploaded_private",
                resource_type="youtube_upload",
                resource_id=str(upload_rec.id),
                details={"youtube_video_id": vid_id, "contains_synthetic_media": production.contains_synthetic_media},
            )
        )
        self.db.commit()
        self.db.refresh(upload_rec)
        return upload_rec

    def poll_processing_status(self, production_id: UUID) -> YouTubeUpload:
        production = self.db.get(Production, production_id)
        if production is None:
            raise RuntimeError("Production not found.")
        upload_rec = self.db.scalar(
            select(YouTubeUpload)
            .where(YouTubeUpload.production_id == production_id)
            .order_by(YouTubeUpload.created_at.desc())
        )
        if upload_rec is None or not upload_rec.youtube_video_id:
            raise RuntimeError("No uploaded YouTube video found to poll.")

        client = self._get_client(production.owner_user_id)
        resp = client.get_processing_status(upload_rec.youtube_video_id)
        proc_status = str(
            resp.get("processingDetails", {}).get("processingStatus", "processing")
        ).lower()
        upload_rec.processing_response = resp
        upload_rec.processing_status = proc_status

        if proc_status == "succeeded":
            if production.state in {
                ProductionState.UPLOADED_AS_PRIVATE.value,
                ProductionState.YOUTUBE_PROCESSING.value,
            }:
                validate_transition(production.state, ProductionState.AWAITING_PUBLICATION_APPROVAL)
                production.previous_state = production.state
                production.state = ProductionState.AWAITING_PUBLICATION_APPROVAL.value
        elif proc_status in {"failed", "terminated"}:
            upload_rec.last_error = f"YouTube processing ended with '{proc_status}'."
            production.previous_state = production.state
            production.state = ProductionState.FAILED.value
            production.last_error = upload_rec.last_error

        self.db.commit()
        self.db.refresh(upload_rec)
        return upload_rec

    def publish_public(
        self,
        production_id: UUID,
        owner_user_id: UUID,
        publish_at: datetime | None = None,
    ) -> YouTubeUpload:
        """Server-enforced Stage 2 publication gate (immediate public OR scheduled future publishAt slot)."""
        production = self.db.get(Production, production_id)
        if production is None or production.owner_user_id != owner_user_id:
            raise ApprovalRequiredError("Production not found or unauthorized.")

        # Enforce BOTH mandatory human approval stages on the server
        self._require_approval(production.id, "production")
        pub_approval = self._require_approval(production.id, "publication")

        now = datetime.now(timezone.utc)
        scheduled_utc: datetime | None = None
        if publish_at is not None:
            scheduled_utc = (
                publish_at.replace(tzinfo=timezone.utc)
                if publish_at.tzinfo is None
                else publish_at.astimezone(timezone.utc)
            )
            if (scheduled_utc - now).total_seconds() < 60:
                raise ValueError("Scheduled publish_at must be at least 1 minute in the future (UTC).")

        upload_rec = self.db.scalar(
            select(YouTubeUpload)
            .where(YouTubeUpload.production_id == production.id)
            .order_by(YouTubeUpload.created_at.desc())
        )
        if upload_rec is None or not upload_rec.youtube_video_id:
            raise ApprovalRequiredError("Cannot publish: private YouTube upload has not occurred.")
        if upload_rec.processing_status != "succeeded":
            raise InvalidTransitionError(production.state, ProductionState.PUBLISHED.value)

        if production.state == ProductionState.AWAITING_PUBLICATION_APPROVAL.value:
            validate_transition(production.state, ProductionState.PUBLICATION_APPROVED)
            production.previous_state = production.state
            production.state = ProductionState.PUBLICATION_APPROVED.value

        target_state = ProductionState.SCHEDULED if scheduled_utc is not None else ProductionState.PUBLISHED
        if production.state != ProductionState.PUBLICATION_APPROVED.value:
            raise InvalidTransitionError(production.state, target_state.value)

        client = self._get_client(owner_user_id)
        resp = client.set_public_status(
            youtube_video_id=upload_rec.youtube_video_id,
            contains_synthetic_media=upload_rec.contains_synthetic_media,
            made_for_kids=upload_rec.made_for_kids,
            publish_at=scheduled_utc,
        )

        upload_rec.publication_approval_id = pub_approval.id
        upload_rec.processing_response = {**upload_rec.processing_response, "publish_update": resp}

        if scheduled_utc is not None:
            upload_rec.privacy_status = "private"
            upload_rec.scheduled_publish_at = scheduled_utc
            upload_rec.published_at = None
            validate_transition(production.state, ProductionState.SCHEDULED)
            production.previous_state = production.state
            production.state = ProductionState.SCHEDULED.value
            production.published_youtube_id = upload_rec.youtube_video_id
            production.published_url = upload_rec.youtube_url
            audit_action = "scheduled_public"
            audit_details = {
                "youtube_video_id": upload_rec.youtube_video_id,
                "publication_approval_id": str(pub_approval.id),
                "scheduled_publish_at": scheduled_utc.isoformat(),
            }
        else:
            upload_rec.privacy_status = "public"
            upload_rec.scheduled_publish_at = None
            upload_rec.published_at = now
            validate_transition(production.state, ProductionState.PUBLISHED)
            production.previous_state = production.state
            production.state = ProductionState.PUBLISHED.value
            production.published_youtube_id = upload_rec.youtube_video_id
            production.published_url = upload_rec.youtube_url
            production.published_at = now
            audit_action = "published_public"
            audit_details = {
                "youtube_video_id": upload_rec.youtube_video_id,
                "publication_approval_id": str(pub_approval.id),
            }

        self.db.add(
            AuditLog(
                owner_user_id=owner_user_id,
                actor="owner",
                action=audit_action,
                resource_type="youtube_upload",
                resource_id=str(upload_rec.id),
                details=audit_details,
            )
        )
        self.db.commit()
        self.db.refresh(upload_rec)
        return upload_rec
