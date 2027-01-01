"""Epic 1 hardening, security, cost-guard, DB hygiene, and cross-process state regression tests."""

from decimal import Decimal
import io
import socket
import uuid

import pytest
from fastapi import HTTPException
import httpx

from app.config import Settings
from app.core.auth import decode_supabase_jwt, verify_single_owner
from app.core.exceptions import PaidIntegrationDisabledError, RightsVerificationError
from app.core.rate_limit import check_rate_limit, reset_rate_limits
from app.cost.engine import CostEngine
from app.db.models import AutopilotSchedule, LLMModelCooldown, Production
from app.providers.gemini_llm import (
    clear_model_cooldowns,
    get_model_cooldown_status,
    is_model_in_cooldown,
    mark_model_cooldown,
)
from app.workers.autopilot_scheduler import (
    AutopilotScheduleConfig,
    get_autopilot_schedule,
    save_autopilot_schedule,
)
from app.workers.music_fetcher import RoyaltyFreeMusicFetcher, validate_safe_public_audio_url
from tests.conftest import OWNER_ID


def test_ssrf_blocks_non_https_and_private_hosts(monkeypatch):
    with pytest.raises(RightsVerificationError):
        validate_safe_public_audio_url("http://example.com/track.mp3")
    with pytest.raises(RightsVerificationError):
        validate_safe_public_audio_url("https://localhost/secret.mp3")
    with pytest.raises(RightsVerificationError):
        validate_safe_public_audio_url("https://127.0.0.1/secret.mp3")
    with pytest.raises(RightsVerificationError):
        validate_safe_public_audio_url("https://169.254.169.254/latest/meta-data/")
    with pytest.raises(RightsVerificationError):
        validate_safe_public_audio_url("https://10.0.0.5/internal.mp3")

    # Simulate hostname resolving to private RFC1918 IP (DNS rebinding / internal alias)
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda host, port, proto=0: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.168.1.50", 443))],
    )
    with pytest.raises(RightsVerificationError):
        validate_safe_public_audio_url("https://evil.example.com/audio.mp3")


def test_ssrf_blocks_redirect_to_private_host(db_session, test_settings, monkeypatch):
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda host, port, proto=0: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))],
    )

    class _FakeStreamCtx:
        def __init__(self, status_code, headers):
            self.status_code = status_code
            self.headers = headers

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def raise_for_status(self):
            pass

        def iter_bytes(self, chunk_size=65536):
            yield b""

    class _FakeClient:
        def __init__(self, *a, **kw):
            assert kw.get("follow_redirects") is False

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def stream(self, method, url, headers=None):
            return _FakeStreamCtx(302, {"location": "http://127.0.0.1/admin"})

    monkeypatch.setattr(httpx, "Client", _FakeClient)
    fetcher = RoyaltyFreeMusicFetcher(db_session, settings=test_settings, use_mock=False)
    with pytest.raises(RightsVerificationError):
        fetcher.download_and_register(
            owner_user_id=OWNER_ID,
            track={"title": "Redirect Trap", "license": "cc0", "source": "openverse", "url": "https://public.example.com/a.mp3"},
        )


def test_music_upload_rejects_spoofed_magic_bytes_and_accepts_wav(client, owner_headers):
    bad = client.post(
        "/api/v1/assets/music-library",
        headers=owner_headers,
        data={"source_type": "channel_owned", "license_name": "Owned"},
        files={"file": ("fake.mp3", io.BytesIO(b"NOT_AN_AUDIO_FILE" * 30), "audio/mpeg")},
    )
    assert bad.status_code == 400

    valid_wav = b"RIFF" + (200).to_bytes(4, "little") + b"WAVEfmt " + b"\x00" * 180
    ok = client.post(
        "/api/v1/assets/music-library",
        headers=owner_headers,
        data={"source_type": "channel_owned", "license_name": "Owned Test WAV"},
        files={"file": ("good.wav", io.BytesIO(valid_wav), "audio/wav")},
    )
    assert ok.status_code == 200
    assert ok.json()["license_name"] == "Owned Test WAV"


def test_fetch_online_music_rejects_missing_schema_fields(client, owner_headers):
    resp = client.post(
        "/api/v1/assets/music-library/fetch-online",
        headers=owner_headers,
        json={"unexpected": "dict"},
    )
    assert resp.status_code == 422


def test_unpriced_non_free_model_fails_closed(db_session, seeded_channel, test_settings):
    engine = CostEngine(db_session, test_settings)
    prod = Production(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        title="Unpriced Guard Test",
        working_topic="cost guard",
    )
    db_session.add(prod)
    db_session.commit()

    with pytest.raises(PaidIntegrationDisabledError):
        engine.check_preflight_budget(
            owner_user_id=OWNER_ID,
            provider="unknown_paid_vendor",
            model="super-expensive-v9",
            operation_type="text_generation",
            expected_units=10,
            production_id=prod.id,
            is_mock=False,
        )


def test_health_redacts_raw_db_error(client, monkeypatch):
    from sqlalchemy.orm import Session as _Session

    def _boom(self, *a, **kw):
        raise RuntimeError("psycopg://secret-user:pw@db.internal:5432/prod refused")

    monkeypatch.setattr(_Session, "execute", _boom)
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "degraded"
    assert "secret-user" not in body["database"]
    assert "db.internal" not in body["database"]
    assert body["database"] == "error: database unavailable"


def test_autopilot_schedule_typed_validation_and_dedicated_table(client, owner_headers, db_session):
    bad = client.put(
        "/api/v1/autopilot/schedule",
        headers=owner_headers,
        json={"target_script_buffer": 999},
    )
    assert bad.status_code == 422

    ok = client.put(
        "/api/v1/autopilot/schedule",
        headers=owner_headers,
        json={"enabled": True, "target_script_buffer": 3, "cooldown_minutes": 90},
    )
    assert ok.status_code == 200
    assert ok.json()["enabled"] is True
    assert ok.json()["target_script_buffer"] == 3

    row = db_session.get(AutopilotSchedule, OWNER_ID)
    assert row is not None
    assert row.cooldown_minutes == 90
    assert get_autopilot_schedule(db_session, OWNER_ID)["target_script_buffer"] == 3

    # Ensure save helper updates in-place cleanly
    save_autopilot_schedule(db_session, OWNER_ID, AutopilotScheduleConfig(enabled=False, target_script_buffer=1))
    assert get_autopilot_schedule(db_session, OWNER_ID)["enabled"] is False


def test_auth_rejects_disallowed_alg_and_fails_closed_in_prod():
    settings = Settings(app_env="production", owner_user_id="", supabase_jwt_secret="x" * 32)
    with pytest.raises(HTTPException) as exc_info:
        verify_single_owner(uuid.UUID(int=1), settings)
    assert exc_info.value.status_code == 503

    # Craft HS512 token header; strict allowlist must reject it (only HS256 / RS256 / ES256 allowed)
    import base64, json

    hdr = base64.urlsafe_b64encode(json.dumps({"alg": "HS512", "typ": "JWT"}).encode()).rstrip(b"=").decode()
    pay = base64.urlsafe_b64encode(json.dumps({"sub": str(OWNER_ID)}).encode()).rstrip(b"=").decode()
    fake_tok = f"{hdr}.{pay}.sig"
    with pytest.raises(HTTPException) as exc2:
        decode_supabase_jwt(fake_tok, settings)
    assert exc2.value.status_code == 401


def test_cross_process_llm_cooldown_db_sync(db_session):
    clear_model_cooldowns(db=db_session)
    mark_model_cooldown("gemini-test-model", 120.0, reason="rpm_rate_limit", api_key="k1", db=db_session)
    assert is_model_in_cooldown("gemini-test-model", api_key="k1", db=db_session) is True
    assert db_session.query(LLMModelCooldown).count() == 1

    statuses = get_model_cooldown_status(["gemini-test-model"], api_key="k1", db=db_session)
    assert statuses[0]["status"] == "cooldown"

    clear_model_cooldowns(db=db_session)
    assert db_session.query(LLMModelCooldown).count() == 0
    assert is_model_in_cooldown("gemini-test-model", api_key="k1", db=db_session) is False


def test_rate_limiter_throttles_bursts(db_session):
    reset_rate_limits(db_session)
    check_rate_limit(db_session, "test_scope:owner1", max_requests=2, window_seconds=60)
    check_rate_limit(db_session, "test_scope:owner1", max_requests=2, window_seconds=60)
    with pytest.raises(HTTPException) as exc_info:
        check_rate_limit(db_session, "test_scope:owner1", max_requests=2, window_seconds=60)
    assert exc_info.value.status_code == 429
    reset_rate_limits(db_session)
