"""Phase 10.10: Persistent organization access requests and operational notifications with RLS.

Revision ID: 0031_phase10_10_access_notifs
Revises: 0030_phase10_7_doc_metadata
Create Date: 2026-12-16
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

from app.db.mixins import GUID

revision = "0031_phase10_10_access_notifs"
down_revision = "0030_phase10_7_doc_metadata"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "organization_access_requests",
        sa.Column("id", GUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("organization_id", GUID(), nullable=False),
        sa.Column("requester_user_id", GUID(), nullable=False),
        sa.Column("request_type", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=24), server_default="pending", nullable=False),
        sa.Column("patient_display_name", sa.String(length=255), nullable=True),
        sa.Column("patient_dob", sa.String(length=32), nullable=True),
        sa.Column("note", sa.String(length=1000), nullable=True),
        sa.Column("reviewed_by", GUID(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_note", sa.String(length=500), nullable=True),
        sa.CheckConstraint(
            "request_type IN ('patient_link', 'staff_clinician', 'staff_pharmacist')",
            name="ck_org_access_request_type",
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'approved', 'rejected')",
            name="ck_org_access_request_status",
        ),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["requester_user_id"], ["profiles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["reviewed_by"], ["profiles.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_org_access_requests_org_status",
        "organization_access_requests",
        ["organization_id", "status"],
        unique=False,
    )
    op.create_index(
        "ix_org_access_requests_user",
        "organization_access_requests",
        ["requester_user_id"],
        unique=False,
    )

    op.create_table(
        "operational_notifications",
        sa.Column("id", GUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("organization_id", GUID(), nullable=False),
        sa.Column("recipient_user_id", GUID(), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("body", sa.String(length=1000), nullable=False),
        sa.Column("resource_type", sa.String(length=64), nullable=True),
        sa.Column("resource_id", sa.String(length=64), nullable=True),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["recipient_user_id"], ["profiles.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_operational_notifications_recipient",
        "operational_notifications",
        ["recipient_user_id", "read_at"],
        unique=False,
    )
    op.create_index(
        "ix_operational_notifications_org",
        "operational_notifications",
        ["organization_id"],
        unique=False,
    )

    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("ALTER TABLE organization_access_requests ENABLE ROW LEVEL SECURITY;")
        op.execute("ALTER TABLE operational_notifications ENABLE ROW LEVEL SECURITY;")
        op.execute(
            """
            CREATE POLICY org_access_requests_self_or_org_select ON organization_access_requests
            FOR SELECT USING (
                requester_user_id::text = public.medisentry_current_user_id()
                OR organization_id::text = public.medisentry_current_organization_id()
            );
            """
        )
        op.execute(
            """
            CREATE POLICY org_access_requests_self_insert ON organization_access_requests
            FOR INSERT WITH CHECK (
                requester_user_id::text = public.medisentry_current_user_id()
            );
            """
        )
        op.execute(
            """
            CREATE POLICY org_access_requests_org_update ON organization_access_requests
            FOR UPDATE USING (
                organization_id::text = public.medisentry_current_organization_id()
            );
            """
        )
        op.execute(
            """
            CREATE POLICY operational_notifications_recipient_select ON operational_notifications
            FOR SELECT USING (
                recipient_user_id::text = public.medisentry_current_user_id()
            );
            """
        )
        op.execute(
            """
            CREATE POLICY operational_notifications_recipient_update ON operational_notifications
            FOR UPDATE USING (
                recipient_user_id::text = public.medisentry_current_user_id()
            );
            """
        )
        op.execute(
            """
            CREATE POLICY operational_notifications_insert ON operational_notifications
            FOR INSERT WITH CHECK (
                public.medisentry_current_user_id() IS NOT NULL
            );
            """
        )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("DROP POLICY IF EXISTS operational_notifications_insert ON operational_notifications;")
        op.execute("DROP POLICY IF EXISTS operational_notifications_recipient_update ON operational_notifications;")
        op.execute("DROP POLICY IF EXISTS operational_notifications_recipient_select ON operational_notifications;")
        op.execute("DROP POLICY IF EXISTS org_access_requests_org_update ON organization_access_requests;")
        op.execute("DROP POLICY IF EXISTS org_access_requests_self_insert ON organization_access_requests;")
        op.execute("DROP POLICY IF EXISTS org_access_requests_self_or_org_select ON organization_access_requests;")
    op.drop_index("ix_operational_notifications_org", table_name="operational_notifications")
    op.drop_index("ix_operational_notifications_recipient", table_name="operational_notifications")
    op.drop_table("operational_notifications")
    op.drop_index("ix_org_access_requests_user", table_name="organization_access_requests")
    op.drop_index("ix_org_access_requests_org_status", table_name="organization_access_requests")
    op.drop_table("organization_access_requests")
