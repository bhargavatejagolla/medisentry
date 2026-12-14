"""Phase 7 hardening: org/patient-scoped reassessment idempotency & timeline index."""
from __future__ import annotations

from alembic import op

revision = "0021_phase7_hardening"
down_revision = "0020_longitudinal_monitoring"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("reassessment_requests") as batch_op:
        batch_op.drop_constraint("uq_reassessment_requests_idempotency", type_="unique")
        batch_op.create_unique_constraint(
            "uq_reassessment_requests_org_patient_idem",
            ["organization_id", "patient_id", "idempotency_key"],
        )

    op.create_index(
        "ix_med_changes_med_effective",
        "medication_changes",
        ["patient_medication_id", "effective_at", "recorded_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_med_changes_med_effective", table_name="medication_changes")
    with op.batch_alter_table("reassessment_requests") as batch_op:
        batch_op.drop_constraint("uq_reassessment_requests_org_patient_idem", type_="unique")
        batch_op.create_unique_constraint(
            "uq_reassessment_requests_idempotency",
            ["idempotency_key"],
        )
