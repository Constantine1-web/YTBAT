"""Google OAuth 2.0 flow and encrypted token persistence for YouTube Data API v3."""

import base64
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import os
import secrets
import time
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

    def _state_signing_key(self) -> bytes:
        seed = (
            self.settings.token_encryption_key.strip()
            or self.settings.supabase_jwt_secret.strip()
            or f"{self.settings.dev_owner_user_id}:{os.getenv('COMPUTERNAME', 'local-dev')}"
        )
        return hashlib.sha256(f"ytbat-oauth-state:{seed}".encode("utf-8")).digest()

    def issue_oauth_state(self, owner_user_id: UUID) -> str:
        """Issue a signed, single-use CSRF state token bound to owner_user_id and timestamp."""
        issued_at = int(time.time())
        nonce = secrets.token_urlsafe(16)
        payload = f"{owner_user_id}:{issued_at}:{nonce}"
        sig = hmac.new(self._state_signing_key(), payload.encode("utf-8"), hashlib.sha256).digest()
        sig_b64 = base64.urlsafe_b64encode(sig).decode("ascii").rstrip("=")
        return f"{payload}.{sig_b64}"

    def verify_and_consume_oauth_state(
        self,
        owner_user_id: UUID,
        state: str,
        max_age_sec: int = 900,
    ) -> None:
        """Validate HMAC signature, owner binding, expiration, and single-use replay protection."""
        raw = (state or "").strip()
        if "." not in raw:
            raise ValueError("Missing or malformed OAuth CSRF state token.")
        payload, sig_b64 = raw.rsplit(".", 1)
        expected_sig = hmac.new(self._state_signing_key(), payload.encode("utf-8"), hashlib.sha256).digest()
        expected_b64 = base64.urlsafe_b64encode(expected_sig).decode("ascii").rstrip("=")
        if not hmac.compare_digest(sig_b64, expected_b64):
            raise ValueError("Invalid OAuth CSRF state signature.")

        parts = payload.split(":")
        if len(parts) != 3:
            raise ValueError("Malformed OAuth CSRF state payload.")
        state_owner_str, issued_str, nonce = parts
        if state_owner_str != str(owner_user_id):
            raise ValueError("OAuth CSRF state does not match authenticated owner.")
        try:
            issued_at = int(issued_str)
        except ValueError as exc:
            raise ValueError("Invalid OAuth CSRF state timestamp.") from exc

        now_ts = int(time.time())
        if issued_at > now_ts + 30 or (now_ts - issued_at) > max_age_sec:
            raise ValueError("OAuth CSRF state token has expired; please restart YouTube connection.")

        already_used = self.db.scalar(
            select(AuditLog.id).where(
                AuditLog.owner_user_id == owner_user_id,
                AuditLog.action == "youtube_oauth_state_consumed",
                AuditLog.resource_id == nonce,
            )
        )
        if already_used is not None:
            raise ValueError("OAuth CSRF state token has already been used.")

        self.db.add(
            AuditLog(
                owner_user_id=owner_user_id,
                actor="owner",
                action="youtube_oauth_state_consumed",
                resource_type="oauth_state",
                resource_id=nonce,
                details={"issued_at": issued_at},
            )
        )
        self.db.commit()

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

    def get_credentials(self, owner_user_id: UUID, force_refresh: bool = False) -> Credentials:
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
        if (force_refresh or not creds.valid) and creds.refresh_token:
            creds.refresh(Request())
            if creds.token:
                row.encrypted_access_token = encrypt_secret(creds.token, self.settings)
                self.db.commit()
        return creds
