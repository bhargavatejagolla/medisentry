"""Phase 8.1: Prescription intelligence tables and PostgreSQL RLS policies."""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from app.db.mixins import GUID

revision = "0023_phase8_prescription"
down_revision = "0022_phase7_pending_idx"
branch_labels = None
depends_on = None


def _uuid_col(name: str, nullable: bool = False) -> sa.Column[str]:
    return sa.Column(name, GUID(), nullable=nullable)


def upgrade() -> None:
    bind = op.get_bind()

    op.create_table(
        "prescription_processing_jobs",
        _uuid_col("id", nullable=False),
        _uuid_col("organization_id", nullable=False),
        _uuid_col("patient_id", nullable=False),
        _uuid_col("document_id", nullable=False),
        _uuid_col("requested_by", nullable=False),
        sa.Column("status", sa.String(24), server_default="queued", nullable=False),
        sa.Column("engine_name", sa.String(64), nullable=True),
        sa.Column("engine_version", sa.String(64), nullable=True),
        sa.Column("attempt_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("idempotency_key", sa.String(128), nullable=True),
        sa.Column("error_code", sa.String(64), nullable=True),
        sa.Column("error_message_sanitized", sa.String(500), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["patient_id"], ["patients.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["document_id"], ["patient_documents.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["requested_by"], ["profiles.id"], ondelete="RESTRICT"),
        sa.CheckConstraint(
            "status IN ('queued', 'processing', 'needs_review', 'verified', 'applied', 'failed', 'rejected')",
            name="ck_prescription_jobs_status",
        ),
        sa.CheckConstraint("attempt_count >= 0", name="ck_prescription_jobs_attempts_nonneg"),
    )
    op.create_index("ix_prescription_jobs_patient_created", "prescription_processing_jobs", ["patient_id", "created_at"])
    op.create_index("ix_prescription_jobs_document_created", "prescription_processing_jobs", ["document_id", "created_at"])
    op.create_index("ix_prescription_jobs_org_status", "prescription_processing_jobs", ["organization_id", "status"])
    op.create_index(
        "uq_prescription_jobs_active_doc",
        "prescription_processing_jobs",
        ["document_id"],
        unique=True,
        sqlite_where=sa.text("status IN ('queued', 'processing')"),
        postgresql_where=sa.text("status IN ('queued', 'processing')"),
    )
    op.create_index(
        "uq_prescription_jobs_idempotency",
        "prescription_processing_jobs",
        ["organization_id", "document_id", "idempotency_key"],
        unique=True,
        sqlite_where=sa.text("idempotency_key IS NOT NULL"),
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )

    op.create_table(
        "prescription_pages",
        _uuid_col("id", nullable=False),
        _uuid_col("organization_id", nullable=False),
        _uuid_col("patient_id", nullable=False),
        _uuid_col("job_id", nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=False),
        sa.Column("width_px", sa.Integer(), nullable=True),
        sa.Column("height_px", sa.Integer(), nullable=True),
        sa.Column("dpi", sa.Integer(), nullable=True),
        sa.Column("rotation_deg", sa.Integer(), server_default="0", nullable=False),
        sa.Column("preprocess_profile", sa.String(64), nullable=True),
        sa.Column("page_ocr_confidence", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["patient_id"], ["patients.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["job_id"], ["prescription_processing_jobs.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("job_id", "page_number", name="uq_prescription_pages_job_num"),
        sa.CheckConstraint("page_number >= 1", name="ck_prescription_pages_num_pos"),
    )
    op.create_index("ix_prescription_pages_patient_job", "prescription_pages", ["patient_id", "job_id"])

    op.create_table(
        "prescription_extractions",
        _uuid_col("id", nullable=False),
        _uuid_col("organization_id", nullable=False),
        _uuid_col("patient_id", nullable=False),
        _uuid_col("job_id", nullable=False),
        _uuid_col("page_id", nullable=False),
        sa.Column("extraction_version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("extractor_type", sa.String(32), server_default="deterministic_layout", nullable=False),
        sa.Column("raw_text", sa.Text(), nullable=True),
        sa.Column("layout_json", sa.Text(), nullable=True),
        sa.Column("header_json", sa.Text(), nullable=True),
        sa.Column("overall_ocr_confidence", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["patient_id"], ["patients.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["job_id"], ["prescription_processing_jobs.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["page_id"], ["prescription_pages.id"], ondelete="RESTRICT"),
        sa.CheckConstraint(
            "extractor_type IN ('deterministic_layout', 'llm_assisted')",
            name="ck_prescription_extractions_type",
        ),
        sa.CheckConstraint("extraction_version >= 1", name="ck_prescription_extractions_ver_pos"),
    )
    op.create_index("ix_prescription_extractions_job_page", "prescription_extractions", ["job_id", "page_id"])
    op.create_index("ix_prescription_extractions_patient", "prescription_extractions", ["patient_id", "created_at"])

    op.create_table(
        "prescription_medication_drafts",
        _uuid_col("id", nullable=False),
        _uuid_col("organization_id", nullable=False),
        _uuid_col("patient_id", nullable=False),
        _uuid_col("job_id", nullable=False),
        _uuid_col("extraction_id", nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=False),
        sa.Column("line_index", sa.Integer(), nullable=False),
        sa.Column("raw_line_text", sa.Text(), nullable=False),
        sa.Column("medication_name", sa.String(255), nullable=True),
        sa.Column("strength", sa.String(120), nullable=True),
        sa.Column("dosage_form", sa.String(120), nullable=True),
        sa.Column("route", sa.String(120), nullable=True),
        sa.Column("dose", sa.String(120), nullable=True),
        sa.Column("frequency", sa.String(120), nullable=True),
        sa.Column("duration", sa.String(120), nullable=True),
        sa.Column("instructions", sa.Text(), nullable=True),
        sa.Column("bbox_json", sa.Text(), nullable=True),
        sa.Column("ocr_confidence", sa.Float(), nullable=True),
        sa.Column("extraction_confidence", sa.Float(), nullable=True),
        sa.Column("resolution_confidence", sa.Float(), nullable=True),
        _uuid_col("catalogue_version_id", nullable=True),
        sa.Column("resolution_outcome", sa.String(32), nullable=True),
        _uuid_col("resolved_concept_id", nullable=True),
        _uuid_col("resolved_product_id", nullable=True),
        sa.Column("candidates_json", sa.Text(), nullable=True),
        sa.Column("review_status", sa.String(24), server_default="pending", nullable=False),
        sa.Column("final_medication_name", sa.String(255), nullable=True),
        sa.Column("final_strength", sa.String(120), nullable=True),
        sa.Column("final_dosage_form", sa.String(120), nullable=True),
        sa.Column("final_route", sa.String(120), nullable=True),
        sa.Column("final_dose", sa.String(120), nullable=True),
        sa.Column("final_frequency", sa.String(120), nullable=True),
        sa.Column("final_duration", sa.String(120), nullable=True),
        sa.Column("final_instructions", sa.Text(), nullable=True),
        _uuid_col("reviewed_by", nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["patient_id"], ["patients.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["job_id"], ["prescription_processing_jobs.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["extraction_id"], ["prescription_extractions.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["reviewed_by"], ["profiles.id"], ondelete="RESTRICT"),
        sa.CheckConstraint(
            "review_status IN ('pending', 'confirmed', 'edited', 'rejected')",
            name="ck_prescription_drafts_review_status",
        ),
        sa.CheckConstraint("page_number >= 1", name="ck_prescription_drafts_page_pos"),
        sa.CheckConstraint("line_index >= 0", name="ck_prescription_drafts_line_nonneg"),
    )
    op.create_index("ix_prescription_drafts_job_line", "prescription_medication_drafts", ["job_id", "page_number", "line_index"])
    op.create_index("ix_prescription_drafts_patient_status", "prescription_medication_drafts", ["patient_id", "review_status"])

    op.create_table(
        "prescription_verifications",
        _uuid_col("id", nullable=False),
        _uuid_col("organization_id", nullable=False),
        _uuid_col("patient_id", nullable=False),
        _uuid_col("job_id", nullable=False),
        _uuid_col("verified_by", nullable=False),
        sa.Column("decision", sa.String(24), nullable=False),
        sa.Column("patient_identity_confirmed", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["patient_id"], ["patients.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["job_id"], ["prescription_processing_jobs.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["verified_by"], ["profiles.id"], ondelete="RESTRICT"),
        sa.CheckConstraint(
            "decision IN ('approved', 'rejected', 'needs_reupload')",
            name="ck_prescription_verifications_decision",
        ),
    )
    op.create_index("ix_prescription_verifications_job", "prescription_verifications", ["job_id", "verified_at"])
    op.create_index("ix_prescription_verifications_patient", "prescription_verifications", ["patient_id", "verified_at"])

    op.create_table(
        "prescription_reconciliations",
        _uuid_col("id", nullable=False),
        _uuid_col("organization_id", nullable=False),
        _uuid_col("patient_id", nullable=False),
        _uuid_col("job_id", nullable=False),
        _uuid_col("verification_id", nullable=False),
        _uuid_col("reconciliation_session_id", nullable=False),
        _uuid_col("reassessment_request_id", nullable=True),
        _uuid_col("applied_by", nullable=False),
        sa.Column("applied_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["patient_id"], ["patients.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["job_id"], ["prescription_processing_jobs.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["verification_id"], ["prescription_verifications.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["reconciliation_session_id"], ["medication_reconciliation_sessions.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["reassessment_request_id"], ["reassessment_requests.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["applied_by"], ["profiles.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("job_id", name="uq_prescription_reconciliations_job"),
    )
    op.create_index("ix_prescription_reconciliations_patient", "prescription_reconciliations", ["patient_id", "applied_at"])

    if bind.dialect.name == "postgresql":
        mutable_tables = (
            "prescription_processing_jobs",
            "prescription_pages",
            "prescription_medication_drafts",
        )
        append_only_tables = (
            "prescription_extractions",
            "prescription_verifications",
            "prescription_reconciliations",
        )
        for tbl in mutable_tables + append_only_tables:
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
            op.execute(
                f"CREATE POLICY {tbl}_no_delete ON public.{tbl} FOR DELETE USING (false);"
            )

        for tbl in mutable_tables:
            op.execute(
                f"""
                CREATE POLICY {tbl}_update ON public.{tbl}
                FOR UPDATE USING (public.medisentry_can_access_patient(patient_id::text, 'write'));
                """
            )
        for tbl in append_only_tables:
            op.execute(
                f"CREATE POLICY {tbl}_no_update ON public.{tbl} FOR UPDATE USING (false);"
            )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        mutable_tables = (
            "prescription_processing_jobs",
            "prescription_pages",
            "prescription_medication_drafts",
        )
        append_only_tables = (
            "prescription_extractions",
            "prescription_verifications",
            "prescription_reconciliations",
        )
        for tbl in append_only_tables:
            op.execute(f"DROP POLICY IF EXISTS {tbl}_no_update ON public.{tbl};")
        for tbl in mutable_tables:
            op.execute(f"DROP POLICY IF EXISTS {tbl}_update ON public.{tbl};")
        for tbl in mutable_tables + append_only_tables:
            op.execute(f"DROP POLICY IF EXISTS {tbl}_no_delete ON public.{tbl};")
            op.execute(f"DROP POLICY IF EXISTS {tbl}_insert ON public.{tbl};")
            op.execute(f"DROP POLICY IF EXISTS {tbl}_select ON public.{tbl};")

    op.drop_index("ix_prescription_reconciliations_patient", table_name="prescription_reconciliations")
    op.drop_table("prescription_reconciliations")

    op.drop_index("ix_prescription_verifications_patient", table_name="prescription_verifications")
    op.drop_index("ix_prescription_verifications_job", table_name="prescription_verifications")
    op.drop_table("prescription_verifications")

    op.drop_index("ix_prescription_drafts_patient_status", table_name="prescription_medication_drafts")
    op.drop_index("ix_prescription_drafts_job_line", table_name="prescription_medication_drafts")
    op.drop_table("prescription_medication_drafts")

    op.drop_index("ix_prescription_extractions_patient", table_name="prescription_extractions")
    op.drop_index("ix_prescription_extractions_job_page", table_name="prescription_extractions")
    op.drop_table("prescription_extractions")

    op.drop_index("ix_prescription_pages_patient_job", table_name="prescription_pages")
    op.drop_table("prescription_pages")

    op.drop_index("uq_prescription_jobs_idempotency", table_name="prescription_processing_jobs")
    op.drop_index("uq_prescription_jobs_active_doc", table_name="prescription_processing_jobs")
    op.drop_index("ix_prescription_jobs_org_status", table_name="prescription_processing_jobs")
    op.drop_index("ix_prescription_jobs_document_created", table_name="prescription_processing_jobs")
    op.drop_index("ix_prescription_jobs_patient_created", table_name="prescription_processing_jobs")
    op.drop_table("prescription_processing_jobs")
