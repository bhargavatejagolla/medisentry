from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _uuid_str() -> str:
    return str(uuid4())


class PatientRow(Base):
    __tablename__ = "patients"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    age: Mapped[int | None] = mapped_column(Integer, nullable=True)
    weight_kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    egfr: Mapped[float | None] = mapped_column(Float, nullable=True)
    pregnant: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    diagnoses_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )

    medications: Mapped[list[PatientMedicationRow]] = relationship(
        back_populates="patient", cascade="all, delete-orphan"
    )
    assessments: Mapped[list[AssessmentRow]] = relationship(
        back_populates="patient", cascade="all, delete-orphan"
    )


class PatientMedicationRow(Base):
    __tablename__ = "patient_medications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    patient_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("patients.id", ondelete="CASCADE"), nullable=False
    )
    original_name: Mapped[str] = mapped_column(String(255), nullable=False)
    strength: Mapped[str | None] = mapped_column(String(64), nullable=True)
    dose: Mapped[str | None] = mapped_column(String(64), nullable=True)
    route: Mapped[str | None] = mapped_column(String(64), nullable=True)
    frequency: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="unknown", nullable=False)
    source: Mapped[str] = mapped_column(String(32), default="patient", nullable=False)
    verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    resolved_med_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    resolution_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    resolution_method: Mapped[str | None] = mapped_column(String(32), nullable=True)
    resolution_ambiguity: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )

    patient: Mapped[PatientRow] = relationship(back_populates="medications")


class AssessmentRow(Base):
    __tablename__ = "assessments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    patient_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("patients.id", ondelete="CASCADE"), nullable=False
    )
    reference_version: Mapped[str] = mapped_column(String(32), nullable=False)
    summary_json: Mapped[str] = mapped_column(Text, nullable=False)
    unresolved_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    polypharmacy_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    disclaimer: Mapped[str] = mapped_column(Text, nullable=False)
    no_issue_statement: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )

    patient: Mapped[PatientRow] = relationship(back_populates="assessments")
    alerts: Mapped[list[AlertRow]] = relationship(
        back_populates="assessment", cascade="all, delete-orphan"
    )


class AlertRow(Base):
    __tablename__ = "alerts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    assessment_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("assessments.id", ondelete="CASCADE"), nullable=False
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
    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    assessment: Mapped[AssessmentRow] = relationship(back_populates="alerts")
