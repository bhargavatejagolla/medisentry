"""Phase 7.6–7.7: longitudinal monitoring schedules, reassessment requests, and patient-level RLS."""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from app.db.mixins import GUID

revision = "0020_longitudinal_monitoring"
down_revision = "0019_alert_assignments"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()

    op.create_table(
        "monitoring_schedules",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("organization_id", GUID(), nullable=False),
        sa.Column("patient_id", GUID(), nullable=False),
        sa.Column("cadence_days", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=24), server_default="active", nullable=False),
        sa.Column("last_assessed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("next_due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", GUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("status IN ('active', 'paused')", name="ck_monitoring_schedules_status"),
        sa.CheckConstraint("cadence_days >= 1 AND cadence_days <= 3650", name="ck_monitoring_schedules_cadence"),
        sa.ForeignKeyConstraint(["created_by"], ["profiles.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["patient_id"], ["patients.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("patient_id", name="uq_monitoring_schedules_patient"),
    )
    op.create_index(
        "ix_monitoring_schedules_org_due",
        "monitoring_schedules",
        ["organization_id", "next_due_at"],
        unique=False,
    )

    op.create_table(
        "reassessment_requests",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("organization_id", GUID(), nullable=False),
        sa.Column("patient_id", GUID(), nullable=False),
        sa.Column("trigger_type", sa.String(length=32), nullable=False),
        sa.Column("trigger_ref_id", sa.String(length=128), nullable=True),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=24), server_default="pending", nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_assessment_id", GUID(), nullable=True),
        sa.Column("idempotency_key", sa.String(length=128), nullable=True),
        sa.Column("created_by", GUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "trigger_type IN ('medication_change', 'observation_change', 'condition_change', 'scheduled_due', 'manual')",
            name="ck_reassessment_requests_trigger",
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'completed', 'dismissed')",
            name="ck_reassessment_requests_status",
        ),
        sa.ForeignKeyConstraint(["completed_assessment_id"], ["assessments.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by"], ["profiles.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["patient_id"], ["patients.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("idempotency_key", name="uq_reassessment_requests_idempotency"),
    )
    op.create_index(
        "ix_reassessment_requests_patient_status",
        "reassessment_requests",
        ["patient_id", "status"],
        unique=False,
    )
    op.create_index(
        "ix_reassessment_requests_org_status",
        "reassessment_requests",
        ["organization_id", "status"],
        unique=False,
    )

    if bind.dialect.name == "postgresql":
        for tbl in ("monitoring_schedules", "reassessment_requests"):
            op.execute(f"ALTER TABLE public.{tbl} ENABLE ROW LEVEL SECURITY;")
            op.execute(f"ALTER TABLE public.{tbl} FORCE ROW LEVEL SECURITY;")
            op.execute(
                f"""
                CREATE POLICY {tbl}_select ON public.{tbl}
                FOR SELECT USING (public.medisentry_can_access_patient(patient_id::text, 'read'));
                """
            )
            op.execute(
                f"""
                CREATE POLICY {tbl}_insert ON public.{tbl}
                FOR INSERT WITH CHECK (public.medisentry_can_access_patient(patient_id::text, 'write'));
                """
            )
            op.execute(
                f"""
                CREATE POLICY {tbl}_update ON public.{tbl}
                FOR UPDATE USING (public.medisentry_can_access_patient(patient_id::text, 'write'));
                """
            )
            op.execute(
                f"CREATE POLICY {tbl}_no_delete ON public.{tbl} FOR DELETE USING (false);"
            )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for tbl in ("reassessment_requests", "monitoring_schedules"):
            op.execute(f"DROP POLICY IF EXISTS {tbl}_no_delete ON public.{tbl};")
            op.execute(f"DROP POLICY IF EXISTS {tbl}_update ON public.{tbl};")
            op.execute(f"DROP POLICY IF EXISTS {tbl}_insert ON public.{tbl};")
            op.execute(f"DROP POLICY IF EXISTS {tbl}_select ON public.{tbl};")

    op.drop_index("ix_reassessment_requests_org_status", table_name="reassessment_requests")
    op.drop_index("ix_reassessment_requests_patient_status", table_name="reassessment_requests")
    op.drop_table("reassessment_requests")

    op.drop_index("ix_monitoring_schedules_org_due", table_name="monitoring_schedules")
    op.drop_table("monitoring_schedules")
