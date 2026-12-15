"""Phase 9.5-9.9 hardening: PostgreSQL RLS policies and single-deployed-model partial unique index.

Revision ID: 0027_phase9_rls_active
Revises: 0026_phase9_intel_persist
Create Date: 2026-12-15
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0027_phase9_rls_active"
down_revision = "0026_phase9_intel_persist"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    op.create_index(
        "uq_intel_model_registry_one_deployed",
        "intelligence_model_registry",
        ["status"],
        unique=True,
        sqlite_where=sa.text("status = 'deployed'"),
        postgresql_where=sa.text("status = 'deployed'"),
    )

    if bind.dialect.name == "postgresql":
        # 1. Organization-scoped feedback tables
        for tbl in ("intelligence_feedback_events", "intelligence_feedback_audits"):
            op.execute(f"ALTER TABLE public.{tbl} ENABLE ROW LEVEL SECURITY;")
            op.execute(f"ALTER TABLE public.{tbl} FORCE ROW LEVEL SECURITY;")
            op.execute(
                f"""
                CREATE POLICY {tbl}_org_select ON public.{tbl}
                FOR SELECT USING (
                    public.medisentry_current_user_id() IS NOT NULL
                    AND organization_id::text = public.medisentry_current_organization_id()::text
                );
                """
            )
            op.execute(
                f"""
                CREATE POLICY {tbl}_org_insert ON public.{tbl}
                FOR INSERT WITH CHECK (
                    public.medisentry_current_user_id() IS NOT NULL
                    AND organization_id::text = public.medisentry_current_organization_id()::text
                );
                """
            )

        op.execute(
            """
            CREATE POLICY intelligence_feedback_events_org_update ON public.intelligence_feedback_events
            FOR UPDATE USING (
                public.medisentry_current_user_id() IS NOT NULL
                AND organization_id::text = public.medisentry_current_organization_id()::text
            )
            WITH CHECK (
                public.medisentry_current_user_id() IS NOT NULL
                AND organization_id::text = public.medisentry_current_organization_id()::text
            );
            """
        )
        op.execute("CREATE POLICY intelligence_feedback_events_no_delete ON public.intelligence_feedback_events FOR DELETE USING (false);")
        op.execute("CREATE POLICY intelligence_feedback_audits_no_update ON public.intelligence_feedback_audits FOR UPDATE USING (false);")
        op.execute("CREATE POLICY intelligence_feedback_audits_no_delete ON public.intelligence_feedback_audits FOR DELETE USING (false);")

        # 2. Platform governance tables (authenticated org context required; audits append-only)
        for tbl in ("evidence_sources", "evidence_chunks", "intelligence_model_registry", "intelligence_model_audits"):
            op.execute(f"ALTER TABLE public.{tbl} ENABLE ROW LEVEL SECURITY;")
            op.execute(f"ALTER TABLE public.{tbl} FORCE ROW LEVEL SECURITY;")
            op.execute(
                f"""
                CREATE POLICY {tbl}_auth_select ON public.{tbl}
                FOR SELECT USING (
                    public.medisentry_current_user_id() IS NOT NULL
                    AND public.medisentry_current_organization_id() IS NOT NULL
                );
                """
            )
            op.execute(
                f"""
                CREATE POLICY {tbl}_auth_insert ON public.{tbl}
                FOR INSERT WITH CHECK (
                    public.medisentry_current_user_id() IS NOT NULL
                    AND public.medisentry_current_organization_id() IS NOT NULL
                );
                """
            )

        for tbl in ("evidence_sources", "evidence_chunks", "intelligence_model_registry"):
            op.execute(
                f"""
                CREATE POLICY {tbl}_auth_update ON public.{tbl}
                FOR UPDATE USING (
                    public.medisentry_current_user_id() IS NOT NULL
                    AND public.medisentry_current_organization_id() IS NOT NULL
                )
                WITH CHECK (
                    public.medisentry_current_user_id() IS NOT NULL
                    AND public.medisentry_current_organization_id() IS NOT NULL
                );
                """
            )
        op.execute("CREATE POLICY intelligence_model_audits_no_update ON public.intelligence_model_audits FOR UPDATE USING (false);")
        op.execute("CREATE POLICY intelligence_model_audits_no_delete ON public.intelligence_model_audits FOR DELETE USING (false);")


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("DROP POLICY IF EXISTS intelligence_model_audits_no_delete ON public.intelligence_model_audits;")
        op.execute("DROP POLICY IF EXISTS intelligence_model_audits_no_update ON public.intelligence_model_audits;")
        for tbl in ("evidence_sources", "evidence_chunks", "intelligence_model_registry"):
            op.execute(f"DROP POLICY IF EXISTS {tbl}_auth_update ON public.{tbl};")
        for tbl in ("evidence_sources", "evidence_chunks", "intelligence_model_registry", "intelligence_model_audits"):
            op.execute(f"DROP POLICY IF EXISTS {tbl}_auth_insert ON public.{tbl};")
            op.execute(f"DROP POLICY IF EXISTS {tbl}_auth_select ON public.{tbl};")
        op.execute("DROP POLICY IF EXISTS intelligence_feedback_audits_no_delete ON public.intelligence_feedback_audits;")
        op.execute("DROP POLICY IF EXISTS intelligence_feedback_audits_no_update ON public.intelligence_feedback_audits;")
        op.execute("DROP POLICY IF EXISTS intelligence_feedback_events_no_delete ON public.intelligence_feedback_events;")
        op.execute("DROP POLICY IF EXISTS intelligence_feedback_events_org_update ON public.intelligence_feedback_events;")
        for tbl in ("intelligence_feedback_events", "intelligence_feedback_audits"):
            op.execute(f"DROP POLICY IF EXISTS {tbl}_org_insert ON public.{tbl};")
            op.execute(f"DROP POLICY IF EXISTS {tbl}_org_select ON public.{tbl};")

    op.drop_index("uq_intel_model_registry_one_deployed", table_name="intelligence_model_registry")
