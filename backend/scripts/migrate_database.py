"""Safe database bootstrap and migration helper for MediSentry.

Recognizes:
  - Already Alembic-managed DB -> runs `alembic upgrade head`
  - Empty DB (0 tables) -> runs `alembic upgrade head`
  - Exact 4-table legacy schema -> stamps `0001_legacy`, then runs `alembic upgrade head`
  - Unrecognized / partial schema -> refuses to modify and exits non-zero
"""
from __future__ import annotations

import sys
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.db.session import engine  # noqa: E402

LEGACY_TABLES = {"patients", "patient_medications", "assessments", "alerts"}


def _alembic_config(database_url: str | None = None) -> Config:
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    if database_url:
        cfg.set_main_option("sqlalchemy.url", database_url)
    return cfg


def migrate(database_url: str | None = None) -> str:
    cfg = _alembic_config(database_url)

    inspector = inspect(engine)
    existing = set(inspector.get_table_names())
    # Ignore Supabase internal or extension tables if not in public? inspect() defaults to default schema
    if "alembic_version" in existing:
        command.upgrade(cfg, "head")
        return "upgraded_existing_alembic"

    if not existing:
        command.upgrade(cfg, "head")
        return "bootstrapped_empty_db"

    if existing == LEGACY_TABLES:
        command.stamp(cfg, "0001_legacy")
        command.upgrade(cfg, "head")
        return "adopted_legacy_and_upgraded"

    raise RuntimeError(
        f"Refusing to migrate unrecognized schema. Found tables: {sorted(existing)}"
    )


if __name__ == "__main__":
    outcome = migrate()
    print(f"Migration complete: {outcome}")
