"""Encrypted per-owner Cloudflare Workers AI & R2 credential helpers (DB storage + .env fallback)."""

from __future__ import annotations

import json
import logging
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.core.security import decrypt_secret, encrypt_secret
from app.db.models import AuditLog, OAuthCredential

logger = logging.getLogger("ytbat.cloudflare_creds")

PROVIDER_CF_AI = "cloudflare_ai"


def get_cloudflare_credentials(
    db: Session | None,
    owner_user_id: UUID | None,
    settings: Settings | None = None,
) -> dict[str, str]:
    """Return Cloudflare Workers AI + optional R2 credentials from DB (preferred) or .env fallback."""
    cfg = settings or get_settings()
    result = {
        "account_id": (cfg.cloudflare_account_id or cfg.r2_account_id or "").strip(),
        "ai_api_token": (cfg.cloudflare_ai_api_token or "").strip(),
        "r2_access_key_id": (cfg.r2_access_key_id or "").strip(),
        "r2_secret_access_key": (cfg.r2_secret_access_key or "").strip(),
        "r2_bucket_name": (cfg.r2_bucket_name or "").strip(),
        "r2_public_base_url": (cfg.r2_public_base_url or "").strip(),
        "source": "env" if (cfg.cloudflare_account_id and cfg.cloudflare_ai_api_token) else "none",
    }
    if db is None or owner_user_id is None:
        return result

    row = db.scalar(
        select(OAuthCredential).where(
            OAuthCredential.owner_user_id == owner_user_id,
            OAuthCredential.provider == PROVIDER_CF_AI,
        )
    )
    if row is None:
        return result

    try:
        raw_payload = decrypt_secret(row.encrypted_refresh_token, cfg)
        data = json.loads(raw_payload)
        if isinstance(data, dict):
            if str(data.get("account_id") or "").strip():
                result["account_id"] = str(data["account_id"]).strip()
            if str(data.get("ai_api_token") or "").strip():
                result["ai_api_token"] = str(data["ai_api_token"]).strip()
                result["source"] = "db"
            for k in ("r2_access_key_id", "r2_secret_access_key", "r2_bucket_name", "r2_public_base_url"):
                if str(data.get(k) or "").strip():
                    result[k] = str(data[k]).strip()
    except Exception as exc:
        logger.warning(
            "Failed to decrypt stored Cloudflare credentials for owner %s (%s); falling back to environment.",
            owner_user_id,
            type(exc).__name__,
        )
    return result


def save_cloudflare_credentials(
    db: Session,
    owner_user_id: UUID,
    *,
    account_id: str,
    ai_api_token: str | None = None,
    r2_access_key_id: str | None = None,
    r2_secret_access_key: str | None = None,
    r2_bucket_name: str | None = None,
    r2_public_base_url: str | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Encrypt and save owner Cloudflare Workers AI & R2 credentials in oauth_credentials."""
    cfg = settings or get_settings()
    existing_vals = get_cloudflare_credentials(db, owner_user_id, cfg)
    merged = {
        "account_id": account_id.strip() or existing_vals["account_id"],
        "ai_api_token": (ai_api_token.strip() if ai_api_token and ai_api_token.strip() else existing_vals["ai_api_token"]),
        "r2_access_key_id": (r2_access_key_id.strip() if r2_access_key_id is not None else existing_vals["r2_access_key_id"]),
        "r2_secret_access_key": (
            r2_secret_access_key.strip()
            if r2_secret_access_key and r2_secret_access_key.strip()
            else existing_vals["r2_secret_access_key"]
        ),
        "r2_bucket_name": (r2_bucket_name.strip() if r2_bucket_name is not None else existing_vals["r2_bucket_name"]),
        "r2_public_base_url": (r2_public_base_url.strip() if r2_public_base_url is not None else existing_vals["r2_public_base_url"]),
    }
    encrypted = encrypt_secret(json.dumps(merged), cfg)
    row = db.scalar(
        select(OAuthCredential).where(
            OAuthCredential.owner_user_id == owner_user_id,
            OAuthCredential.provider == PROVIDER_CF_AI,
        )
    )
    if row is None:
        row = OAuthCredential(
            owner_user_id=owner_user_id,
            provider=PROVIDER_CF_AI,
            encrypted_refresh_token=encrypted,
            scopes=["workers_ai:read", "r2:write"],
            channel_id=merged["account_id"][:120],
            channel_title="Cloudflare AI & R2",
        )
        db.add(row)
    else:
        row.encrypted_refresh_token = encrypted
        row.channel_id = merged["account_id"][:120]

    db.add(
        AuditLog(
            owner_user_id=owner_user_id,
            actor="owner",
            action="cloudflare_credentials_saved",
            resource_type="oauth_credential",
            details={
                "account_id_set": bool(merged["account_id"]),
                "ai_token_set": bool(merged["ai_api_token"]),
                "r2_configured": bool(merged["r2_access_key_id"] and merged["r2_secret_access_key"] and merged["r2_bucket_name"]),
            },
        )
    )
    db.commit()
    return {
        "account_id": merged["account_id"],
        "ai_configured": bool(merged["account_id"] and merged["ai_api_token"]),
        "r2_configured": bool(
            merged["account_id"]
            and merged["r2_access_key_id"]
            and merged["r2_secret_access_key"]
            and merged["r2_bucket_name"]
        ),
        "r2_bucket_name": merged["r2_bucket_name"],
    }


PROVIDER_ELEVENLABS = "elevenlabs_free"


def get_elevenlabs_api_key(
    db: Session | None,
    owner_user_id: UUID | None,
    settings: Settings | None = None,
) -> str:
    """Return owner ElevenLabs API key from encrypted DB or .env fallback."""
    cfg = settings or get_settings()
    env_key = (cfg.elevenlabs_api_key or "").strip()
    if db is None or owner_user_id is None:
        return env_key
    row = db.scalar(
        select(OAuthCredential).where(
            OAuthCredential.owner_user_id == owner_user_id,
            OAuthCredential.provider == PROVIDER_ELEVENLABS,
        )
    )
    if row is None:
        return env_key
    try:
        secret = decrypt_secret(row.encrypted_refresh_token, cfg).strip()
        return secret or env_key
    except Exception:
        return env_key


def save_elevenlabs_api_key(
    db: Session,
    owner_user_id: UUID,
    api_key: str,
    settings: Settings | None = None,
) -> bool:
    """Encrypt and store optional owner ElevenLabs free-tier API key."""
    cfg = settings or get_settings()
    encrypted = encrypt_secret(api_key.strip(), cfg)
    row = db.scalar(
        select(OAuthCredential).where(
            OAuthCredential.owner_user_id == owner_user_id,
            OAuthCredential.provider == PROVIDER_ELEVENLABS,
        )
    )
    if row is None:
        db.add(
            OAuthCredential(
                owner_user_id=owner_user_id,
                provider=PROVIDER_ELEVENLABS,
                encrypted_refresh_token=encrypted,
                scopes=["tts"],
                channel_title="ElevenLabs Free Tier",
            )
        )
    else:
        row.encrypted_refresh_token = encrypted
    db.add(
        AuditLog(
            owner_user_id=owner_user_id,
            actor="owner",
            action="elevenlabs_key_saved",
            resource_type="oauth_credential",
            details={"configured": True},
        )
    )
    db.commit()
    return True
