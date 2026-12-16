from __future__ import annotations

from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..base import Base
from ..mixins import GUID, CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin, utcnow

if TYPE_CHECKING:
    from .patient import PatientRow


class AssessmentRow(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "assessments"
    __table_args__ = (
        Index("ix_assessments_patient_created", "patient_id", "created_at"),
    )

    patient_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False
    )
    reconciliation_session_id: Mapped[str | None] = mapped_column(
        GUID(),
        ForeignKey("medication_reconciliation_sessions.id", ondelete="SET NULL"),
        nullable=True,
    )
    triggered_by: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    reference_version: Mapped[str] = mapped_column(String(32), nullable=False)
    completeness_status: Mapped[str] = mapped_column(
        String(32), default="complete", nullable=False
    )
    summary_json: Mapped[str] = mapped_column(Text, nullable=False)
    unresolved_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    polypharmacy_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    disclaimer: Mapped[str] = mapped_column(Text, nullable=False)
    no_issue_statement: Mapped[str] = mapped_column(Text, nullable=False)

    patient: Mapped[PatientRow] = relationship(back_populates="assessments")
    alerts: Mapped[list[AlertRow]] = relationship(back_populates="assessment")
    medication_snapshots: Mapped[list[AssessmentMedicationSnapshotRow]] = relationship(
        back_populates="assessment"
    )
    evidence_records: Mapped[list[ClinicalEvidenceRow]] = relationship(
        back_populates="assessment"
    )


class AssessmentMedicationSnapshotRow(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "assessment_medication_snapshots"

    assessment_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("assessments.id", ondelete="RESTRICT"), nullable=False
    )
    patient_medication_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("patient_medications.id", ondelete="SET NULL"), nullable=True
    )
    original_name: Mapped[str] = mapped_column(String(255), nullable=False)
    resolved_med_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    match_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="unknown", nullable=False)
    snapshot_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)

    assessment: Mapped[AssessmentRow] = relationship(
        back_populates="medication_snapshots"
    )


class AlertRow(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "alerts"
    __table_args__ = (
        Index("ix_alerts_assessment_severity", "assessment_id", "severity"),
        Index("ix_alerts_assigned_to", "assigned_to_user_id"),
    )

    assessment_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("assessments.id", ondelete="RESTRICT"), nullable=False
    )
    issue_type: Mapped[str] = mapped_column(String(32), nullable=False)
    severity: Mapped[str] = mapped_column(String(32), nullable=False)
    rule_id: Mapped[str] = mapped_column(String(64), nullable=False)
    reference_version: Mapped[str] = mapped_column(String(32), nullable=False)
    med_ids_json: Mapped[str] = mapped_column(Text, nullable=False)
    med_names_json: Mapped[str] = mapped_column(Text, nullable=False)
    match_confidences_json: Mapped[str] = mapped_column(Text, nullable=False)
    uncertainty: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    patient_context_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    suggested_action: Mapped[str] = mapped_column(Text, nullable=False)
    limitations: Mapped[str] = mapped_column(Text, default="", nullable=False)
    score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    title: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    reasoning_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)

    review_status: Mapped[str] = mapped_column(String(32), default="open", nullable=False)
    review_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_by: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    closed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    version: Mapped[int] = mapped_column(
        Integer, default=1, server_default="1", nullable=False
    )
    assigned_to_user_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )

    assessment: Mapped[AssessmentRow] = relationship(back_populates="alerts")
    reviews: Mapped[list[AlertReviewRow]] = relationship(back_populates="alert")
    assignments: Mapped[list[AlertAssignmentRow]] = relationship(back_populates="alert")
    evidence_records: Mapped[list[ClinicalEvidenceRow]] = relationship(
        back_populates="alert"
    )


class ClinicalEvidenceRow(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "clinical_evidence"

    assessment_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("assessments.id", ondelete="RESTRICT"), nullable=False
    )
    alert_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("alerts.id", ondelete="RESTRICT"), nullable=True
    )
    evidence_type: Mapped[str] = mapped_column(String(64), nullable=False)
    source_name: Mapped[str] = mapped_column(String(255), nullable=False)
    source_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    locator: Mapped[str | None] = mapped_column(String(255), nullable=True)
    summary_text: Mapped[str] = mapped_column(Text, nullable=False)
    payload_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    retrieved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    assessment: Mapped[AssessmentRow] = relationship(back_populates="evidence_records")
    alert: Mapped[AlertRow | None] = relationship(back_populates="evidence_records")


class AlertReviewRow(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "alert_reviews"
    __table_args__ = (
        CheckConstraint(
            "decision IN ('acknowledge', 'investigate', 'escalate', 'dismiss', 'reopen', 'resolve')",
            name="ck_alert_review_decision",
        ),
    )

    alert_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("alerts.id", ondelete="RESTRICT"), nullable=False
    )
    reviewer_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    decision: Mapped[str] = mapped_column(String(32), nullable=False)
    previous_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    new_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewer_role: Mapped[str | None] = mapped_column(String(64), nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        server_default=func.now(),
        nullable=False,
    )

    alert: Mapped[AlertRow] = relationship(back_populates="reviews")


class AlertAssignmentRow(UUIDPrimaryKeyMixin, Base):
    """Append-only clinician assignment & reassignment history for alerts (Phase 6.3–6.4)."""

    __tablename__ = "alert_assignments"
    __table_args__ = (
        Index("ix_alert_assignments_alert_assigned", "alert_id", "assigned_at"),
        Index("ix_alert_assignments_assignee", "assigned_to_user_id"),
    )

    alert_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("alerts.id", ondelete="RESTRICT"), nullable=False
    )
    assigned_to_user_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    assigned_by_user_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    previous_assignee_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        server_default=func.now(),
        nullable=False,
    )

    alert: Mapped[AlertRow] = relationship(back_populates="assignments")


class ClinicalSourceRow(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Authoritative clinical knowledge source registry (Phase 5.1)."""

    __tablename__ = "clinical_sources"
    __table_args__ = (
        UniqueConstraint("source_code", name="uq_clinical_sources_code"),
        CheckConstraint(
            "review_status IN ('draft', 'reviewed', 'approved', 'retired')",
            name="ck_clinical_sources_status",
        ),
    )

    source_code: Mapped[str] = mapped_column(String(64), nullable=False)
    organization: Mapped[str] = mapped_column(String(128), nullable=False)
    source_name: Mapped[str] = mapped_column(String(255), nullable=False)
    source_type: Mapped[str] = mapped_column(String(64), nullable=False)
    source_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    publication_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    license_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    permitted_use: Mapped[str | None] = mapped_column(Text, nullable=True)
    review_status: Mapped[str] = mapped_column(
        String(24), default="draft", server_default="draft", nullable=False
    )


class ClinicalEvidenceRegistryRow(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Governed clinical evidence records supporting rules (Phase 5.1)."""

    __tablename__ = "clinical_evidence_registry"
    __table_args__ = (
        UniqueConstraint("evidence_code", name="uq_clinical_evidence_registry_code"),
        CheckConstraint(
            "review_status IN ('draft', 'reviewed', 'approved', 'retired')",
            name="ck_clinical_evidence_registry_status",
        ),
        CheckConstraint(
            "evidence_quality IN ('high', 'moderate', 'low', 'expert_consensus')",
            name="ck_clinical_evidence_registry_quality",
        ),
        Index("ix_clinical_evidence_registry_source", "source_id"),
    )

    evidence_code: Mapped[str] = mapped_column(String(64), nullable=False)
    source_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("clinical_sources.id", ondelete="RESTRICT"), nullable=False
    )
    locator: Mapped[str | None] = mapped_column(String(255), nullable=True)
    summary_text: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_quality: Mapped[str] = mapped_column(
        String(32), default="moderate", server_default="moderate", nullable=False
    )
    applicable_concepts_json: Mapped[str] = mapped_column(Text, default="[]", server_default="[]", nullable=False)
    limitations: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)
    effective_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    expires_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    review_status: Mapped[str] = mapped_column(
        String(24), default="draft", server_default="draft", nullable=False
    )
    reviewed_by: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    source: Mapped[ClinicalSourceRow] = relationship()


class ClinicalRuleRow(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Versioned deterministic clinical rule definition (Phase 5.0–5.2)."""

    __tablename__ = "clinical_rules"
    __table_args__ = (
        UniqueConstraint("rule_code", "version", name="uq_clinical_rules_code_version"),
        CheckConstraint(
            "rule_type IN ('interaction', 'duplicate_therapy', 'renal_dose', 'contraindication')",
            name="ck_clinical_rules_type",
        ),
        CheckConstraint(
            "status IN ('draft', 'approved', 'retired')",
            name="ck_clinical_rules_status",
        ),
    )

    rule_code: Mapped[str] = mapped_column(String(64), nullable=False)
    version: Mapped[str] = mapped_column(String(32), default="1.0.0", server_default="1.0.0", nullable=False)
    rule_type: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)
    severity: Mapped[str] = mapped_column(String(32), nullable=False)
    clinical_significance: Mapped[str] = mapped_column(
        String(64), default="moderate", server_default="moderate", nullable=False
    )
    suggested_action: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        String(24), default="draft", server_default="draft", nullable=False
    )


class ClinicalRuleEvidenceRow(Base):
    """Many-to-many link between clinical rules and governed evidence records."""

    __tablename__ = "clinical_rule_evidence"

    rule_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("clinical_rules.id", ondelete="RESTRICT"), primary_key=True
    )
    evidence_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("clinical_evidence_registry.id", ondelete="RESTRICT"), primary_key=True
    )


class DrugInteractionRuleRow(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Ingredient-level drug interaction rule linked to a governed ClinicalRuleRow (Phase 5.2)."""

    __tablename__ = "drug_interaction_rules"
    __table_args__ = (
        CheckConstraint(
            "evidence_status IN ('approved', 'draft', 'conflicting', 'retired')",
            name="ck_drug_interaction_rules_status",
        ),
        Index("ix_drug_interaction_rules_pair", "ingredient_a_key", "ingredient_b_key"),
    )

    rule_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("clinical_rules.id", ondelete="RESTRICT"), nullable=False
    )
    ingredient_a_key: Mapped[str] = mapped_column(String(128), nullable=False)
    ingredient_b_key: Mapped[str] = mapped_column(String(128), nullable=False)
    additional_ingredients_json: Mapped[str] = mapped_column(
        Text, default="[]", server_default="[]", nullable=False
    )
    severity: Mapped[str] = mapped_column(String(32), nullable=False)
    clinical_significance: Mapped[str] = mapped_column(String(64), nullable=False)
    mechanism: Mapped[str | None] = mapped_column(Text, nullable=True)
    suggested_action: Mapped[str] = mapped_column(Text, nullable=False)
    limitations: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)
    evidence_status: Mapped[str] = mapped_column(
        String(24), default="draft", server_default="draft", nullable=False
    )

    rule: Mapped[ClinicalRuleRow] = relationship()


class MonitoringScheduleRow(UUIDPrimaryKeyMixin, Base):
    """Configurable per-patient reassessment schedule (Phase 7.6–7.7)."""

    __tablename__ = "monitoring_schedules"
    __table_args__ = (
        UniqueConstraint("patient_id", name="uq_monitoring_schedules_patient"),
        CheckConstraint("status IN ('active', 'paused')", name="ck_monitoring_schedules_status"),
        CheckConstraint("cadence_days >= 1 AND cadence_days <= 3650", name="ck_monitoring_schedules_cadence"),
        Index("ix_monitoring_schedules_org_due", "organization_id", "next_due_at"),
    )

    organization_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    patient_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False
    )
    cadence_days: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="active", server_default="active", nullable=False)
    last_assessed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_by: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )


class ReassessmentRequestRow(UUIDPrimaryKeyMixin, Base):
    """Idempotent triggered or scheduled reassessment request (Phase 7.6–7.7)."""

    __tablename__ = "reassessment_requests"
    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "patient_id",
            "idempotency_key",
            name="uq_reassessment_requests_org_patient_idem",
        ),
        CheckConstraint(
            "trigger_type IN ('medication_change', 'observation_change', 'condition_change', 'scheduled_due', 'manual')",
            name="ck_reassessment_requests_trigger",
        ),
        CheckConstraint(
            "status IN ('pending', 'completed', 'dismissed')",
            name="ck_reassessment_requests_status",
        ),
        Index("ix_reassessment_requests_patient_status", "patient_id", "status"),
        Index("ix_reassessment_requests_org_status", "organization_id", "status"),
        Index(
            "uq_reassessment_requests_pending_nokey",
            "organization_id",
            "patient_id",
            "trigger_type",
            unique=True,
            sqlite_where=text("status = 'pending' AND idempotency_key IS NULL"),
            postgresql_where=text("status = 'pending' AND idempotency_key IS NULL"),
        ),
    )

    organization_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    patient_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False
    )
    trigger_type: Mapped[str] = mapped_column(String(32), nullable=False)
    trigger_ref_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="pending", server_default="pending", nullable=False)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_assessment_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("assessments.id", ondelete="SET NULL"), nullable=True
    )
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_by: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ClinicalEscalationRow(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "clinical_escalations"
    __table_args__ = (
        CheckConstraint(
            "status IN ('open', 'acknowledged', 'responded', 'closed')",
            name="ck_clinical_escalations_status",
        ),
        Index("ix_clinical_escalations_org_status", "organization_id", "status"),
        Index("ix_clinical_escalations_patient_created", "patient_id", "created_at"),
        Index("ix_clinical_escalations_alert_created", "alert_id", "created_at"),
        Index("ix_clinical_escalations_clinician_status", "assigned_clinician_user_id", "status"),
    )

    organization_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    patient_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False
    )
    alert_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("alerts.id", ondelete="RESTRICT"), nullable=False
    )
    escalated_by_user_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="RESTRICT"), nullable=False
    )
    assigned_clinician_user_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    clinical_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="open", server_default="open", nullable=False)
    clinician_response: Mapped[str | None] = mapped_column(Text, nullable=True)
    responded_by_user_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1, server_default="1", nullable=False)
    last_idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
