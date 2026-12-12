from __future__ import annotations

from functools import lru_cache
from typing import Any
from uuid import UUID

import httpx
import jwt
from fastapi import HTTPException, status
from jwt import PyJWKClient, PyJWKClientError
from jwt.exceptions import InvalidTokenError

from ..core.config import get_settings
from .schemas import AuthenticatedUser


@lru_cache(maxsize=4)
def _jwks_client(url: str, cache_seconds: int) -> PyJWKClient:
    return PyJWKClient(url, cache_jwk_set=True, lifespan=cache_seconds, timeout=5)


def _issuer() -> str:
    settings = get_settings()
    if settings.auth_issuer:
        return settings.auth_issuer.rstrip("/")
    if settings.supabase_url:
        return f"{settings.supabase_url.rstrip('/')}/auth/v1"
    raise RuntimeError("SUPABASE_URL is required to validate access tokens")


def _invalid_credentials() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired access token. Please sign in again.",
        headers={"WWW-Authenticate": "Bearer"},
    )


def _verify_asymmetric(token: str, issuer: str, audience: str) -> dict[str, Any]:
    settings = get_settings()
    jwks_url = f"{settings.supabase_url.rstrip('/')}/auth/v1/.well-known/jwks.json"
    signing_key = _jwks_client(jwks_url, settings.auth_jwks_cache_seconds).get_signing_key_from_jwt(token)
    return jwt.decode(
        token, signing_key.key, algorithms=["ES256", "RS256", "EdDSA"],
        audience=audience, issuer=issuer,
        options={"require": ["exp", "iat", "sub", "iss", "aud"]}, leeway=30,
    )


def _verify_legacy_with_auth_server(token: str) -> dict[str, Any]:
    """Validate legacy HS256 tokens remotely; never store the legacy signing secret."""
    settings = get_settings()
    if not settings.supabase_url or not settings.supabase_publishable_key:
        raise RuntimeError("Supabase URL and publishable key are required for legacy JWT validation")
    response = httpx.get(
        f"{settings.supabase_url.rstrip('/')}/auth/v1/user",
        headers={"apikey": settings.supabase_publishable_key, "Authorization": f"Bearer {token}"},
        timeout=5,
    )
    if response.status_code != 200:
        raise InvalidTokenError("Supabase rejected the access token")
    user = response.json()
    # The Auth endpoint validates signature, expiry and session status. Still
    # inspect the verified token's claims to reject anon/service-role tokens.
    token_claims = jwt.decode(
        token,
        options={"verify_signature": False, "verify_exp": False, "verify_aud": False, "verify_iss": False},
    )
    if token_claims.get("role") != "authenticated":
        raise InvalidTokenError("Token is not a user access token")
    if token_claims.get("aud") not in ("authenticated", ["authenticated"]):
        raise InvalidTokenError("Unexpected token audience")
    if str(token_claims.get("iss", "")).rstrip("/") != _issuer().rstrip("/"):
        raise InvalidTokenError("Unexpected token issuer")
    if str(token_claims.get("sub")) != str(user.get("id")):
        raise InvalidTokenError("Token subject does not match the authenticated user")
    token_claims["email"] = user.get("email")
    token_claims["app_metadata"] = user.get("app_metadata") or {}
    token_claims["user_metadata"] = user.get("user_metadata") or {}
    return token_claims


def verify_access_token(token: str) -> AuthenticatedUser:
    settings = get_settings()
    try:
        issuer = _issuer()
        algorithm = jwt.get_unverified_header(token).get("alg")
        if algorithm in {"ES256", "RS256", "EdDSA"}:
            claims = _verify_asymmetric(token, issuer, settings.auth_audience)
        elif algorithm == "HS256":
            claims = _verify_legacy_with_auth_server(token)
        else:
            raise InvalidTokenError("Unsupported JWT algorithm")

        subject = UUID(str(claims["sub"]))
        if claims.get("role") != "authenticated":
            raise InvalidTokenError("Token does not represent an authenticated user")
        if claims.get("aud") not in (settings.auth_audience, [settings.auth_audience]):
            raise InvalidTokenError("Unexpected token audience")
        if claims.get("iss", issuer).rstrip("/") != issuer.rstrip("/"):
            raise InvalidTokenError("Unexpected token issuer")

        session_id = claims.get("session_id")
        return AuthenticatedUser(
            id=subject, email=claims.get("email"), role=str(claims["role"]),
            session_id=UUID(str(session_id)) if session_id else None,
            app_metadata=claims.get("app_metadata") or {},
            user_metadata=claims.get("user_metadata") or {},
        )
    except (InvalidTokenError, PyJWKClientError, KeyError, TypeError, ValueError, httpx.HTTPError):
        raise _invalid_credentials() from None
    except RuntimeError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service is not configured. Contact the system administrator.",
        ) from None


def get_current_user(authorization: str | None = None) -> AuthenticatedUser:
    if not authorization or not authorization.startswith("Bearer "):
        raise _invalid_credentials()
    token = authorization[7:].strip()
    if not token or len(token) > 16_384:
        raise _invalid_credentials()
    return verify_access_token(token)
