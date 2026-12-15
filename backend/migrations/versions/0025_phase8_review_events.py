"""Phase 8.6: Append-only prescription review events with optimistic concurrency and RLS."""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from app.db.mixins import GUID

revision = "0025_phase8_review_events"
down_revision = "0024_phase8_recon_analyses"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    op.create_table(
        "prescription_review_events",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("organization_id", GUID(), nullable=False),
        sa.Column("patient_id", GUID(), nullable=False),
        sa.Column("job_id", GUID(), nullable=False),
        sa.Column("draft_id", GUID(), nullable=True),
        sa.Column("reviewer_id", GUID(), nullable=False),
        sa.Column("event_type", sa.String(32), nullable=False),
        sa.Column("field_name", sa.String(64), nullable=True),
        sa.Column("previous_value_json", sa.Text(), nullable=True),
        sa.Column("new_value_json", sa.Text(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("source_page", sa.Integer(), nullable=True),
        sa.Column("source_bbox_json", sa.Text(), nullable=True),
        sa.Column("extraction_version", sa.Integer(), nullable=True),
        sa.Column("catalogue_version_id", GUID(), nullable=True),
        sa.Column("event_version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("idempotency_key", sa.String(128), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["patient_id"], ["patients.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["job_id"], ["prescription_processing_jobs.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["draft_id"], ["prescription_medication_drafts.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["reviewer_id"], ["profiles.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("job_id", "event_version", name="uq_prescription_review_events_job_ver"),
        sa.CheckConstraint("event_version >= 1", name="ck_prescription_review_events_ver_pos"),
        sa.CheckConstraint(
            "event_type IN ('field_review', 'candidate_select', 'candidate_reject', 'candidate_unresolved', 'draft_decision', 'prescription_verification', 'request_reupload')",
            name="ck_prescription_review_events_type",
        ),
    )
    op.create_index("ix_prescription_review_events_job_created", "prescription_review_events", ["job_id", "created_at"])
    op.create_index("ix_prescription_review_events_patient", "prescription_review_events", ["patient_id", "created_at"])
    op.create_index(
        "uq_prescription_review_events_idem",
        "prescription_review_events",
        ["organization_id", "job_id", "idempotency_key"],
        unique=True,
        sqlite_where=sa.text("idempotency_key IS NOT NULL"),
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )

    if bind.dialect.name == "postgresql":
        tbl = "prescription_review_events"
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
        tbl = "prescription_review_events"
        op.execute(f"DROP POLICY IF EXISTS {tbl}_no_delete ON public.{tbl};")
        op.execute(f"DROP POLICY IF EXISTS {tbl}_no_update ON public.{tbl};")
        op.execute(f"DROP POLICY IF EXISTS {tbl}_insert ON public.{tbl};")
        op.execute(f"DROP POLICY IF EXISTS {tbl}_select ON public.{tbl};")

    op.drop_index("uq_prescription_review_events_idem", table_name="prescription_review_events")
    op.drop_index("ix_prescription_review_events_patient", table_name="prescription_review_events")
    op.drop_index("ix_prescription_review_events_job_created", table_name="prescription_review_events")
    op.drop_table("prescription_review_events")
