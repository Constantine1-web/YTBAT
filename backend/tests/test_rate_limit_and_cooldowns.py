"""EPIC 1C & 1D tests: PostgreSQL/DB-backed rate limiting, trusted proxy IPs, and tri-state cooldown sync."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import HTTPException
import pytest

from app.config import Settings
from app.core.rate_limit import (
    check_rate_limit,
    prune_expired_rate_limits,
    reset_rate_limits,
    resolve_client_ip,
)
from app.db.models import ApiRateLimit, LLMModelCooldown
from app.providers.gemini_llm import (
    _MODEL_COOLDOWNS,
    _key_fingerprint,
    clear_model_cooldowns,
    get_cooldown_sync_metadata,
    get_model_cooldown_status,
    is_model_in_cooldown,
    mark_model_cooldown,
)


def test_db_rate_limit_enforces_429_and_prunes(db_session):
    reset_rate_limits(db_session)
    now = datetime(2027, 1, 1, 12, 0, 10, tzinfo=timezone.utc)
    r1 = check_rate_limit(db_session, "owner:test:u1", max_requests=2, window_seconds=60, now=now)
    r2 = check_rate_limit(db_session, "owner:test:u1", max_requests=2, window_seconds=60, now=now)
    assert r1["remaining"] == 1
    assert r2["remaining"] == 0

    with pytest.raises(HTTPException) as exc_info:
        check_rate_limit(db_session, "owner:test:u1", max_requests=2, window_seconds=60, now=now)
    assert exc_info.value.status_code == 429
    assert "Retry-After" in exc_info.value.headers

    # Pruning removes expired rows only
    future = now + timedelta(minutes=10)
    assert prune_expired_rate_limits(db_session, now=future) == 1
    assert db_session.query(ApiRateLimit).count() == 0


def test_rate_limit_fails_closed_on_db_outage(db_session):
    def _boom(*_a, **_kw):
        raise RuntimeError("db connection lost")

    with patch.object(db_session, "execute", side_effect=_boom):
        with pytest.raises(HTTPException) as exc_info:
            check_rate_limit(db_session, "owner:test:u1", max_requests=5, window_seconds=60, fail_closed=True)
    assert exc_info.value.status_code == 503


def test_trusted_proxy_ip_rejects_spoofed_xff():
    untrusted_req = SimpleNamespace(
        client=SimpleNamespace(host="203.0.113.9"),
        headers={"x-forwarded-for": "1.2.3.4"},
    )
    cfg = Settings(trusted_proxy_cidrs="10.0.0.0/8")
    assert resolve_client_ip(untrusted_req, settings=cfg) == "203.0.113.9"

    trusted_req = SimpleNamespace(
        client=SimpleNamespace(host="10.1.2.3"),
        headers={"x-forwarded-for": "198.51.100.7, 10.0.0.5"},
    )
    assert resolve_client_ip(trusted_req, settings=cfg) == "198.51.100.7"


def test_empty_db_cooldown_table_clears_stale_local_ram(db_session):
    api_key = "test-key-tristate"
    fp = _key_fingerprint(api_key)
    _MODEL_COOLDOWNS.clear()

    # Seed a stale local cooldown while DB table is empty (authoritative DB says NO cooldowns!)
    mark_model_cooldown("gemini-3.5-flash-lite", 300, reason="rpm_rate_limit", api_key=api_key, db=db_session)
    db_session.query(LLMModelCooldown).delete()
    db_session.commit()

    # Local RAM still had it; authoritative empty read MUST purge it!
    assert (fp, "gemini-3.5-flash-lite") in _MODEL_COOLDOWNS
    assert is_model_in_cooldown("gemini-3.5-flash-lite", api_key=api_key, db=db_session) is False
    assert (fp, "gemini-3.5-flash-lite") not in _MODEL_COOLDOWNS
    assert get_cooldown_sync_metadata()["cooldown_sync_status"] == "postgres_synced"


def test_cooldown_db_failure_marks_degraded_and_reset_returns_false(db_session):
    api_key = "test-key-degraded"
    _MODEL_COOLDOWNS.clear()
    mark_model_cooldown("gemini-3.5-flash-lite", 120, reason="rpm_rate_limit", api_key=api_key, db=db_session)

    with patch.object(db_session, "scalars", side_effect=RuntimeError("db down")):
        statuses = get_model_cooldown_status(["gemini-3.5-flash-lite"], api_key=api_key, db=db_session)
    assert statuses[0]["status"] == "cooldown"  # conservative local fallback retained
    assert get_cooldown_sync_metadata()["cooldown_sync_status"] == "degraded_local_only"

    with patch.object(db_session, "execute", side_effect=RuntimeError("delete failed")):
        ok = clear_model_cooldowns(db=db_session)
    assert ok is False
    # Local cache NOT cleared when durable reset failed
    assert (_key_fingerprint(api_key), "gemini-3.5-flash-lite") in _MODEL_COOLDOWNS
