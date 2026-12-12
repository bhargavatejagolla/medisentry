from __future__ import annotations

from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class AuthenticatedUser(BaseModel):
    """Identity derived exclusively from a cryptographically verified Supabase JWT."""

    model_config = ConfigDict(frozen=True)

    id: UUID
    email: str | None = None
    role: str
    session_id: UUID | None = None
    app_metadata: dict[str, Any] = Field(default_factory=dict)
    user_metadata: dict[str, Any] = Field(default_factory=dict)
