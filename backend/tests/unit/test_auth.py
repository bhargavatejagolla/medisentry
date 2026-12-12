from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException

from app.auth import jwt as auth_jwt


class FakeSigningKey:
    def __init__(self, key):
        self.key = key


class FakeJwksClient:
    def __init__(self, key):
        self.key = key

    def get_signing_key_from_jwt(self, _token):
        return FakeSigningKey(self.key)


def test_valid_supabase_asymmetric_token(monkeypatch):
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    user_id = str(uuid4())
    settings = SimpleNamespace(
        supabase_url="https://example.supabase.co",
        auth_issuer="",
        auth_audience="authenticated",
        auth_jwks_cache_seconds=600,
    )
    monkeypatch.setattr(auth_jwt, "get_settings", lambda: settings)
    monkeypatch.setattr(auth_jwt, "_jwks_client", lambda *_args: FakeJwksClient(private_key.public_key()))
    token = jwt.encode(
        {
            "sub": user_id,
            "aud": "authenticated",
            "iss": "https://example.supabase.co/auth/v1",
            "role": "authenticated",
            "email": "clinician@example.com",
            "iat": 1_700_000_000,
            "exp": 2_000_000_000,
        },
        private_key,
        algorithm="RS256",
        headers={"kid": "test-key"},
    )
    user = auth_jwt.verify_access_token(token)
    assert str(user.id) == user_id
    assert user.email == "clinician@example.com"
    assert user.role == "authenticated"


def test_expired_token_is_rejected(monkeypatch):
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    settings = SimpleNamespace(
        supabase_url="https://example.supabase.co", auth_issuer="",
        auth_audience="authenticated", auth_jwks_cache_seconds=600,
    )
    monkeypatch.setattr(auth_jwt, "get_settings", lambda: settings)
    monkeypatch.setattr(auth_jwt, "_jwks_client", lambda *_args: FakeJwksClient(private_key.public_key()))
    token = jwt.encode(
        {"sub": str(uuid4()), "aud": "authenticated", "iss": "https://example.supabase.co/auth/v1",
         "role": "authenticated", "iat": 1, "exp": 2},
        private_key, algorithm="RS256", headers={"kid": "test-key"},
    )
    with pytest.raises(HTTPException) as exc:
        auth_jwt.verify_access_token(token)
    assert exc.value.status_code == 401


def test_wrong_audience_is_rejected(monkeypatch):
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    settings = SimpleNamespace(
        supabase_url="https://example.supabase.co", auth_issuer="",
        auth_audience="authenticated", auth_jwks_cache_seconds=600,
    )
    monkeypatch.setattr(auth_jwt, "get_settings", lambda: settings)
    monkeypatch.setattr(auth_jwt, "_jwks_client", lambda *_args: FakeJwksClient(private_key.public_key()))
    token = jwt.encode(
        {"sub": str(uuid4()), "aud": "anon", "iss": "https://example.supabase.co/auth/v1",
         "role": "authenticated", "iat": 1_700_000_000, "exp": 2_000_000_000},
        private_key, algorithm="RS256", headers={"kid": "test-key"},
    )
    with pytest.raises(HTTPException) as exc:
        auth_jwt.verify_access_token(token)
    assert exc.value.status_code == 401


def test_missing_bearer_token_is_rejected():
    from app.auth.dependencies import get_current_user

    with pytest.raises(HTTPException) as exc:
        get_current_user(None)
    assert exc.value.status_code == 401
    assert exc.value.headers["WWW-Authenticate"] == "Bearer"


def test_malformed_bearer_token_is_rejected(monkeypatch):
    from app.auth.dependencies import get_current_user

    monkeypatch.setattr(auth_jwt, "get_settings", lambda: SimpleNamespace(
        supabase_url="https://example.supabase.co", auth_issuer="",
        auth_audience="authenticated", auth_jwks_cache_seconds=600,
    ))
    with pytest.raises(HTTPException) as exc:
        get_current_user("Bearer not-a-jwt")
    assert exc.value.status_code == 401
