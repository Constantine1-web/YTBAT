"""Encryption utilities for OAuth tokens and safe secret handling."""

import base64
import hashlib
import os
from cryptography.fernet import Fernet, InvalidToken

from app.config import Settings, get_settings


def _derive_dev_fernet_key(secret_seed: str) -> bytes:
    """Derive a deterministic Fernet key solely for development if TOKEN_ENCRYPTION_KEY is unset."""
    digest = hashlib.sha256(secret_seed.encode("utf-8")).digest()
    return base64.urlsafe_b64encode(digest)


def get_fernet(settings: Settings | None = None) -> Fernet:
    """Return a Fernet cipher from configured TOKEN_ENCRYPTION_KEY.

    In production, TOKEN_ENCRYPTION_KEY must be explicitly configured.
    """
    cfg = settings or get_settings()
    key = cfg.token_encryption_key.strip()
    if not key:
        if cfg.app_env == "production":
            raise RuntimeError("TOKEN_ENCRYPTION_KEY must be configured in production.")
        seed = f"{cfg.dev_owner_user_id}:{os.getenv('COMPUTERNAME', 'local-dev')}"
        return Fernet(_derive_dev_fernet_key(seed))
    return Fernet(key.encode("utf-8"))


def encrypt_secret(plaintext: str, settings: Settings | None = None) -> str:
    """Encrypt a sensitive token for database persistence."""
    if not plaintext:
        raise ValueError("Cannot encrypt empty secret.")
    cipher = get_fernet(settings)
    return cipher.encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_secret(ciphertext: str, settings: Settings | None = None) -> str:
    """Decrypt a persisted token."""
    cipher = get_fernet(settings)
    try:
        return cipher.decrypt(ciphertext.encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        raise ValueError("Failed to decrypt stored credential; check TOKEN_ENCRYPTION_KEY.") from exc


def redact_secret(value: str | None) -> str:
    """Return a safely redacted representation for logs and API responses."""
    if not value:
        return ""
    if len(value) <= 8:
        return "***"
    return f"{value[:3]}***{value[-3:]}"
