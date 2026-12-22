"""Token encryption and secret redaction security tests."""

from cryptography.fernet import Fernet

from app.config import Settings
from app.core.security import decrypt_secret, encrypt_secret, redact_secret
from app.providers.genai_client import build_genai_client, is_vertex_express_key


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


def test_genai_client_auto_detects_vertex_express_vs_ai_studio_key():
    assert is_vertex_express_key("AQ.testkey123") is True
    assert is_vertex_express_key("AIzaSyTestKey123") is False

    express_client = build_genai_client(Settings(google_api_key="AQ.testkey123", google_genai_use_vertexai="auto"))
    assert express_client.vertexai is True

    studio_client = build_genai_client(Settings(google_api_key="AIzaSyTestKey123", google_genai_use_vertexai="auto"))
    assert studio_client.vertexai is False
