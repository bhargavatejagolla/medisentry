from __future__ import annotations

from typing import Annotated

from fastapi import Header

from .jwt import get_current_user as _get_current_user
from .schemas import AuthenticatedUser


def get_current_user(authorization: Annotated[str | None, Header()] = None) -> AuthenticatedUser:
    """Require a valid Supabase access token on protected API routes."""
    return _get_current_user(authorization)
