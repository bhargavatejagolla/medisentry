"""patient identity and registry fields

Revision ID: 0006_patient_identity
Revises: 0005_storage_audit
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0006_patient_identity"
down_revision = "0005_storage_audit"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("patients", sa.Column("display_name", sa.String(length=255), nullable=True))
    op.add_column("patients", sa.Column("preferred_name", sa.String(length=255), nullable=True))
    op.add_column("patients", sa.Column("date_of_birth", sa.Date(), nullable=True))
    op.create_index("ix_patients_org_display_name", "patients", ["organization_id", "display_name"])
    op.create_index("ix_patients_org_archived_created", "patients", ["organization_id", "archived_at", "created_at"])
    if op.get_bind().dialect.name == "postgresql":
        op.execute("""
        CREATE OR REPLACE FUNCTION public.medisentry_has_possible_patient_duplicate(
          p_display_name text, p_date_of_birth date
        ) RETURNS boolean
        LANGUAGE sql STABLE SECURITY DEFINER
        SET search_path = pg_catalog, public
        SET row_security = off
        AS $$
          SELECT EXISTS (
            SELECT 1
            FROM public.patients p
            JOIN public.organization_memberships m
              ON m.organization_id = p.organization_id
             AND m.user_id::text = public.medisentry_current_user_id()
             AND m.status = 'active'
            JOIN public.organizations o
              ON o.id = p.organization_id AND o.status = 'active'
            JOIN public.role_permissions rp ON rp.role_id = m.role_id
            JOIN public.permissions perm ON perm.id = rp.permission_id
            WHERE p.organization_id::text = public.medisentry_current_organization_id()
              AND p.archived_at IS NULL
              AND lower(btrim(p.display_name)) = lower(btrim(p_display_name))
              AND p.date_of_birth = p_date_of_birth
              AND perm.code = 'patient.create'
              AND current_setting('app.permission', true) = 'patient.create'
          )
        $$;
        """)
        op.execute("REVOKE ALL ON FUNCTION public.medisentry_has_possible_patient_duplicate(text,date) FROM PUBLIC, anon")
        op.execute("GRANT EXECUTE ON FUNCTION public.medisentry_has_possible_patient_duplicate(text,date) TO authenticated, service_role")


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP FUNCTION IF EXISTS public.medisentry_has_possible_patient_duplicate(text,date)")
    op.drop_index("ix_patients_org_archived_created", table_name="patients")
    op.drop_index("ix_patients_org_display_name", table_name="patients")
    op.drop_column("patients", "date_of_birth")
    op.drop_column("patients", "preferred_name")
    op.drop_column("patients", "display_name")
