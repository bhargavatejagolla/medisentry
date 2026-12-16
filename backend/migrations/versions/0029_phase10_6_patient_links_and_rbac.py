"""Phase 10.6: Patient-to-user identity links (with PostgreSQL RLS) and patient self-service permissions.

Revision ID: 0029_phase10_6_patient_links
Revises: 0028_granular_roles
Create Date: 2026-12-16
"""

from __future__ import annotations

import hashlib
from uuid import UUID

import sqlalchemy as sa
from alembic import op

from app.db.mixins import GUID

revision = "0029_phase10_6_patient_links"
down_revision = "0028_granular_roles"
branch_labels = None
depends_on = None

PATIENT_PERMISSIONS = {
    "patient.own.read": "View own verified patient medication and safety records.",
    "patient.own.document.upload": "Upload own prescription documents for review.",
    "patient.own.correction.request": "Submit medication correction or clarification requests.",
}


def _id(namespace: str, key: str) -> str:
    digest = hashlib.sha256(f"medisentry:{namespace}:{key}".encode()).digest()[:16]
    return str(UUID(bytes=digest, version=4))


def upgrade() -> None:
    bind = op.get_bind()
    op.create_table(
        "patient_user_links",
        sa.Column("organization_id", GUID(), nullable=False),
        sa.Column("patient_id", GUID(), nullable=False),
        sa.Column("user_id", GUID(), nullable=False),
        sa.Column("verification_status", sa.String(length=32), nullable=False),
        sa.Column("verified_by", GUID(), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("id", GUID(), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["patient_id"], ["patients.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["user_id"], ["profiles.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["verified_by"], ["profiles.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("patient_id", "user_id", name="uq_patient_user_link"),
        sa.CheckConstraint(
            "verification_status IN ('pending', 'verified', 'revoked')",
            name="ck_patient_user_links_status",
        ),
    )
    op.create_index("ix_patient_user_links_user", "patient_user_links", ["user_id", "verification_status"])

    if bind.dialect.name == "postgresql":
        op.execute("ALTER TABLE public.patient_user_links ENABLE ROW LEVEL SECURITY;")
        op.execute("ALTER TABLE public.patient_user_links FORCE ROW LEVEL SECURITY;")
        op.execute(
            """
            CREATE POLICY patient_user_links_select ON public.patient_user_links
            FOR SELECT USING (
                user_id::text = public.medisentry_current_user_id()::text
                OR organization_id::text = public.medisentry_current_organization_id()::text
            );
            """
        )
        op.execute(
            """
            CREATE POLICY patient_user_links_org_write ON public.patient_user_links
            FOR INSERT WITH CHECK (
                organization_id::text = public.medisentry_current_organization_id()::text
            );
            """
        )
        op.execute(
            """
            CREATE POLICY patient_user_links_org_update ON public.patient_user_links
            FOR UPDATE USING (
                organization_id::text = public.medisentry_current_organization_id()::text
            )
            WITH CHECK (
                organization_id::text = public.medisentry_current_organization_id()::text
            );
            """
        )
        op.execute("CREATE POLICY patient_user_links_no_delete ON public.patient_user_links FOR DELETE USING (false);")

    perm_table = sa.table("permissions", sa.column("id", GUID()), sa.column("code", sa.String(128)), sa.column("description", sa.Text()))
    role_table = sa.table("roles", sa.column("id", GUID()), sa.column("name", sa.String(64)), sa.column("description", sa.Text()))
    rp_table = sa.table("role_permissions", sa.column("role_id", GUID()), sa.column("permission_id", GUID()))

    op.bulk_insert(
        perm_table,
        [{"id": _id("permission", k), "code": k, "description": v} for k, v in PATIENT_PERMISSIONS.items()],
    )
    op.bulk_insert(
        role_table,
        [{"id": _id("role", "patient"), "name": "patient", "description": "Linked patient with access strictly to own records."}],
    )
    op.bulk_insert(
        rp_table,
        [{"role_id": _id("role", "patient"), "permission_id": _id("permission", k)} for k in PATIENT_PERMISSIONS],
    )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("DROP POLICY IF EXISTS patient_user_links_no_delete ON public.patient_user_links;")
        op.execute("DROP POLICY IF EXISTS patient_user_links_org_update ON public.patient_user_links;")
        op.execute("DROP POLICY IF EXISTS patient_user_links_org_write ON public.patient_user_links;")
        op.execute("DROP POLICY IF EXISTS patient_user_links_select ON public.patient_user_links;")

    op.execute(f"DELETE FROM role_permissions WHERE role_id = '{_id('role', 'patient')}'")
    op.execute(f"DELETE FROM roles WHERE id = '{_id('role', 'patient')}'")
    perm_ids = ",".join(f"'{_id('permission', k)}'" for k in PATIENT_PERMISSIONS)
    op.execute(f"DELETE FROM permissions WHERE id IN ({perm_ids})")

    op.drop_index("ix_patient_user_links_user", table_name="patient_user_links")
    op.drop_table("patient_user_links")
