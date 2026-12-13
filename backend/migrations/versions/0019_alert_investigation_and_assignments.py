"""Phase 6.3–6.4: alert investigation status, clinician assignments, and append-only RLS."""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from app.db.mixins import GUID

revision = "0019_alert_assignments"
down_revision = "0018_fix_alert_reviews_rls"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()

    # 1. Add assigned_to_user_id to alerts
    with op.batch_alter_table("alerts") as batch_op:
        batch_op.add_column(sa.Column("assigned_to_user_id", GUID(), nullable=True))
        batch_op.create_foreign_key(
            "fk_alerts_assigned_to_user_id_profiles",
            "profiles",
            ["assigned_to_user_id"],
            ["id"],
            ondelete="SET NULL",
        )
    op.create_index("ix_alerts_assigned_to", "alerts", ["assigned_to_user_id"], unique=False)

    # 2. Expand ck_alert_review_decision to include 'investigate'
    if bind.dialect.name == "postgresql":
        op.execute("ALTER TABLE public.alert_reviews DROP CONSTRAINT IF EXISTS ck_alert_review_decision;")
        op.execute(
            """
            ALTER TABLE public.alert_reviews
            ADD CONSTRAINT ck_alert_review_decision
            CHECK (decision IN ('acknowledge', 'investigate', 'escalate', 'dismiss', 'reopen', 'resolve'));
            """
        )

    # 3. Create append-only alert_assignments table
    op.create_table(
        "alert_assignments",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("alert_id", GUID(), nullable=False),
        sa.Column("assigned_to_user_id", GUID(), nullable=True),
        sa.Column("assigned_by_user_id", GUID(), nullable=True),
        sa.Column("previous_assignee_id", GUID(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column(
            "assigned_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["alert_id"], ["alerts.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["assigned_to_user_id"], ["profiles.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["assigned_by_user_id"], ["profiles.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["previous_assignee_id"], ["profiles.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_alert_assignments_alert_assigned",
        "alert_assignments",
        ["alert_id", "assigned_at"],
        unique=False,
    )
    op.create_index(
        "ix_alert_assignments_assignee",
        "alert_assignments",
        ["assigned_to_user_id"],
        unique=False,
    )

    # 4. Enforce patient-level append-only RLS on alert_assignments
    if bind.dialect.name == "postgresql":
        op.execute("ALTER TABLE public.alert_assignments ENABLE ROW LEVEL SECURITY;")
        op.execute("ALTER TABLE public.alert_assignments FORCE ROW LEVEL SECURITY;")
        op.execute(
            """
            CREATE POLICY alert_assignments_select ON public.alert_assignments
            FOR SELECT USING (public.medisentry_can_access_alert(alert_id::text, 'read'));
            """
        )
        op.execute(
            """
            CREATE POLICY alert_assignments_insert ON public.alert_assignments
            FOR INSERT WITH CHECK (
                public.medisentry_can_access_alert(alert_id::text, 'write')
                AND assigned_by_user_id IS NOT NULL
                AND assigned_by_user_id::text = public.medisentry_current_user_id()
            );
            """
        )
        op.execute(
            "CREATE POLICY alert_assignments_no_update ON public.alert_assignments FOR UPDATE USING (false);"
        )
        op.execute(
            "CREATE POLICY alert_assignments_no_delete ON public.alert_assignments FOR DELETE USING (false);"
        )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("DROP POLICY IF EXISTS alert_assignments_no_delete ON public.alert_assignments;")
        op.execute("DROP POLICY IF EXISTS alert_assignments_no_update ON public.alert_assignments;")
        op.execute("DROP POLICY IF EXISTS alert_assignments_insert ON public.alert_assignments;")
        op.execute("DROP POLICY IF EXISTS alert_assignments_select ON public.alert_assignments;")

    op.drop_index("ix_alert_assignments_assignee", table_name="alert_assignments")
    op.drop_index("ix_alert_assignments_alert_assigned", table_name="alert_assignments")
    op.drop_table("alert_assignments")

    if bind.dialect.name == "postgresql":
        op.execute("ALTER TABLE public.alert_reviews DROP CONSTRAINT IF EXISTS ck_alert_review_decision;")
        op.execute(
            """
            ALTER TABLE public.alert_reviews
            ADD CONSTRAINT ck_alert_review_decision
            CHECK (decision IN ('acknowledge', 'escalate', 'dismiss', 'reopen', 'resolve'));
            """
        )

    op.drop_index("ix_alerts_assigned_to", table_name="alerts")
    with op.batch_alter_table("alerts") as batch_op:
        batch_op.drop_constraint("fk_alerts_assigned_to_user_id_profiles", type_="foreignkey")
        batch_op.drop_column("assigned_to_user_id")
