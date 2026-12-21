"""Supabase Auth JWT verification and strict single-owner access control."""

from dataclasses import dataclass
from typing import Any
from uuid import UUID

import httpx
import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import Settings, get_settings

bearer_scheme = HTTPBearer(auto_error=False)
_jwks_cache: dict[str, Any] = {}


@dataclass(frozen=True)
class AuthenticatedOwner:
    """Verified single-owner principal extracted from Supabase JWT (or explicit dev bypass)."""

    user_id: UUID
    email: str | None
    auth_mode: str


def _fetch_supabase_jwks(supabase_url: str) -> dict[str, Any]:
    """Fetch public JWKS keys from Supabase Auth when asymmetric JWTs are used."""
    if supabase_url in _jwks_cache:
        return _jwks_cache[supabase_url]
    jwks_url = f"{supabase_url.rstrip('/')}/auth/v1/.well-known/jwks.json"
    resp = httpx.get(jwks_url, timeout=5.0)
    resp.raise_for_status()
    data = resp.json()
    _jwks_cache[supabase_url] = data
    return data


def decode_supabase_jwt(token: str, settings: Settings) -> dict[str, Any]:
    """Verify and decode a Supabase access token using HS256 secret or JWKS."""
    unverified_header = jwt.get_unverified_header(token)
    alg = unverified_header.get("alg", "HS256")

    if alg.startswith("HS"):
        if not settings.supabase_jwt_secret:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="SUPABASE_JWT_SECRET is required to verify HS256 Supabase tokens.",
            )
        return jwt.decode(
            token,
            settings.supabase_jwt_secret,
            algorithms=[alg],
            options={"verify_aud": False},
        )

    if not settings.next_public_supabase_url:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="NEXT_PUBLIC_SUPABASE_URL is required to verify asymmetric Supabase tokens.",
        )

    jwks = _fetch_supabase_jwks(settings.next_public_supabase_url)
    kid = unverified_header.get("kid")
    for jwk_data in jwks.get("keys", []):
        if not kid or jwk_data.get("kid") == kid:
            public_key = jwt.algorithms.RSAAlgorithm.from_jwk(jwk_data) if jwk_data.get("kty") == "RSA" else jwt.algorithms.ECAlgorithm.from_jwk(jwk_data)
            return jwt.decode(
                token,
                public_key,
                algorithms=[alg],
                options={"verify_aud": False},
            )

    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Signing key not found in JWKS.")


def verify_single_owner(user_id: UUID, settings: Settings) -> None:
    """Enforce single-owner isolation against OWNER_USER_ID if configured."""
    configured_owner = settings.owner_user_id.strip()
    if configured_owner:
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
