"""Add version and idempotency tracking to clinical_escalations.

Revision ID: 0036_escalation_versioning
Revises: 0035_clinical_escalations
Create Date: 2026-12-17
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0036_escalation_versioning"
down_revision = "0035_clinical_escalations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "clinical_escalations",
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
    )
    op.add_column(
        "clinical_escalations",
        sa.Column("last_idempotency_key", sa.String(128), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("clinical_escalations", "last_idempotency_key")
    op.drop_column("clinical_escalations", "version")
