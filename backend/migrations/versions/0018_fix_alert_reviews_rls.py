"""Phase 5 Final Hardening: restore patient-level RLS on alert_reviews and require write access + reviewer identity."""
from __future__ import annotations

from alembic import op

revision = "0018_fix_alert_reviews_rls"
down_revision = "0017_review_history_and_rls"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        # Remove overly broad org-only policies introduced in 0017
        op.execute("DROP POLICY IF EXISTS alert_reviews_append_only_select ON public.alert_reviews;")
        op.execute("DROP POLICY IF EXISTS alert_reviews_append_only_insert ON public.alert_reviews;")

        # Ensure patient-level SELECT and strict write + authenticated reviewer_id INSERT
        op.execute("DROP POLICY IF EXISTS alert_reviews_select ON public.alert_reviews;")
        op.execute("DROP POLICY IF EXISTS alert_reviews_insert ON public.alert_reviews;")
        op.execute(
            """
            CREATE POLICY alert_reviews_select ON public.alert_reviews
            FOR SELECT USING (public.medisentry_can_access_alert(alert_id::text, 'read'));
            """
        )
        op.execute(
            """
            CREATE POLICY alert_reviews_insert ON public.alert_reviews
            FOR INSERT WITH CHECK (
                public.medisentry_can_access_alert(alert_id::text, 'write')
                AND reviewer_id IS NOT NULL
                AND reviewer_id::text = public.medisentry_current_user_id()
            );
            """
        )
        # Keep UPDATE and DELETE prohibited
        op.execute("DROP POLICY IF EXISTS alert_reviews_no_update ON public.alert_reviews;")
        op.execute("DROP POLICY IF EXISTS alert_reviews_no_delete ON public.alert_reviews;")
        op.execute(
            "CREATE POLICY alert_reviews_no_update ON public.alert_reviews FOR UPDATE USING (false);"
        )
        op.execute(
            "CREATE POLICY alert_reviews_no_delete ON public.alert_reviews FOR DELETE USING (false);"
        )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("DROP POLICY IF EXISTS alert_reviews_insert ON public.alert_reviews;")
        op.execute(
            """
            CREATE POLICY alert_reviews_insert ON public.alert_reviews
            FOR INSERT WITH CHECK (
                public.medisentry_can_access_alert(alert_id::text, 'read')
                AND (reviewer_id IS NULL OR reviewer_id::text = public.medisentry_current_user_id())
            );
            """
        )
