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
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..base import Base
from ..mixins import GUID, CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin, utcnow

if TYPE_CHECKING:
    from .medication import PatientMedicationRow
    from .safety import AssessmentRow


class PatientRow(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "patients"
    __table_args__ = (
        CheckConstraint(
            "allergy_status IN ('unknown', 'no_known_allergies', 'known_allergies')",
            name="ck_patients_allergy_status",
        ),
        CheckConstraint(
            "pregnancy_status IN ('unknown', 'pregnant', 'not_pregnant', 'not_applicable')",
            name="ck_patients_pregnancy_status",
        ),
        Index("ix_patients_org_created", "organization_id", "created_at"),
        Index("ix_patients_org_display_name", "organization_id", "display_name"),
        Index("ix_patients_org_archived_created", "organization_id", "archived_at", "created_at"),
    )

    organization_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=True
    )
    created_by: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )

    display_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    preferred_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    date_of_birth: Mapped[date | None] = mapped_column(Date, nullable=True)
    age: Mapped[int | None] = mapped_column(Integer, nullable=True)
    weight_kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    egfr: Mapped[float | None] = mapped_column(Float, nullable=True)
    pregnant: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    pregnancy_status: Mapped[str] = mapped_column(String(32), default="unknown", nullable=False)
    diagnoses_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    allergy_status: Mapped[str] = mapped_column(
        String(32), default="unknown", nullable=False
    )
    archived_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Relationships (no ORM delete cascades on clinical history)
    medications: Mapped[list[PatientMedicationRow]] = relationship(
        back_populates="patient"
    )
    assessments: Mapped[list[AssessmentRow]] = relationship(back_populates="patient")
    identifiers: Mapped[list[PatientIdentifierRow]] = relationship(
        back_populates="patient"
    )
    conditions: Mapped[list[PatientConditionRow]] = relationship(
        back_populates="patient"
    )
    allergies: Mapped[list[PatientAllergyRow]] = relationship(
        back_populates="patient"
    )
    observations: Mapped[list[ClinicalObservationRow]] = relationship(
        back_populates="patient"
    )
    encounters: Mapped[list[PatientEncounterRow]] = relationship()


class PatientIdentifierRow(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "patient_identifiers"
    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "identifier_type",
            "identifier_value",
            name="uq_patient_identifier_org",
        ),
    )

    organization_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    patient_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False
    )
    identifier_type: Mapped[str] = mapped_column(String(64), nullable=False)
    identifier_value: Mapped[str] = mapped_column(String(128), nullable=False)

    patient: Mapped[PatientRow] = relationship(back_populates="identifiers")


class PatientConditionRow(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "patient_conditions"
    __table_args__ = (
        CheckConstraint(
            "clinical_status IN ('active', 'resolved', 'inactive', 'unknown')",
            name="ck_patient_conditions_status",
        ),
    )

    organization_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    patient_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False
    )
    encounter_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("patient_encounters.id", ondelete="SET NULL"), nullable=True
    )
    condition_name: Mapped[str] = mapped_column(String(255), nullable=False)
    code_system: Mapped[str | None] = mapped_column(String(64), nullable=True)
    code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    clinical_status: Mapped[str] = mapped_column(
        String(32), default="active", nullable=False
    )
    verification_status: Mapped[str] = mapped_column(
        String(32), default="unconfirmed", nullable=False
    )
    source: Mapped[str] = mapped_column(String(64), default="clinician", nullable=False)
    recorded_by: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    onset_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    resolved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        server_default=func.now(),
        nullable=False,
    )

    patient: Mapped[PatientRow] = relationship(back_populates="conditions")


class PatientAllergyRow(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "patient_allergies"
    __table_args__ = (
        CheckConstraint(
            "severity IN ('mild', 'moderate', 'severe', 'unknown')",
            name="ck_patient_allergies_severity",
        ),
    )

    organization_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    patient_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False
    )
    encounter_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("patient_encounters.id", ondelete="SET NULL"), nullable=True
    )
    substance: Mapped[str] = mapped_column(String(255), nullable=False)
    reaction: Mapped[str | None] = mapped_column(Text, nullable=True)
    severity: Mapped[str] = mapped_column(String(32), default="unknown", nullable=False)
    clinical_status: Mapped[str] = mapped_column(
        String(32), default="active", nullable=False
    )
    verification_status: Mapped[str] = mapped_column(
        String(32), default="unconfirmed", nullable=False
    )
    source: Mapped[str] = mapped_column(String(64), default="clinician", nullable=False)
    recorded_by: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    onset_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        server_default=func.now(),
        nullable=False,
    )

    patient: Mapped[PatientRow] = relationship(back_populates="allergies")


class ClinicalObservationRow(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "clinical_observations"
    __table_args__ = (
        Index("ix_obs_patient_type_time", "patient_id", "observation_type", "observed_at"),
    )

    organization_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    patient_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False
    )
    encounter_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("patient_encounters.id", ondelete="SET NULL"), nullable=True
    )
    observation_type: Mapped[str] = mapped_column(String(64), nullable=False)
    value_numeric: Mapped[float | None] = mapped_column(Float, nullable=True)
    value_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    unit: Mapped[str | None] = mapped_column(String(64), nullable=True)
    observed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        server_default=func.now(),
        nullable=False,
    )
    source: Mapped[str] = mapped_column(String(64), default="clinician", nullable=False)
    recorded_by: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    interpretation: Mapped[str | None] = mapped_column(String(64), nullable=True)
    verification_status: Mapped[str] = mapped_column(String(32), default="unconfirmed", nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    patient: Mapped[PatientRow] = relationship(back_populates="observations")


class PatientEncounterRow(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "patient_encounters"
    __table_args__ = (Index("ix_patient_encounters_patient_started", "patient_id", "started_at"),)

    organization_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    patient_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False
    )
    encounter_type: Mapped[str] = mapped_column(String(64), nullable=False)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    ended_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    clinician_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    encounter_status: Mapped[str] = mapped_column(String(32), default="completed", nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    recorded_by: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )


class PatientCareTeamRow(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "patient_care_teams"

    organization_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    patient_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False
    )
    user_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="RESTRICT"), nullable=False
    )
    role_label: Mapped[str] = mapped_column(String(64), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        server_default=func.now(),
        nullable=False,
    )


class PatientConsentRow(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "patient_consents"
    __table_args__ = (
        CheckConstraint(
            "status IN ('granted', 'withdrawn', 'expired')",
            name="ck_patient_consents_status",
        ),
    )

    organization_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    patient_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False
    )
    scope: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="granted", nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        server_default=func.now(),
        nullable=False,
    )
    expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class PatientDocumentRow(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "patient_documents"
    __table_args__ = (
        UniqueConstraint("bucket_id", "object_path", name="uq_patient_documents_object"),
        CheckConstraint("size_bytes > 0", name="ck_patient_documents_size_positive"),
        CheckConstraint(
            "status IN ('active', 'deleted', 'quarantined')",
            name="ck_patient_documents_status",
        ),
        Index("ix_patient_documents_patient_created", "patient_id", "created_at"),
        Index("ix_patient_documents_org_status", "organization_id", "status"),
    )

    organization_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    patient_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False
    )
    uploaded_by: Mapped[str] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="RESTRICT"), nullable=False
    )
    bucket_id: Mapped[str] = mapped_column(String(100), nullable=False)
    object_path: Mapped[str] = mapped_column(String(700), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(120), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256_hex: Mapped[str] = mapped_column(String(64), nullable=False)
    prescriber_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    prescriber_specialty: Mapped[str | None] = mapped_column(String(120), nullable=True)
    facility_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    prescription_date: Mapped[str | None] = mapped_column(String(32), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="active", server_default="active", nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
