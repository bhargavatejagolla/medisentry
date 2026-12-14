"""Phase 7 final hardening: partial unique index for pending manual reassessment requests."""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0022_phase7_pending_idx"
down_revision = "0021_phase7_hardening"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        "uq_reassessment_requests_pending_nokey",
        "reassessment_requests",
        ["organization_id", "patient_id", "trigger_type"],
        unique=True,
        sqlite_where=sa.text("status = 'pending' AND idempotency_key IS NULL"),
        postgresql_where=sa.text("status = 'pending' AND idempotency_key IS NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_reassessment_requests_pending_nokey", table_name="reassessment_requests")
