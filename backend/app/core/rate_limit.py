"""Shared PostgreSQL-backed API rate limiter with trusted-proxy IP resolution and fail-closed outage handling."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import ipaddress
import logging
import math

from fastapi import Depends, HTTPException, Request, Response, status
from sqlalchemy import delete, text
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.core.auth import AuthenticatedOwner, get_current_owner
from app.db.models import ApiRateLimit
from app.db.session import get_db

logger = logging.getLogger("ytbat.rate_limit")


def _parse_trusted_networks(raw_cidrs: str) -> list[ipaddress.IPv4Network | ipaddress.IPv6Network]:
    nets: list[ipaddress.IPv4Network | ipaddress.IPv6Network] = []
    for part in (raw_cidrs or "").split(","):
        token = part.strip()
        if not token:
            continue
        try:
            nets.append(ipaddress.ip_network(token, strict=False))
        except ValueError:
            logger.warning("Ignoring invalid CIDR in TRUSTED_PROXY_CIDRS: %s", token)
    return nets


def resolve_client_ip(request: Request, settings: Settings | None = None) -> str:
    """Return client IP, trusting X-Forwarded-For ONLY when peer IP matches TRUSTED_PROXY_CIDRS."""
    cfg = settings or get_settings()
    peer = request.client.host if (request.client and request.client.host) else "unknown"
    trusted = _parse_trusted_networks(getattr(cfg, "trusted_proxy_cidrs", ""))
    if not trusted or peer == "unknown":
        return peer
    try:
        peer_addr = ipaddress.ip_address(peer)
    except ValueError:
        return peer
    if not any(peer_addr in net for net in trusted):
        return peer
    xff = request.headers.get("x-forwarded-for", "").strip()
    if not xff:
        return peer
    # Walk from right (closest proxy) to left to find the first non-trusted client IP
    parts = [p.strip() for p in xff.split(",") if p.strip()]
    for candidate in reversed(parts):
        try:
            cand_addr = ipaddress.ip_address(candidate)
        except ValueError:
            continue
        if not any(cand_addr in net for net in trusted):
            return str(cand_addr)
    return parts[0] if parts else peer


def _window_bounds(now: datetime, window_seconds: int) -> tuple[datetime, datetime, int]:
    win = max(1, int(window_seconds))
    epoch = int(now.timestamp())
    start_epoch = (epoch // win) * win
    window_start = datetime.fromtimestamp(start_epoch, tz=timezone.utc)
    expires_at = window_start + timedelta(seconds=win * 2)
    retry_after = max(1, int(math.ceil((start_epoch + win) - now.timestamp())))
    return window_start, expires_at, retry_after


def reset_rate_limits(db: Session | None = None) -> None:
    """Clear shared rate-limit rows (used by tests)."""
    if db is None:
        return
    db.execute(delete(ApiRateLimit))
    db.commit()


def prune_expired_rate_limits(db: Session, now: datetime | None = None) -> int:
    """Delete expired rate-limit buckets to bound table growth."""
    ref = now or datetime.now(timezone.utc)
    res = db.execute(delete(ApiRateLimit).where(ApiRateLimit.expires_at <= ref))
    db.commit()
    return int(res.rowcount or 0)


def check_rate_limit(
    db: Session,
    key: str,
    max_requests: int,
    window_seconds: int,
    *,
    fail_closed: bool = True,
    response: Response | None = None,
    now: datetime | None = None,
) -> dict[str, int]:
    """Atomically increment and enforce a shared DB-backed fixed-window request cap."""
    ref = now or datetime.now(timezone.utc)
    if ref.tzinfo is None:
        ref = ref.replace(tzinfo=timezone.utc)
    window_start, expires_at, retry_after = _window_bounds(ref, window_seconds)

    try:
        dialect = db.bind.dialect.name if db.bind is not None else "postgresql"
        if dialect == "sqlite":
            # SQLite stores datetimes as text; pass ISO strings consistently with SQLAlchemy
            ws_param = window_start.strftime("%Y-%m-%d %H:%M:%S.%f")
            exp_param = expires_at.strftime("%Y-%m-%d %H:%M:%S.%f")
        else:
            ws_param = window_start
            exp_param = expires_at

        hit_count = db.execute(
            text(
                """
                INSERT INTO api_rate_limits (bucket_key, window_start, hit_count, expires_at)
                VALUES (:bucket_key, :window_start, 1, :expires_at)
                ON CONFLICT (bucket_key, window_start)
                DO UPDATE SET hit_count = api_rate_limits.hit_count + 1
                RETURNING hit_count
                """
            ),
            {"bucket_key": key, "window_start": ws_param, "expires_at": exp_param},
        ).scalar_one()
        db.commit()
    except Exception as exc:
        try:
            db.rollback()
        except Exception:
            pass
        logger.error("Shared rate-limit DB error for bucket '%s': %s", key, type(exc).__name__)
        if fail_closed:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Rate limiter temporarily unavailable; request refused safely.",
            ) from exc
        return {"hit_count": 0, "limit": max_requests, "remaining": max_requests}

    hits = int(hit_count)
    remaining = max(0, max_requests - hits)
    headers = {
        "X-RateLimit-Limit": str(max_requests),
        "X-RateLimit-Remaining": str(remaining),
    }
    if response is not None:
        for hk, hv in headers.items():
            response.headers[hk] = hv

    if hits > max_requests:
        headers["Retry-After"] = str(retry_after)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit exceeded. Try again in {retry_after}s.",
            headers=headers,
        )
    return {"hit_count": hits, "limit": max_requests, "remaining": remaining}


def rate_limit_owner(
    scope: str,
    max_requests: int,
    window_seconds: int = 60,
    *,
    fail_closed: bool = True,
    global_cap: int | None = None,
):
    """FastAPI dependency limiting requests per authenticated owner (and optional global provider cap)."""

    def _dependency(
        request: Request,
        response: Response,
        owner: AuthenticatedOwner = Depends(get_current_owner),
        db: Session = Depends(get_db),
    ) -> None:
        if owner is not None:
            key = f"owner:{scope}:{owner.user_id}"
        else:
            key = f"ip:{scope}:{resolve_client_ip(request)}"
        check_rate_limit(
            db,
            key=key,
            max_requests=max_requests,
            window_seconds=window_seconds,
            fail_closed=fail_closed,
            response=response,
        )
        if global_cap is not None:
            check_rate_limit(
                db,
                key=f"global:{scope}",
                max_requests=global_cap,
                window_seconds=window_seconds,
                fail_closed=fail_closed,
            )

    return _dependency


def rate_limit_ip(scope: str, max_requests: int, window_seconds: int = 60, *, fail_closed: bool = True):
    """FastAPI dependency limiting unauthenticated endpoints per trusted client IP."""

    def _dependency(
        request: Request,
        response: Response,
        db: Session = Depends(get_db),
    ) -> None:
        ip = resolve_client_ip(request)
        check_rate_limit(
            db,
            key=f"ip:{scope}:{ip}",
            max_requests=max_requests,
            window_seconds=window_seconds,
            fail_closed=fail_closed,
            response=response,
        )

    return _dependency
