from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from ..base import Base
from ..mixins import CreatedAtMixin, GUID, UUIDPrimaryKeyMixin


class EvidenceSourceRow(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "evidence_sources"
    __table_args__ = (
        UniqueConstraint("source_id", "version", name="uq_evidence_sources_source_ver"),
        CheckConstraint(
            "status IN ('pending_review', 'approved', 'suspended', 'expired', 'rejected')",
            name="ck_evidence_sources_status",
        ),
    )

    source_id: Mapped[str] = mapped_column(String(128), nullable=False)
    version: Mapped[str] = mapped_column(String(64), nullable=False)
    source_name: Mapped[str] = mapped_column(String(255), nullable=False)
    publisher: Mapped[str] = mapped_column(String(255), nullable=False)
    source_type: Mapped[str] = mapped_column(String(64), nullable=False)
    jurisdiction: Mapped[str] = mapped_column(String(64), default="India", server_default="India", nullable=False)
    applicable_population: Mapped[str] = mapped_column(String(128), default="general", server_default="general", nullable=False)
    publication_date: Mapped[str | None] = mapped_column(String(32), nullable=True)
    retrieval_date: Mapped[str] = mapped_column(String(32), nullable=False)
    effective_from: Mapped[str | None] = mapped_column(String(32), nullable=True)
    effective_until: Mapped[str | None] = mapped_column(String(32), nullable=True)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    licence: Mapped[str] = mapped_column(String(255), nullable=False)
    permitted_use: Mapped[str] = mapped_column(String(128), default="clinical_decision_support_reference", server_default="clinical_decision_support_reference", nullable=False)
    redistribution_allowed: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", nullable=False)
    training_allowed: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="pending_review", server_default="pending_review", nullable=False)
    reviewer_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    approved_at: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    superseded_by: Mapped[str | None] = mapped_column(String(128), nullable=True)


class EvidenceChunkRow(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "evidence_chunks"
    __table_args__ = (
        Index("ix_evidence_chunks_source_row", "source_row_id"),
        Index("ix_evidence_chunks_status_jur", "review_status", "jurisdiction"),
    )

    source_row_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("evidence_sources.id", ondelete="RESTRICT"), nullable=False
    )
    chunk_id: Mapped[str] = mapped_column(String(192), unique=True, nullable=False)
    source_id: Mapped[str] = mapped_column(String(128), nullable=False)
    source_name: Mapped[str] = mapped_column(String(255), nullable=False)
    source_version: Mapped[str] = mapped_column(String(64), nullable=False)
    section: Mapped[str] = mapped_column(String(128), nullable=False)
    page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_location: Mapped[str] = mapped_column(String(255), nullable=False)
    passage: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    jurisdiction: Mapped[str] = mapped_column(String(64), nullable=False)
    applicable_population: Mapped[str] = mapped_column(String(128), nullable=False)
    evidence_type: Mapped[str] = mapped_column(String(64), nullable=False)
    review_status: Mapped[str] = mapped_column(String(32), nullable=False)
    effective_until: Mapped[str | None] = mapped_column(String(32), nullable=True)
    limitations: Mapped[str | None] = mapped_column(Text, nullable=True)
    medication_terms_json: Mapped[str] = mapped_column(Text, default="[]", server_default="[]", nullable=False)


class FeedbackEventRow(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "intelligence_feedback_events"
    __table_args__ = (
        Index("ix_intel_feedback_org_status", "organization_id", "approval_status"),
        CheckConstraint(
            "decision IN ('confirmed', 'rejected', 'ambiguous', 'corrected')",
            name="ck_intel_feedback_decision",
        ),
        CheckConstraint(
            "approval_status IN ('pending', 'approved', 'rejected', 'disputed')",
            name="ck_intel_feedback_approval",
        ),
    )

    organization_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    review_event_id: Mapped[str] = mapped_column(String(128), nullable=False)
    prediction_id: Mapped[str] = mapped_column(String(128), nullable=False)
    candidate_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    reviewer_id: Mapped[str] = mapped_column(String(64), nullable=False)
    decision: Mapped[str] = mapped_column(String(32), nullable=False)
    query_text: Mapped[str] = mapped_column(Text, nullable=False)
    candidate_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    corrected_identity: Mapped[str | None] = mapped_column(Text, nullable=True)
    reason_code: Mapped[str] = mapped_column(String(64), nullable=False)
    evidence_refs_json: Mapped[str] = mapped_column(Text, default="[]", server_default="[]", nullable=False)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    catalogue_version: Mapped[str] = mapped_column(String(64), nullable=False)
    reviewed_at: Mapped[str] = mapped_column(String(64), nullable=False)
    approval_status: Mapped[str] = mapped_column(String(32), default="pending", server_default="pending", nullable=False)
    validation_issues_json: Mapped[str] = mapped_column(Text, default="[]", server_default="[]", nullable=False)


class FeedbackApprovalAuditRow(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "intelligence_feedback_audits"
    __table_args__ = (Index("ix_intel_feedback_audits_fb", "feedback_id", "created_at"),)

    feedback_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("intelligence_feedback_events.id", ondelete="RESTRICT"), nullable=False
    )
    organization_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    reviewer_id: Mapped[str] = mapped_column(String(64), nullable=False)
    decision: Mapped[str] = mapped_column(String(32), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)


class ModelRegistryRow(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "intelligence_model_registry"
    __table_args__ = (
        UniqueConstraint("model_id", "version", name="uq_intel_model_registry_id_ver"),
        Index(
            "uq_intel_model_registry_one_deployed",
            "status",
            unique=True,
            sqlite_where=text("status = 'deployed'"),
            postgresql_where=text("status = 'deployed'"),
        ),
        CheckConstraint(
            "status IN ('draft', 'trained', 'evaluated', 'pending_approval', 'approved', 'deployed', 'deprecated', 'rejected')",
            name="ck_intel_model_registry_status",
        ),
    )

    model_id: Mapped[str] = mapped_column(String(128), nullable=False)
    version: Mapped[str] = mapped_column(String(64), nullable=False)
    algorithm: Mapped[str] = mapped_column(String(64), nullable=False)
    dataset_version: Mapped[str] = mapped_column(String(64), nullable=False)
    feature_version: Mapped[str] = mapped_column(String(64), nullable=False)
    catalogue_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    training_code_revision: Mapped[str] = mapped_column(String(64), nullable=False)
    calibration_method: Mapped[str] = mapped_column(String(64), nullable=False)
    artifact_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    artifact_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    artifact_signature: Mapped[str] = mapped_column(String(64), nullable=False)
    evaluation_metrics_json: Mapped[str] = mapped_column(Text, default="{}", server_default="{}", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="trained", server_default="trained", nullable=False)
    approver_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    approved_at: Mapped[str | None] = mapped_column(String(64), nullable=True)
    rollback_target: Mapped[str | None] = mapped_column(String(192), nullable=True)
    limitations_json: Mapped[str] = mapped_column(Text, default="[]", server_default="[]", nullable=False)


class ModelGovernanceAuditRow(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "intelligence_model_audits"
    __table_args__ = (Index("ix_intel_model_audits_model", "model_row_id", "created_at"),)

    model_row_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("intelligence_model_registry.id", ondelete="RESTRICT"), nullable=False
    )
    actor_id: Mapped[str] = mapped_column(String(64), nullable=False)
    action: Mapped[str] = mapped_column(String(32), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
