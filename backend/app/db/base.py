from __future__ import annotations

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Single shared SQLAlchemy 2.x declarative base for MediSentry."""

    pass
