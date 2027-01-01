"""Lightweight stdlib sliding-window rate limiter for sensitive API endpoints."""

from __future__ import annotations

from collections import deque
import threading
import time

from fastapi import Depends, HTTPException, Request, status

from app.core.auth import AuthenticatedOwner, get_current_owner

_LOCK = threading.Lock()
_BUCKETS: dict[str, deque[float]] = {}


def reset_rate_limits() -> None:
    """Clear in-memory rate-limit counters (used by tests)."""
    with _LOCK:
        _BUCKETS.clear()


def check_rate_limit(key: str, max_requests: int, window_seconds: int) -> None:
    """Enforce a thread-safe sliding-window request cap per key."""
    now = time.monotonic()
    cutoff = now - float(window_seconds)
    with _LOCK:
        bucket = _BUCKETS.get(key)
        if bucket is None:
            bucket = deque()
            _BUCKETS[key] = bucket
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= max_requests:
            retry_after = max(1, int(round(window_seconds - (now - bucket[0]))))
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Rate limit exceeded. Try again in {retry_after}s.",
                headers={"Retry-After": str(retry_after)},
            )
        bucket.append(now)


def rate_limit_owner(scope: str, max_requests: int, window_seconds: int = 60):
    """FastAPI dependency limiting requests per authenticated owner (or client IP fallback)."""

    def _dependency(
        request: Request,
        owner: AuthenticatedOwner = Depends(get_current_owner),
    ) -> None:
        client_id = str(owner.user_id) if owner else (request.client.host if request.client else "unknown")
        check_rate_limit(f"{scope}:{client_id}", max_requests=max_requests, window_seconds=window_seconds)

    return _dependency
