from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    false,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from ..base import Base
from ..mixins import GUID, CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin, utcnow


class PrescriptionProcessingJobRow(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "prescription_processing_jobs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'processing', 'needs_review', 'verified', 'applied', 'failed', 'rejected')",
            name="ck_prescription_jobs_status",
        ),
        CheckConstraint("attempt_count >= 0", name="ck_prescription_jobs_attempts_nonneg"),
        Index("ix_prescription_jobs_patient_created", "patient_id", "created_at"),
        Index("ix_prescription_jobs_document_created", "document_id", "created_at"),
        Index("ix_prescription_jobs_org_status", "organization_id", "status"),
        Index(
            "uq_prescription_jobs_active_doc",
            "document_id",
            unique=True,
            sqlite_where=text("status IN ('queued', 'processing')"),
            postgresql_where=text("status IN ('queued', 'processing')"),
        ),
        Index(
            "uq_prescription_jobs_idempotency",
            "organization_id",
            "document_id",
            "idempotency_key",
            unique=True,
            sqlite_where=text("idempotency_key IS NOT NULL"),
            postgresql_where=text("idempotency_key IS NOT NULL"),
        ),
    )

    organization_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    patient_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False
    )
    document_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("patient_documents.id", ondelete="RESTRICT"), nullable=False
    )
    requested_by: Mapped[str] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(24), default="queued", server_default="queued", nullable=False
    )
    engine_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    engine_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    attempt_count: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message_sanitized: Mapped[str | None] = mapped_column(String(500), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PrescriptionPageRow(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "prescription_pages"
    __table_args__ = (
        UniqueConstraint("job_id", "page_number", name="uq_prescription_pages_job_num"),
        CheckConstraint("page_number >= 1", name="ck_prescription_pages_num_pos"),
        Index("ix_prescription_pages_patient_job", "patient_id", "job_id"),
    )

    organization_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    patient_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False
    )
    job_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("prescription_processing_jobs.id", ondelete="RESTRICT"), nullable=False
    )
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    width_px: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height_px: Mapped[int | None] = mapped_column(Integer, nullable=True)
    dpi: Mapped[int | None] = mapped_column(Integer, nullable=True)
    rotation_deg: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    preprocess_profile: Mapped[str | None] = mapped_column(String(64), nullable=True)
    page_ocr_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)


class PrescriptionExtractionRow(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "prescription_extractions"
    __table_args__ = (
        CheckConstraint(
            "extractor_type IN ('deterministic_layout', 'llm_assisted')",
            name="ck_prescription_extractions_type",
        ),
        CheckConstraint("extraction_version >= 1", name="ck_prescription_extractions_ver_pos"),
        Index("ix_prescription_extractions_job_page", "job_id", "page_id"),
        Index("ix_prescription_extractions_patient", "patient_id", "created_at"),
    )

    organization_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    patient_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False
    )
    job_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("prescription_processing_jobs.id", ondelete="RESTRICT"), nullable=False
    )
    page_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("prescription_pages.id", ondelete="RESTRICT"), nullable=False
    )
    extraction_version: Mapped[int] = mapped_column(
        Integer, default=1, server_default="1", nullable=False
    )
    extractor_type: Mapped[str] = mapped_column(
        String(32), default="deterministic_layout", server_default="deterministic_layout", nullable=False
    )
    raw_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    layout_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    header_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    overall_ocr_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)


class PrescriptionMedicationDraftRow(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "prescription_medication_drafts"
    __table_args__ = (
        CheckConstraint(
            "review_status IN ('pending', 'confirmed', 'edited', 'rejected')",
            name="ck_prescription_drafts_review_status",
        ),
        CheckConstraint("page_number >= 1", name="ck_prescription_drafts_page_pos"),
        CheckConstraint("line_index >= 0", name="ck_prescription_drafts_line_nonneg"),
        Index("ix_prescription_drafts_job_line", "job_id", "page_number", "line_index"),
        Index("ix_prescription_drafts_patient_status", "patient_id", "review_status"),
    )

    organization_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    patient_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False
    )
    job_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("prescription_processing_jobs.id", ondelete="RESTRICT"), nullable=False
    )
    extraction_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("prescription_extractions.id", ondelete="RESTRICT"), nullable=False
    )
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    line_index: Mapped[int] = mapped_column(Integer, nullable=False)
    raw_line_text: Mapped[str] = mapped_column(Text, nullable=False)
    medication_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    strength: Mapped[str | None] = mapped_column(String(120), nullable=True)
    dosage_form: Mapped[str | None] = mapped_column(String(120), nullable=True)
    route: Mapped[str | None] = mapped_column(String(120), nullable=True)
    dose: Mapped[str | None] = mapped_column(String(120), nullable=True)
    frequency: Mapped[str | None] = mapped_column(String(120), nullable=True)
    duration: Mapped[str | None] = mapped_column(String(120), nullable=True)
    instructions: Mapped[str | None] = mapped_column(Text, nullable=True)
    bbox_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    ocr_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    extraction_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    resolution_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    catalogue_version_id: Mapped[str | None] = mapped_column(GUID(), nullable=True)
    resolution_outcome: Mapped[str | None] = mapped_column(String(32), nullable=True)
    resolved_concept_id: Mapped[str | None] = mapped_column(GUID(), nullable=True)
    resolved_product_id: Mapped[str | None] = mapped_column(GUID(), nullable=True)
    candidates_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    review_status: Mapped[str] = mapped_column(
        String(24), default="pending", server_default="pending", nullable=False
    )
    final_medication_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    final_strength: Mapped[str | None] = mapped_column(String(120), nullable=True)
    final_dosage_form: Mapped[str | None] = mapped_column(String(120), nullable=True)
    final_route: Mapped[str | None] = mapped_column(String(120), nullable=True)
    final_dose: Mapped[str | None] = mapped_column(String(120), nullable=True)
    final_frequency: Mapped[str | None] = mapped_column(String(120), nullable=True)
    final_duration: Mapped[str | None] = mapped_column(String(120), nullable=True)
    final_instructions: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_by: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="RESTRICT"), nullable=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PrescriptionVerificationRow(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "prescription_verifications"
    __table_args__ = (
        CheckConstraint(
            "decision IN ('approved', 'rejected', 'needs_reupload')",
            name="ck_prescription_verifications_decision",
        ),
        Index("ix_prescription_verifications_job", "job_id", "verified_at"),
        Index("ix_prescription_verifications_patient", "patient_id", "verified_at"),
    )

    organization_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    patient_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False
    )
    job_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("prescription_processing_jobs.id", ondelete="RESTRICT"), nullable=False
    )
    verified_by: Mapped[str] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="RESTRICT"), nullable=False
    )
    decision: Mapped[str] = mapped_column(String(24), nullable=False)
    patient_identity_confirmed: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false(), nullable=False
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    verified_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )


class PrescriptionReconciliationRow(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "prescription_reconciliations"
    __table_args__ = (
        UniqueConstraint("job_id", name="uq_prescription_reconciliations_job"),
        Index("ix_prescription_reconciliations_patient", "patient_id", "applied_at"),
    )

    organization_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    patient_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False
    )
    job_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("prescription_processing_jobs.id", ondelete="RESTRICT"), nullable=False
    )
    verification_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("prescription_verifications.id", ondelete="RESTRICT"), nullable=False
    )
    reconciliation_session_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("medication_reconciliation_sessions.id", ondelete="RESTRICT"), nullable=False
    )
    reassessment_request_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("reassessment_requests.id", ondelete="RESTRICT"), nullable=True
    )
    applied_by: Mapped[str] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="RESTRICT"), nullable=False
    )
    applied_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )


class PrescriptionReconciliationAnalysisRow(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "prescription_reconciliation_analyses"
    __table_args__ = (
        UniqueConstraint("job_id", "analysis_version", name="uq_prescription_recon_analysis_ver"),
        CheckConstraint("analysis_version >= 1", name="ck_prescription_recon_analysis_ver_pos"),
        Index("ix_prescription_recon_analyses_patient", "patient_id", "created_at"),
    )

    organization_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    patient_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False
    )
    job_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("prescription_processing_jobs.id", ondelete="RESTRICT"), nullable=False
    )
    requested_by: Mapped[str] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="RESTRICT"), nullable=False
    )
    analysis_version: Mapped[int] = mapped_column(
        Integer, default=1, server_default="1", nullable=False
    )
    verification_gate_passed: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false(), nullable=False
    )
    patient_history_incomplete: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false(), nullable=False
    )
    summary_json: Mapped[str] = mapped_column(Text, nullable=False)
    findings_json: Mapped[str] = mapped_column(Text, nullable=False)


class PrescriptionReviewEventRow(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "prescription_review_events"
    __table_args__ = (
        UniqueConstraint("job_id", "event_version", name="uq_prescription_review_events_job_ver"),
        CheckConstraint("event_version >= 1", name="ck_prescription_review_events_ver_pos"),
        CheckConstraint(
            "event_type IN ('field_review', 'candidate_select', 'candidate_reject', 'candidate_unresolved', 'draft_decision', 'prescription_verification', 'request_reupload')",
            name="ck_prescription_review_events_type",
        ),
        Index("ix_prescription_review_events_job_created", "job_id", "created_at"),
        Index("ix_prescription_review_events_patient", "patient_id", "created_at"),
        Index(
            "uq_prescription_review_events_idem",
            "organization_id",
            "job_id",
            "idempotency_key",
            unique=True,
            sqlite_where=text("idempotency_key IS NOT NULL"),
            postgresql_where=text("idempotency_key IS NOT NULL"),
        ),
    )

    organization_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    patient_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False
    )
    job_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("prescription_processing_jobs.id", ondelete="RESTRICT"), nullable=False
    )
    draft_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("prescription_medication_drafts.id", ondelete="RESTRICT"), nullable=True
    )
    reviewer_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="RESTRICT"), nullable=False
    )
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    field_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    previous_value_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    new_value_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_page: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_bbox_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    extraction_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    catalogue_version_id: Mapped[str | None] = mapped_column(GUID(), nullable=True)
    event_version: Mapped[int] = mapped_column(Integer, default=1, server_default="1", nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
