from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..base import Base
from ..mixins import GUID, CreatedAtMixin, UUIDPrimaryKeyMixin, utcnow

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

    assessment: Mapped[AssessmentRow] = relationship(back_populates="alerts")
    reviews: Mapped[list[AlertReviewRow]] = relationship(back_populates="alert")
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
            "decision IN ('acknowledge', 'escalate', 'dismiss', 'reopen', 'resolve')",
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
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        server_default=func.now(),
        nullable=False,
    )

    alert: Mapped[AlertRow] = relationship(back_populates="reviews")
