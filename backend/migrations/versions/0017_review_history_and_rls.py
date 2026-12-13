"""Phase 5.10-H1: structured alert review history, alert version concurrency, and append-only RLS."""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0017_review_history_and_rls"
down_revision = "0016_clinical_evidence_ddi"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "alerts",
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
    )
    op.add_column(
        "alert_reviews",
        sa.Column("previous_status", sa.String(length=32), nullable=True),
    )
    op.add_column(
        "alert_reviews",
        sa.Column("new_status", sa.String(length=32), nullable=True),
    )
    op.add_column(
        "alert_reviews",
        sa.Column("note", sa.Text(), nullable=True),
    )
    op.add_column(
        "alert_reviews",
        sa.Column("reviewer_role", sa.String(length=64), nullable=True),
    )

    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("ALTER TABLE alert_reviews ENABLE ROW LEVEL SECURITY;")
        op.execute("DROP POLICY IF EXISTS alert_reviews_append_only_select ON alert_reviews;")
        op.execute("DROP POLICY IF EXISTS alert_reviews_append_only_insert ON alert_reviews;")
        op.execute("DROP POLICY IF EXISTS alert_reviews_no_update ON alert_reviews;")
        op.execute("DROP POLICY IF EXISTS alert_reviews_no_delete ON alert_reviews;")
        op.execute(
            """
            CREATE POLICY alert_reviews_append_only_select ON alert_reviews
            FOR SELECT USING (
                EXISTS (
                    SELECT 1
                    FROM alerts a
                    JOIN assessments s ON s.id = a.assessment_id
                    JOIN patients p ON p.id = s.patient_id
                    WHERE a.id = alert_reviews.alert_id
                      AND p.organization_id::text = current_setting('app.organization_id', true)
                )
            );
            """
        )
        op.execute(
            """
            CREATE POLICY alert_reviews_append_only_insert ON alert_reviews
            FOR INSERT WITH CHECK (
                EXISTS (
                    SELECT 1
                    FROM alerts a
                    JOIN assessments s ON s.id = a.assessment_id
                    JOIN patients p ON p.id = s.patient_id
                    WHERE a.id = alert_reviews.alert_id
                      AND p.organization_id::text = current_setting('app.organization_id', true)
                )
            );
            """
        )
        op.execute(
            "CREATE POLICY alert_reviews_no_update ON alert_reviews FOR UPDATE USING (false);"
        )
        op.execute(
            "CREATE POLICY alert_reviews_no_delete ON alert_reviews FOR DELETE USING (false);"
        )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("DROP POLICY IF EXISTS alert_reviews_no_delete ON alert_reviews;")
        op.execute("DROP POLICY IF EXISTS alert_reviews_no_update ON alert_reviews;")
        op.execute("DROP POLICY IF EXISTS alert_reviews_append_only_insert ON alert_reviews;")
        op.execute("DROP POLICY IF EXISTS alert_reviews_append_only_select ON alert_reviews;")
    op.drop_column("alert_reviews", "reviewer_role")
    op.drop_column("alert_reviews", "note")
    op.drop_column("alert_reviews", "new_status")
    op.drop_column("alert_reviews", "previous_status")
    op.drop_column("alerts", "version")
