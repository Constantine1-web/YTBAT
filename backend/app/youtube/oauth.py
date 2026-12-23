"""Google OAuth 2.0 flow and encrypted token persistence for YouTube Data API v3."""

from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode
from uuid import UUID

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.core.security import decrypt_secret, encrypt_secret
from app.db.models import AuditLog, ChannelProfile, OAuthCredential

YOUTUBE_OAUTH_SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/youtube.force-ssl",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
]


class YouTubeOAuthManager:
    """Manages minimal-scope YouTube OAuth 2.0 authorization and encrypted refresh tokens."""

    def __init__(self, db: Session, settings: Settings | None = None):
        self.db = db
        self.settings = settings or get_settings()

    def build_authorization_url(self, state: str) -> str:
        if not self.settings.youtube_client_id or not self.settings.youtube_redirect_uri:
            raise RuntimeError("YOUTUBE_CLIENT_ID and YOUTUBE_REDIRECT_URI must be configured.")
        params = {
            "client_id": self.settings.youtube_client_id,
            "redirect_uri": self.settings.youtube_redirect_uri,
            "response_type": "code",
            "scope": " ".join(YOUTUBE_OAUTH_SCOPES),
            "access_type": "offline",
            "prompt": "consent",
            "include_granted_scopes": "true",
            "state": state,
        }
        return f"https://accounts.google.com/o/oauth2/v2/auth?{urlencode(params)}"

    def exchange_code_and_store(self, owner_user_id: UUID, code: str) -> OAuthCredential:
        if not (self.settings.youtube_client_id and self.settings.youtube_client_secret):
            raise RuntimeError("YouTube OAuth client credentials are not configured.")

        resp = httpx.post(
            "https://oauth2.googleapis.com/token",
            data={
                "code": code,
                "client_id": self.settings.youtube_client_id,
                "client_secret": self.settings.youtube_client_secret,
                "redirect_uri": self.settings.youtube_redirect_uri,
                "grant_type": "authorization_code",
            },
            timeout=15.0,
        )
        resp.raise_for_status()
        tokens = resp.json()
        refresh_token = tokens.get("refresh_token")
        access_token = tokens.get("access_token")
        expires_in = int(tokens.get("expires_in", 3600))
        if not refresh_token:
            raise RuntimeError("Google OAuth did not return a refresh_token; ensure prompt=consent.")

        creds = Credentials(
            token=access_token,
            refresh_token=refresh_token,
            token_uri="https://oauth2.googleapis.com/token",
            client_id=self.settings.youtube_client_id,
            client_secret=self.settings.youtube_client_secret,
            scopes=YOUTUBE_OAUTH_SCOPES,
        )
        yt = build("youtube", "v3", credentials=creds)
        ch_resp = yt.channels().list(part="snippet", mine=True).execute()
        items = ch_resp.get("items", [])
        yt_channel_id = items[0]["id"] if items else None
        yt_channel_title = items[0]["snippet"]["title"] if items else None

        existing = self.db.scalar(
            select(OAuthCredential).where(
                OAuthCredential.owner_user_id == owner_user_id,
                OAuthCredential.provider == "youtube",
            )
        )
        if existing is None:
            existing = OAuthCredential(
                owner_user_id=owner_user_id,
                provider="youtube",
                encrypted_refresh_token=encrypt_secret(refresh_token, self.settings),
                encrypted_access_token=encrypt_secret(access_token, self.settings) if access_token else None,
                scopes=YOUTUBE_OAUTH_SCOPES,
                expires_at=datetime.now(timezone.utc) + timedelta(seconds=expires_in),
                channel_id=yt_channel_id,
                channel_title=yt_channel_title,
            )
            self.db.add(existing)
        else:
            existing.encrypted_refresh_token = encrypt_secret(refresh_token, self.settings)
            if access_token:
                existing.encrypted_access_token = encrypt_secret(access_token, self.settings)
            existing.scopes = YOUTUBE_OAUTH_SCOPES
            existing.expires_at = datetime.now(timezone.utc) + timedelta(seconds=expires_in)
            existing.channel_id = yt_channel_id
            existing.channel_title = yt_channel_title

        profile = self.db.scalar(select(ChannelProfile).where(ChannelProfile.owner_user_id == owner_user_id))
        if profile is not None and yt_channel_id:
            profile.youtube_channel_id = yt_channel_id
            profile.youtube_channel_title = yt_channel_title

        self.db.add(
            AuditLog(
                owner_user_id=owner_user_id,
                actor="owner",
                action="youtube_oauth_connected",
                resource_type="oauth_credential",
                details={"channel_id": yt_channel_id, "channel_title": yt_channel_title},
            )
        )
        self.db.commit()
        self.db.refresh(existing)
        return existing

    def get_credentials(self, owner_user_id: UUID) -> Credentials:
        row = self.db.scalar(
            select(OAuthCredential).where(
                OAuthCredential.owner_user_id == owner_user_id,
                OAuthCredential.provider == "youtube",
            )
        )
        if row is None:
            raise RuntimeError("YouTube channel OAuth is not connected.")
        refresh_token = decrypt_secret(row.encrypted_refresh_token, self.settings)
        access_token = decrypt_secret(row.encrypted_access_token, self.settings) if row.encrypted_access_token else None
        creds = Credentials(
            token=access_token,
            refresh_token=refresh_token,
            token_uri="https://oauth2.googleapis.com/token",
            client_id=self.settings.youtube_client_id,
            client_secret=self.settings.youtube_client_secret,
            scopes=row.scopes or YOUTUBE_OAUTH_SCOPES,
        )
        if not creds.valid and creds.refresh_token:
            creds.refresh(Request())
            if creds.token:
                row.encrypted_access_token = encrypt_secret(creds.token, self.settings)
                self.db.commit()
        return creds
