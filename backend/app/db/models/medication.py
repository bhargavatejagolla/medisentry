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
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..base import Base
from ..mixins import GUID, CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin, utcnow

if TYPE_CHECKING:
    from .patient import PatientRow


class MedicationCatalogueVersionRow(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "medication_catalogue_versions"

    version_tag: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    source_name: Mapped[str] = mapped_column(String(128), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class MedicationIngredientRow(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "medication_ingredients"

    canonical_name: Mapped[str] = mapped_column(
        String(255), unique=True, nullable=False
    )
    terminology_system: Mapped[str | None] = mapped_column(String(64), nullable=True)
    terminology_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    drug_class: Mapped[str | None] = mapped_column(String(128), nullable=True)
    renal_adjustment_flag: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    pregnancy_category: Mapped[str | None] = mapped_column(String(16), nullable=True)


class MedicationConceptRow(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "medication_concepts"

    catalogue_version_id: Mapped[str | None] = mapped_column(
        GUID(),
        ForeignKey("medication_catalogue_versions.id", ondelete="RESTRICT"),
        nullable=True,
    )
    concept_name: Mapped[str] = mapped_column(String(255), nullable=False)
    strength_text: Mapped[str | None] = mapped_column(String(64), nullable=True)
    dosage_form: Mapped[str | None] = mapped_column(String(64), nullable=True)
    route: Mapped[str | None] = mapped_column(String(64), nullable=True)

    ingredients: Mapped[list[MedicationConceptIngredientRow]] = relationship(
        back_populates="concept"
    )
    products: Mapped[list[MedicationProductRow]] = relationship(
        back_populates="concept"
    )


class MedicationConceptIngredientRow(Base):
    __tablename__ = "medication_concept_ingredients"

    concept_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("medication_concepts.id", ondelete="RESTRICT"), primary_key=True
    )
    ingredient_id: Mapped[str] = mapped_column(
        GUID(),
        ForeignKey("medication_ingredients.id", ondelete="RESTRICT"),
        primary_key=True,
    )
    amount_text: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_active_ingredient: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False
    )

    concept: Mapped[MedicationConceptRow] = relationship(back_populates="ingredients")
    ingredient: Mapped[MedicationIngredientRow] = relationship()


class MedicationProductRow(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "medication_products"

    concept_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("medication_concepts.id", ondelete="RESTRICT"), nullable=False
    )
    product_name: Mapped[str] = mapped_column(String(255), nullable=False)
    manufacturer: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_brand: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    concept: Mapped[MedicationConceptRow] = relationship(back_populates="products")


class MedicationSourceRow(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "medication_sources"

    organization_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=True
    )
    patient_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False
    )
    source_type: Mapped[str] = mapped_column(String(64), nullable=False)
    source_label: Mapped[str | None] = mapped_column(String(255), nullable=True)
    captured_by: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )


class PatientMedicationRow(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "patient_medications"
    __table_args__ = (
        CheckConstraint(
            "resolution_confidence IS NULL OR (resolution_confidence >= 0 AND resolution_confidence <= 1)",
            name="ck_patient_meds_confidence_range",
        ),
        CheckConstraint(
            "resolution_status IN ('unmatched', 'candidate', 'ambiguous', 'confirmed', 'rejected')",
            name="ck_patient_meds_resolution_status",
        ),
        Index("ix_patient_meds_patient_status", "patient_id", "status"),
        Index("ix_patient_meds_patient_dates", "patient_id", "start_date", "end_date"),
        CheckConstraint("status IN ('active', 'discontinued', 'on_hold', 'unknown', 'historical')", name="ck_patient_meds_status"),
        CheckConstraint("medication_kind IN ('prescribed', 'reported', 'administered', 'unknown')", name="ck_patient_meds_kind"),
        CheckConstraint("verification_status IN ('unknown', 'unconfirmed', 'verified', 'rejected')", name="ck_patient_meds_verification"),
    )

    patient_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False
    )
    concept_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("medication_concepts.id", ondelete="RESTRICT"), nullable=True
    )
    source_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("medication_sources.id", ondelete="SET NULL"), nullable=True
    )

    original_name: Mapped[str] = mapped_column(String(255), nullable=False)
    normalized_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    strength: Mapped[str | None] = mapped_column(String(64), nullable=True)
    dose: Mapped[str | None] = mapped_column(String(64), nullable=True)
    route: Mapped[str | None] = mapped_column(String(64), nullable=True)
    frequency: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="unknown", nullable=False)
    source: Mapped[str] = mapped_column(String(32), default="patient", nullable=False)
    verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    medication_kind: Mapped[str] = mapped_column(String(32), default="reported", nullable=False)
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    effective_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    prescribed_by: Mapped[str | None] = mapped_column(GUID(), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True)
    recorded_by: Mapped[str | None] = mapped_column(GUID(), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True)
    verification_status: Mapped[str] = mapped_column(String(32), default="unknown", nullable=False)
    discontinued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    discontinuation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    resolved_med_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    resolution_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    resolution_method: Mapped[str | None] = mapped_column(String(32), nullable=True)
    resolution_status: Mapped[str] = mapped_column(
        String(32), default="unmatched", nullable=False
    )
    resolution_ambiguity: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    verified_by: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    patient: Mapped[PatientRow] = relationship(back_populates="medications")
    concept: Mapped[MedicationConceptRow | None] = relationship()
    source_record: Mapped[MedicationSourceRow | None] = relationship()


class MedicationReconciliationSessionRow(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "medication_reconciliation_sessions"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'in_progress', 'needs_review', 'completed', 'cancelled')",
            name="ck_recon_session_status",
        ),
        Index("ix_recon_sessions_patient_status", "patient_id", "status", "created_at"),
    )

    organization_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=True
    )
    patient_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False
    )
    encounter_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("patient_encounters.id", ondelete="SET NULL"), nullable=True
    )
    started_by: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    completed_by: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(32), default="draft", nullable=False)
    completeness_acknowledged: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    limitations: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_label: Mapped[str | None] = mapped_column(String(255), nullable=True)
    reconciliation_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    items: Mapped[list[MedicationReconciliationItemRow]] = relationship(
        back_populates="session"
    )


class MedicationReconciliationItemRow(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "medication_reconciliation_items"
    __table_args__ = (
        CheckConstraint(
            "match_confidence IS NULL OR (match_confidence >= 0 AND match_confidence <= 1)",
            name="ck_recon_item_confidence_range",
        ),
        CheckConstraint(
            "match_status IN ('unmatched', 'candidate', 'ambiguous', 'confirmed', 'rejected')",
            name="ck_recon_item_match_status",
        ),
        CheckConstraint(
            "decision IN ('unreviewed', 'continue', 'start', 'stop', 'change', 'duplicate', 'not_taking', 'unable_to_verify')",
            name="ck_recon_item_decision",
        ),
        CheckConstraint("reported_status IN ('active', 'discontinued', 'on_hold', 'unknown', 'historical')", name="ck_recon_item_reported_status"),
        CheckConstraint("medication_kind IN ('prescribed', 'reported', 'administered', 'unknown')", name="ck_recon_item_medication_kind"),
        Index("ix_recon_items_session_decision", "session_id", "decision"),
    )

    session_id: Mapped[str] = mapped_column(
        GUID(),
        ForeignKey("medication_reconciliation_sessions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    patient_medication_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("patient_medications.id", ondelete="SET NULL"), nullable=True
    )
    source_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("medication_sources.id", ondelete="SET NULL"), nullable=True
    )
    candidate_concept_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("medication_concepts.id", ondelete="SET NULL"), nullable=True
    )
    reported_name: Mapped[str] = mapped_column(String(255), nullable=False)
    strength: Mapped[str | None] = mapped_column(String(64), nullable=True)
    dose: Mapped[str | None] = mapped_column(String(64), nullable=True)
    route: Mapped[str | None] = mapped_column(String(64), nullable=True)
    frequency: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reported_status: Mapped[str] = mapped_column(String(32), default="unknown", nullable=False)
    medication_kind: Mapped[str] = mapped_column(String(32), default="reported", nullable=False)
    source_type: Mapped[str] = mapped_column(String(64), default="patient_report", nullable=False)
    source_label: Mapped[str | None] = mapped_column(String(255), nullable=True)
    prescribed_by: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    effective_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    dose_details: Mapped[str | None] = mapped_column(String(255), nullable=True)
    duplicate_of_item_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("medication_reconciliation_items.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    match_status: Mapped[str] = mapped_column(
        String(32), default="unmatched", nullable=False
    )
    match_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    match_method: Mapped[str | None] = mapped_column(String(32), nullable=True)
    decision: Mapped[str] = mapped_column(
        String(32), default="unreviewed", nullable=False
    )
    decision_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_by: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )

    session: Mapped[MedicationReconciliationSessionRow] = relationship(
        back_populates="items"
    )


class MedicationChangeRow(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "medication_changes"

    patient_medication_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("patient_medications.id", ondelete="RESTRICT"), nullable=False
    )
    reconciliation_session_id: Mapped[str | None] = mapped_column(
        GUID(),
        ForeignKey("medication_reconciliation_sessions.id", ondelete="SET NULL"),
        nullable=True,
    )
    change_type: Mapped[str] = mapped_column(String(32), nullable=False)
    previous_state_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    new_state_json: Mapped[str] = mapped_column(Text, nullable=False)
    changed_by: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    effective_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        server_default=func.now(),
        nullable=False,
    )


class MedicationOrderRow(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "medication_orders"

    organization_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=True
    )
    patient_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False
    )
    concept_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("medication_concepts.id", ondelete="RESTRICT"), nullable=True
    )
    encounter_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("patient_encounters.id", ondelete="SET NULL"), nullable=True
    )
    prescribed_by: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    ordered_name: Mapped[str] = mapped_column(String(255), nullable=False)
    dose_instructions: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)


class MedicationAdministrationRow(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "medication_administrations"

    patient_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False
    )
    order_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("medication_orders.id", ondelete="SET NULL"), nullable=True
    )
    concept_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("medication_concepts.id", ondelete="RESTRICT"), nullable=True
    )
    administered_by: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    administered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    status: Mapped[str] = mapped_column(String(32), default="given", nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
