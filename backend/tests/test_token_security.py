"""Token encryption and secret redaction security tests."""

from cryptography.fernet import Fernet

from app.config import Settings
from app.core.security import decrypt_secret, encrypt_secret, redact_secret


def test_fernet_token_roundtrip_and_redaction():
    key = Fernet.generate_key().decode("utf-8")
    cfg = Settings(app_env="production", token_encryption_key=key)

    raw_refresh_token = "1//0gSuperSecretRefreshTokenValue"
    encrypted = encrypt_secret(raw_refresh_token, cfg)
    assert encrypted != raw_refresh_token
    assert raw_refresh_token not in encrypted
    assert decrypt_secret(encrypted, cfg) == raw_refresh_token

    redacted = redact_secret(raw_refresh_token)
    assert "SuperSecret" not in redacted
    assert redacted.startswith("1//")
