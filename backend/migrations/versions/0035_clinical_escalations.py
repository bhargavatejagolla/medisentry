"""Create persisted clinical_escalations table with indexes and RLS policies.

Revision ID: 0035_clinical_escalations
Revises: 0034_recon_identity_perms
Create Date: 2026-12-16
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

from app.db.mixins import GUID

revision = "0035_clinical_escalations"
down_revision = "0034_recon_identity_perms"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "clinical_escalations",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("organization_id", GUID(), nullable=False),
        sa.Column("patient_id", GUID(), nullable=False),
        sa.Column("alert_id", GUID(), nullable=False),
        sa.Column("escalated_by_user_id", GUID(), nullable=False),
        sa.Column("assigned_clinician_user_id", GUID(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("clinical_summary", sa.Text(), nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="open"),
        sa.Column("clinician_response", sa.Text(), nullable=True),
        sa.Column("responded_by_user_id", GUID(), nullable=True),
        sa.Column("responded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["patient_id"], ["patients.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["alert_id"], ["alerts.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["escalated_by_user_id"], ["profiles.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["assigned_clinician_user_id"], ["profiles.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["responded_by_user_id"], ["profiles.id"], ondelete="SET NULL"),
        sa.CheckConstraint(
            "status IN ('open', 'acknowledged', 'responded', 'closed')",
            name="ck_clinical_escalations_status",
        ),
    )
    op.create_index("ix_clinical_escalations_org_status", "clinical_escalations", ["organization_id", "status"])
    op.create_index("ix_clinical_escalations_patient_created", "clinical_escalations", ["patient_id", "created_at"])
    op.create_index("ix_clinical_escalations_alert_created", "clinical_escalations", ["alert_id", "created_at"])
    op.create_index(
        "ix_clinical_escalations_clinician_status",
        "clinical_escalations",
        ["assigned_clinician_user_id", "status"],
    )

    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TABLE public.clinical_escalations ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE public.clinical_escalations FORCE ROW LEVEL SECURITY")
        op.execute("""
          CREATE POLICY clinical_escalations_staff_select
          ON public.clinical_escalations FOR SELECT
          USING (
            public.medisentry_current_user_id() IS NOT NULL
            AND organization_id::text = public.medisentry_current_organization_id()::text
            AND public.medisentry_can_access_patient(patient_id::text, 'read')
          )
        """)
        op.execute("""
          CREATE POLICY clinical_escalations_staff_insert
          ON public.clinical_escalations FOR INSERT
          WITH CHECK (
            public.medisentry_current_user_id() IS NOT NULL
            AND organization_id::text = public.medisentry_current_organization_id()::text
            AND public.medisentry_can_access_patient(patient_id::text, 'write')
          )
        """)
        op.execute("""
          CREATE POLICY clinical_escalations_clinician_update
          ON public.clinical_escalations FOR UPDATE
          USING (
            public.medisentry_current_user_id() IS NOT NULL
            AND organization_id::text = public.medisentry_current_organization_id()::text
            AND public.medisentry_can_access_patient(patient_id::text, 'write')
          )
        """)


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP POLICY IF EXISTS clinical_escalations_clinician_update ON public.clinical_escalations")
        op.execute("DROP POLICY IF EXISTS clinical_escalations_staff_insert ON public.clinical_escalations")
        op.execute("DROP POLICY IF EXISTS clinical_escalations_staff_select ON public.clinical_escalations")
    op.drop_index("ix_clinical_escalations_clinician_status", table_name="clinical_escalations")
    op.drop_index("ix_clinical_escalations_alert_created", table_name="clinical_escalations")
    op.drop_index("ix_clinical_escalations_patient_created", table_name="clinical_escalations")
    op.drop_index("ix_clinical_escalations_org_status", table_name="clinical_escalations")
    op.drop_table("clinical_escalations")
