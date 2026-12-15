"""Phase 8.5: Append-only prescription reconciliation analysis snapshots and RLS."""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from app.db.mixins import GUID

revision = "0024_phase8_recon_analyses"
down_revision = "0023_phase8_prescription"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    op.create_table(
        "prescription_reconciliation_analyses",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("organization_id", GUID(), nullable=False),
        sa.Column("patient_id", GUID(), nullable=False),
        sa.Column("job_id", GUID(), nullable=False),
        sa.Column("requested_by", GUID(), nullable=False),
        sa.Column("analysis_version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("verification_gate_passed", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("patient_history_incomplete", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("summary_json", sa.Text(), nullable=False),
        sa.Column("findings_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["patient_id"], ["patients.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["job_id"], ["prescription_processing_jobs.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["requested_by"], ["profiles.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("job_id", "analysis_version", name="uq_prescription_recon_analysis_ver"),
        sa.CheckConstraint("analysis_version >= 1", name="ck_prescription_recon_analysis_ver_pos"),
    )
    op.create_index(
        "ix_prescription_recon_analyses_patient",
        "prescription_reconciliation_analyses",
        ["patient_id", "created_at"],
    )

    if bind.dialect.name == "postgresql":
        tbl = "prescription_reconciliation_analyses"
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
        op.execute(f"CREATE POLICY {tbl}_no_update ON public.{tbl} FOR UPDATE USING (false);")
        op.execute(f"CREATE POLICY {tbl}_no_delete ON public.{tbl} FOR DELETE USING (false);")


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        tbl = "prescription_reconciliation_analyses"
        op.execute(f"DROP POLICY IF EXISTS {tbl}_no_delete ON public.{tbl};")
        op.execute(f"DROP POLICY IF EXISTS {tbl}_no_update ON public.{tbl};")
        op.execute(f"DROP POLICY IF EXISTS {tbl}_insert ON public.{tbl};")
        op.execute(f"DROP POLICY IF EXISTS {tbl}_select ON public.{tbl};")

    op.drop_index("ix_prescription_recon_analyses_patient", table_name="prescription_reconciliation_analyses")
    op.drop_table("prescription_reconciliation_analyses")
