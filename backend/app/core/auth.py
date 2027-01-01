"""Supabase Auth JWT verification and strict single-owner access control."""

import time
from dataclasses import dataclass
from typing import Any
from uuid import UUID

import httpx
import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import Settings, get_settings

bearer_scheme = HTTPBearer(auto_error=False)
ALLOWED_HS_ALGS = ("HS256",)
ALLOWED_ASYMMETRIC_ALGS = ("RS256", "ES256")
JWKS_CACHE_TTL_SEC = 3600.0
_jwks_cache: dict[str, tuple[float, dict[str, Any]]] = {}


@dataclass(frozen=True)
class AuthenticatedOwner:
    """Verified single-owner principal extracted from Supabase JWT (or explicit dev bypass)."""

    user_id: UUID
    email: str | None
    auth_mode: str


def _fetch_supabase_jwks(supabase_url: str, *, force_refresh: bool = False) -> dict[str, Any]:
    """Fetch public JWKS keys from Supabase Auth with TTL caching for key rotation."""
    now = time.monotonic()
    cached = _jwks_cache.get(supabase_url)
    if not force_refresh and cached is not None and (now - cached[0]) < JWKS_CACHE_TTL_SEC:
        return cached[1]
    jwks_url = f"{supabase_url.rstrip('/')}/auth/v1/.well-known/jwks.json"
    resp = httpx.get(jwks_url, timeout=5.0)
    resp.raise_for_status()
    data = resp.json()
    _jwks_cache[supabase_url] = (now, data)
    return data


def _find_jwk_and_decode(token: str, jwks: dict[str, Any], kid: str | None, alg: str) -> dict[str, Any] | None:
    for jwk_data in jwks.get("keys", []):
        if not kid or jwk_data.get("kid") == kid:
            kty = jwk_data.get("kty")
            if kty == "RSA" and alg == "RS256":
                public_key = jwt.algorithms.RSAAlgorithm.from_jwk(jwk_data)
            elif kty == "EC" and alg == "ES256":
                public_key = jwt.algorithms.ECAlgorithm.from_jwk(jwk_data)
            else:
                continue
            return jwt.decode(
                token,
                public_key,
                algorithms=list(ALLOWED_ASYMMETRIC_ALGS),
                options={"verify_aud": False},
            )
    return None


def decode_supabase_jwt(token: str, settings: Settings) -> dict[str, Any]:
    """Verify and decode a Supabase access token using strict HS256 or RS256/ES256 allowlists."""
    unverified_header = jwt.get_unverified_header(token)
    alg = str(unverified_header.get("alg") or "").upper()

    if alg in ALLOWED_HS_ALGS:
        if not settings.supabase_jwt_secret:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="SUPABASE_JWT_SECRET is required to verify HS256 Supabase tokens.",
            )
        return jwt.decode(
            token,
            settings.supabase_jwt_secret,
            algorithms=list(ALLOWED_HS_ALGS),
            options={"verify_aud": False},
        )

    if alg not in ALLOWED_ASYMMETRIC_ALGS:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unsupported JWT signing algorithm.",
        )

    if not settings.next_public_supabase_url:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="NEXT_PUBLIC_SUPABASE_URL is required to verify asymmetric Supabase tokens.",
        )

    kid = unverified_header.get("kid")
    jwks = _fetch_supabase_jwks(settings.next_public_supabase_url)
    decoded = _find_jwk_and_decode(token, jwks, kid, alg)
    if decoded is not None:
        return decoded

    # Key rotation: retry once with fresh JWKS if kid wasn't found in cached keys
    refreshed = _fetch_supabase_jwks(settings.next_public_supabase_url, force_refresh=True)
    decoded = _find_jwk_and_decode(token, refreshed, kid, alg)
    if decoded is not None:
        return decoded

    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Signing key not found in JWKS.")


def verify_single_owner(user_id: UUID, settings: Settings) -> None:
    """Enforce single-owner isolation; fail closed in production when OWNER_USER_ID is unset."""
    configured_owner = settings.owner_user_id.strip()
    if not configured_owner:
        if settings.app_env == "production":
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="OWNER_USER_ID must be configured in production before accessing the studio.",
            )
        return
    try:
        expected_uuid = UUID(configured_owner)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Configured OWNER_USER_ID is not a valid UUID.",
        ) from exc
    if user_id != expected_uuid:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: this studio is locked to a single authorized owner.",
        )


async def get_current_owner(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    settings: Settings = Depends(get_settings),
) -> AuthenticatedOwner:
    """FastAPI dependency authenticating the single studio owner."""
    if credentials is None or not credentials.credentials:
        if settings.app_env == "development" and settings.dev_auth_bypass:
            dev_uuid = UUID(settings.dev_owner_user_id)
            verify_single_owner(dev_uuid, settings)
            return AuthenticatedOwner(user_id=dev_uuid, email="dev-owner@local", auth_mode="dev_bypass")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing bearer authorization token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = credentials.credentials
    try:
        payload = decode_supabase_jwt(token, settings)
    except HTTPException:
        raise
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid or expired authorization token: {exc}",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    sub = payload.get("sub")
    if not sub:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token missing 'sub' subject claim.")

    try:
        user_uuid = UUID(str(sub))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid 'sub' UUID in token.") from exc

    verify_single_owner(user_uuid, settings)
    return AuthenticatedOwner(
        user_id=user_uuid,
        email=payload.get("email"),
        auth_mode="supabase_jwt",
    )
