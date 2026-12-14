from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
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
    Numeric,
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


class MedicationCatalogueVersionRow(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "medication_catalogue_versions"
    __table_args__ = (
        CheckConstraint("status IN ('draft', 'validated', 'published', 'retired')", name="ck_medication_catalogue_versions_status"),
        CheckConstraint("(NOT is_active) OR status = 'published'", name="ck_medication_catalogue_active_is_published"),
        Index("uq_medication_catalogue_one_active_per_source", "source_name", unique=True, postgresql_where=text("is_active = true"), sqlite_where=text("is_active = 1")),
    )

    version_tag: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    source_name: Mapped[str] = mapped_column(String(128), nullable=False)
    source_release: Mapped[str | None] = mapped_column(String(128), nullable=True)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    license_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    checksum_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="draft", server_default="draft", nullable=False)
    imported_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    metadata_json: Mapped[str] = mapped_column(Text, default="{}", server_default="{}", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class MedicationIngredientRow(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "medication_ingredients"
    __table_args__ = (
        Index(
            "ix_medication_ingredients_norm_trgm",
            "normalized_name",
            postgresql_using="gin",
            postgresql_ops={"normalized_name": "gin_trgm_ops"},
        ),
    )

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
    normalized_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", nullable=False)


class MedicationConceptRow(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "medication_concepts"
    __table_args__ = (
        CheckConstraint("concept_type IN ('ingredient_only', 'clinical_drug', 'branded_drug', 'packaged_product')", name="ck_medication_concepts_type"),
        CheckConstraint("(strength_value IS NULL OR strength_value > 0) AND (concentration_value IS NULL OR concentration_value > 0) AND (denominator_value IS NULL OR denominator_value > 0)", name="ck_medication_concepts_positive_strength"),
        Index("uq_medication_concepts_version_stable_key", "catalogue_version_id", "stable_key", unique=True, postgresql_where=text("stable_key IS NOT NULL"), sqlite_where=text("stable_key IS NOT NULL")),
    )

    catalogue_version_id: Mapped[str | None] = mapped_column(
        GUID(),
        ForeignKey("medication_catalogue_versions.id", ondelete="RESTRICT"),
        nullable=True,
    )
    concept_name: Mapped[str] = mapped_column(String(255), nullable=False)
    stable_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    normalized_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    strength_text: Mapped[str | None] = mapped_column(String(64), nullable=True)
    strength_value: Mapped[Decimal | None] = mapped_column(Numeric(14, 6), nullable=True)
    strength_unit: Mapped[str | None] = mapped_column(String(32), nullable=True)
    concentration_value: Mapped[Decimal | None] = mapped_column(Numeric(14, 6), nullable=True)
    concentration_unit: Mapped[str | None] = mapped_column(String(32), nullable=True)
    denominator_value: Mapped[Decimal | None] = mapped_column(Numeric(14, 6), nullable=True)
    denominator_unit: Mapped[str | None] = mapped_column(String(32), nullable=True)
    dosage_form: Mapped[str | None] = mapped_column(String(64), nullable=True)
    dosage_form_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    route: Mapped[str | None] = mapped_column(String(64), nullable=True)
    route_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    release_characteristic: Mapped[str | None] = mapped_column(String(64), nullable=True)
    concept_type: Mapped[str] = mapped_column(String(32), default="clinical_drug", server_default="clinical_drug", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", nullable=False)

    ingredients: Mapped[list[MedicationConceptIngredientRow]] = relationship(
        back_populates="concept"
    )
    products: Mapped[list[MedicationProductRow]] = relationship(
        back_populates="concept"
    )


class MedicationConceptIngredientRow(Base):
    __tablename__ = "medication_concept_ingredients"
    __table_args__ = (
        CheckConstraint("ingredient_role IN ('active', 'inactive', 'excipient')", name="ck_medication_concept_ingredients_role"),
        CheckConstraint("is_active_ingredient = (ingredient_role = 'active')", name="ck_medication_concept_ingredients_active_role_consistent"),
    )

    concept_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("medication_concepts.id", ondelete="RESTRICT"), primary_key=True
    )
    ingredient_id: Mapped[str] = mapped_column(
        GUID(),
        ForeignKey("medication_ingredients.id", ondelete="RESTRICT"),
        primary_key=True,
    )
    amount_text: Mapped[str | None] = mapped_column(String(64), nullable=True)
    amount_value: Mapped[Decimal | None] = mapped_column(Numeric(14, 6), nullable=True)
    amount_unit: Mapped[str | None] = mapped_column(String(32), nullable=True)
    sort_order: Mapped[int] = mapped_column(default=0, server_default="0", nullable=False)
    ingredient_role: Mapped[str] = mapped_column(String(24), default="active", server_default="active", nullable=False)
    is_active_ingredient: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False
    )

    concept: Mapped[MedicationConceptRow] = relationship(back_populates="ingredients")
    ingredient: Mapped[MedicationIngredientRow] = relationship()


class MedicationProductRow(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "medication_products"
    __table_args__ = (
        CheckConstraint("product_status IN ('active', 'inactive', 'discontinued', 'unknown')", name="ck_medication_products_status"),
        Index("ix_medication_products_normalized_name", "normalized_product_name"),
        Index(
            "ix_medication_products_norm_trgm",
            "normalized_product_name",
            postgresql_using="gin",
            postgresql_ops={"normalized_product_name": "gin_trgm_ops"},
        ),
    )

    concept_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("medication_concepts.id", ondelete="RESTRICT"), nullable=False
    )
    product_name: Mapped[str] = mapped_column(String(255), nullable=False)
    normalized_product_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    manufacturer: Mapped[str | None] = mapped_column(String(255), nullable=True)
    manufacturer_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("medication_manufacturers.id", ondelete="RESTRICT"), nullable=True
    )
    catalogue_version_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("medication_catalogue_versions.id", ondelete="RESTRICT"), nullable=True
    )
    dosage_form_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("dosage_form_terms.id", ondelete="RESTRICT"), nullable=True
    )
    route_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("route_terms.id", ondelete="RESTRICT"), nullable=True
    )
    release_characteristic_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("release_characteristic_terms.id", ondelete="RESTRICT"), nullable=True
    )
    attribute_completeness_status: Mapped[str] = mapped_column(
        String(24), default="unknown", server_default="unknown", nullable=False
    )
    packaging_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    product_status: Mapped[str] = mapped_column(String(24), default="active", server_default="active", nullable=False)
    is_brand: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    concept: Mapped[MedicationConceptRow] = relationship(back_populates="products")
    ingredient_strengths: Mapped[list[ProductIngredientStrengthRow]] = relationship(
        back_populates="product"
    )


class MedicationManufacturerRow(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "medication_manufacturers"
    __table_args__ = (UniqueConstraint("normalized_name", name="uq_medication_manufacturers_normalized_name"),)

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(255), nullable=False)
    country_code: Mapped[str | None] = mapped_column(String(2), nullable=True)
    source_name: Mapped[str | None] = mapped_column(String(128), nullable=True)


class TerminologySystemRow(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Registered terminology/identifier systems (RxNorm, UNII, NDC, DailyMed, DrugSetu, Kaggle)."""

    __tablename__ = "terminology_systems"
    __table_args__ = (
        UniqueConstraint("code", name="uq_terminology_systems_code"),
        CheckConstraint(
            "entity_scope IN ('ingredient', 'concept', 'product', 'multi')",
            name="ck_terminology_systems_scope",
        ),
    )

    code: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    canonical_uri: Mapped[str | None] = mapped_column(String(255), nullable=True)
    version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    entity_scope: Mapped[str] = mapped_column(String(24), default="multi", server_default="multi", nullable=False)
    is_external: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)


class MedicationIdentifierRow(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """External terminology identifiers with a real FK to exactly one catalogue entity."""

    __tablename__ = "medication_identifiers"
    __table_args__ = (
        CheckConstraint(
            "(CASE WHEN ingredient_id IS NOT NULL THEN 1 ELSE 0 END + CASE WHEN concept_id IS NOT NULL THEN 1 ELSE 0 END + CASE WHEN product_id IS NOT NULL THEN 1 ELSE 0 END) = 1",
            name="ck_medication_identifier_exactly_one_target",
        ),
        CheckConstraint(
            "mapping_status IN ('verified', 'provisional', 'conflicting', 'rejected', 'unmapped', 'unsupported')",
            name="ck_medication_identifier_mapping_status",
        ),
        Index("ix_medication_identifiers_ingredient", "ingredient_id"),
        Index("ix_medication_identifiers_concept", "concept_id"),
        Index("ix_medication_identifiers_product", "product_id"),
        Index("ix_medication_identifiers_sys_code", "terminology_system", "terminology_code"),
    )

    terminology_system_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("terminology_systems.id", ondelete="RESTRICT"), nullable=True
    )
    ingredient_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("medication_ingredients.id", ondelete="RESTRICT"), nullable=True
    )
    concept_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("medication_concepts.id", ondelete="RESTRICT"), nullable=True
    )
    product_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("medication_products.id", ondelete="RESTRICT"), nullable=True
    )
    catalogue_version_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("medication_catalogue_versions.id", ondelete="RESTRICT"), nullable=True
    )
    terminology_system: Mapped[str] = mapped_column(String(64), nullable=False)
    terminology_code: Mapped[str] = mapped_column(String(128), nullable=False)
    term_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    display: Mapped[str | None] = mapped_column(String(255), nullable=True)
    mapping_status: Mapped[str] = mapped_column(
        String(24), default="provisional", server_default="provisional", nullable=False
    )
    mapping_method: Mapped[str] = mapped_column(
        String(64), default="source_import", server_default="source_import", nullable=False
    )
    source_name: Mapped[str] = mapped_column(String(128), nullable=False)
    source_record_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    source_release: Mapped[str | None] = mapped_column(String(128), nullable=True)
    effective_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    reviewed_by: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_preferred: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", nullable=False)

    system_ref: Mapped[TerminologySystemRow | None] = relationship()
    evidence_records: Mapped[list[MedicationTerminologyEvidenceRow]] = relationship(
        back_populates="identifier"
    )


class MedicationTerminologyEvidenceRow(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Provenance and verification evidence supporting a terminology mapping."""

    __tablename__ = "medication_terminology_evidence"
    __table_args__ = (
        CheckConstraint(
            "verification_status IN ('verified', 'provisional', 'conflicting', 'rejected')",
            name="ck_terminology_evidence_status",
        ),
        Index("ix_terminology_evidence_identifier", "identifier_id"),
    )

    identifier_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("medication_identifiers.id", ondelete="RESTRICT"), nullable=False
    )
    source_name: Mapped[str] = mapped_column(String(128), nullable=False)
    source_record_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    source_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    source_version: Mapped[str | None] = mapped_column(String(128), nullable=True)
    mapping_method: Mapped[str] = mapped_column(String(64), nullable=False)
    verification_status: Mapped[str] = mapped_column(
        String(24), default="provisional", server_default="provisional", nullable=False
    )
    raw_code: Mapped[str | None] = mapped_column(String(128), nullable=True)
    raw_display: Mapped[str | None] = mapped_column(String(255), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    retrieved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )

    identifier: Mapped[MedicationIdentifierRow] = relationship(back_populates="evidence_records")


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
    __table_args__ = (
        Index(
            "ix_med_changes_med_effective",
            "patient_medication_id",
            "effective_at",
            "recorded_at",
        ),
    )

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


class CatalogueImportBatchRow(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Tracks one staged reference-data import run with validation and commit counts."""

    __tablename__ = "catalogue_import_batches"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'staged', 'validated', 'previewed', 'dry_run', 'committed', 'failed')",
            name="ck_catalogue_import_batches_status",
        ),
        Index("ix_catalogue_import_batches_source", "source_name", "created_at"),
        Index("ix_catalogue_import_batches_version", "catalogue_version_id"),
    )

    catalogue_version_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("medication_catalogue_versions.id", ondelete="RESTRICT"), nullable=True
    )
    source_name: Mapped[str] = mapped_column(String(128), nullable=False)
    source_release: Mapped[str | None] = mapped_column(String(128), nullable=True)
    source_uri: Mapped[str | None] = mapped_column(Text, nullable=True)
    checksum_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="pending", server_default="pending", nullable=False)
    dry_run: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", nullable=False)
    total_rows: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    valid_rows: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    rejected_rows: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    conflict_rows: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    created_entities: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    updated_entities: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    skipped_entities: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    summary_json: Mapped[str] = mapped_column(Text, default="{}", server_default="{}", nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    initiated_by: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )

    records: Mapped[list[CatalogueStagingRecordRow]] = relationship(
        back_populates="batch", cascade="all, delete-orphan"
    )


class CatalogueStagingRecordRow(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Individual staged row from an external source prior to draft catalogue commit."""

    __tablename__ = "catalogue_staging_records"
    __table_args__ = (
        CheckConstraint(
            "validation_status IN ('pending', 'valid', 'rejected', 'conflict')",
            name="ck_catalogue_staging_validation_status",
        ),
        CheckConstraint(
            "commit_action IN ('pending', 'insert', 'update', 'skip', 'conflict', 'rejected')",
            name="ck_catalogue_staging_commit_action",
        ),
        Index("ix_catalogue_staging_batch_row", "batch_id", "row_number"),
        Index("ix_catalogue_staging_batch_status", "batch_id", "validation_status"),
        Index("ix_catalogue_staging_source_id", "source_record_id"),
    )

    batch_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("catalogue_import_batches.id", ondelete="CASCADE"), nullable=False
    )
    row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    source_record_id: Mapped[str] = mapped_column(String(128), nullable=False)
    record_checksum: Mapped[str] = mapped_column(String(64), nullable=False)
    raw_payload_json: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_payload_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    validation_status: Mapped[str] = mapped_column(
        String(24), default="pending", server_default="pending", nullable=False
    )
    commit_action: Mapped[str] = mapped_column(
        String(24), default="pending", server_default="pending", nullable=False
    )
    validation_errors_json: Mapped[str] = mapped_column(Text, default="[]", server_default="[]", nullable=False)
    conflict_details_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    target_product_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("medication_products.id", ondelete="SET NULL"), nullable=True
    )
    target_concept_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("medication_concepts.id", ondelete="SET NULL"), nullable=True
    )

    batch: Mapped[CatalogueImportBatchRow] = relationship(back_populates="records")


class DosageFormTermRow(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Controlled dosage-form terminology (Phase 4.6)."""

    __tablename__ = "dosage_form_terms"
    __table_args__ = (
        UniqueConstraint("code", name="uq_dosage_form_terms_code"),
        CheckConstraint(
            "verification_status IN ('verified', 'provisional', 'conflicting', 'rejected')",
            name="ck_dosage_form_terms_status",
        ),
    )

    code: Mapped[str] = mapped_column(String(64), nullable=False)
    canonical_name: Mapped[str] = mapped_column(String(128), nullable=False)
    parent_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    synonyms_json: Mapped[str] = mapped_column(Text, default="[]", server_default="[]", nullable=False)
    source_system: Mapped[str | None] = mapped_column(String(64), nullable=True)
    source_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    verification_status: Mapped[str] = mapped_column(
        String(24), default="verified", server_default="verified", nullable=False
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", nullable=False)


class RouteTermRow(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Controlled route-of-administration terminology (Phase 4.6)."""

    __tablename__ = "route_terms"
    __table_args__ = (
        UniqueConstraint("code", name="uq_route_terms_code"),
        CheckConstraint(
            "verification_status IN ('verified', 'provisional', 'conflicting', 'rejected')",
            name="ck_route_terms_status",
        ),
    )

    code: Mapped[str] = mapped_column(String(64), nullable=False)
    canonical_name: Mapped[str] = mapped_column(String(128), nullable=False)
    synonyms_json: Mapped[str] = mapped_column(Text, default="[]", server_default="[]", nullable=False)
    source_system: Mapped[str | None] = mapped_column(String(64), nullable=True)
    source_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    verification_status: Mapped[str] = mapped_column(
        String(24), default="verified", server_default="verified", nullable=False
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", nullable=False)


class ReleaseCharacteristicTermRow(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Controlled release-mechanism terminology (Phase 4.6)."""

    __tablename__ = "release_characteristic_terms"
    __table_args__ = (UniqueConstraint("code", name="uq_release_characteristic_terms_code"),)

    code: Mapped[str] = mapped_column(String(64), nullable=False)
    canonical_name: Mapped[str] = mapped_column(String(128), nullable=False)
    synonyms_json: Mapped[str] = mapped_column(Text, default="[]", server_default="[]", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", nullable=False)


class ProductIngredientStrengthRow(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Typed, ingredient-specific strength and concentration record per product (Phase 4.6)."""

    __tablename__ = "product_ingredient_strengths"
    __table_args__ = (
        UniqueConstraint("product_id", "ingredient_id", name="uq_product_ingredient_strength_pair"),
        CheckConstraint(
            "verification_status IN ('verified', 'provisional', 'missing', 'conflicting', 'unsupported', 'rejected')",
            name="ck_product_ingredient_strength_status",
        ),
        Index("ix_product_ingredient_strengths_product", "product_id"),
    )

    product_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("medication_products.id", ondelete="RESTRICT"), nullable=False
    )
    ingredient_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("medication_ingredients.id", ondelete="RESTRICT"), nullable=False
    )
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    raw_strength_text: Mapped[str | None] = mapped_column(String(128), nullable=True)
    raw_strength_value: Mapped[Decimal | None] = mapped_column(Numeric(14, 6), nullable=True)
    raw_strength_unit: Mapped[str | None] = mapped_column(String(32), nullable=True)
    normalized_strength_value: Mapped[Decimal | None] = mapped_column(Numeric(14, 6), nullable=True)
    normalized_strength_unit: Mapped[str | None] = mapped_column(String(32), nullable=True)
    denominator_value: Mapped[Decimal | None] = mapped_column(Numeric(14, 6), nullable=True)
    denominator_unit: Mapped[str | None] = mapped_column(String(32), nullable=True)
    normalized_concentration_value: Mapped[Decimal | None] = mapped_column(Numeric(14, 6), nullable=True)
    normalized_concentration_unit: Mapped[str | None] = mapped_column(String(48), nullable=True)
    strength_basis: Mapped[str] = mapped_column(
        String(32), default="per_unit", server_default="per_unit", nullable=False
    )
    is_concentration: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", nullable=False)
    verification_status: Mapped[str] = mapped_column(
        String(24), default="provisional", server_default="provisional", nullable=False
    )
    source_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    source_record_id: Mapped[str | None] = mapped_column(String(128), nullable=True)

    product: Mapped[MedicationProductRow] = relationship(back_populates="ingredient_strengths")
    ingredient: Mapped[MedicationIngredientRow] = relationship()


class ProductAttributeEvidenceRow(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Source provenance and conflict tracking for product attributes (Phase 4.6)."""

    __tablename__ = "product_attribute_evidence"
    __table_args__ = (
        CheckConstraint(
            "verification_status IN ('verified', 'provisional', 'missing', 'conflicting', 'unsupported', 'rejected')",
            name="ck_product_attr_evidence_status",
        ),
        Index("ix_product_attr_evidence_product_attr", "product_id", "attribute_name"),
    )

    product_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("medication_products.id", ondelete="RESTRICT"), nullable=False
    )
    attribute_name: Mapped[str] = mapped_column(String(64), nullable=False)
    raw_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    proposed_canonical_value: Mapped[str | None] = mapped_column(String(255), nullable=True)
    source_name: Mapped[str] = mapped_column(String(128), nullable=False)
    source_record_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    mapping_method: Mapped[str] = mapped_column(
        String(64), default="source_asserted", server_default="source_asserted", nullable=False
    )
    verification_status: Mapped[str] = mapped_column(
        String(24), default="provisional", server_default="provisional", nullable=False
    )
    reviewed_by: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class MedicationAliasRow(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Traceable medication alias linked to an explicit canonical identity (Phase 4.7)."""

    __tablename__ = "medication_aliases"
    __table_args__ = (
        CheckConstraint(
            "(CASE WHEN ingredient_id IS NOT NULL THEN 1 ELSE 0 END + CASE WHEN concept_id IS NOT NULL THEN 1 ELSE 0 END + CASE WHEN product_id IS NOT NULL THEN 1 ELSE 0 END + CASE WHEN manufacturer_id IS NOT NULL THEN 1 ELSE 0 END + CASE WHEN dosage_form_id IS NOT NULL THEN 1 ELSE 0 END) = 1",
            name="ck_medication_alias_exactly_one_target",
        ),
        CheckConstraint(
            "target_type IN ('ingredient', 'concept', 'product', 'manufacturer', 'dosage_form')",
            name="ck_medication_alias_target_type",
        ),
        CheckConstraint(
            "alias_type IN ('generic_synonym', 'brand_alias', 'spelling_variant', 'abbreviation', 'regional_name', 'manufacturer_name', 'source_alias', 'curated_misspelling', 'historical_name')",
            name="ck_medication_alias_type",
        ),
        CheckConstraint(
            "verification_status IN ('verified', 'provisional', 'suggested', 'conflicting', 'rejected', 'retired', 'expired')",
            name="ck_medication_alias_verification_status",
        ),
        CheckConstraint(
            "approval_status IN ('approved', 'pending', 'rejected', 'retired')",
            name="ck_medication_alias_approval_status",
        ),
        Index("ix_medication_aliases_normalized", "normalized_alias"),
        Index(
            "ix_medication_aliases_norm_trgm",
            "normalized_alias",
            postgresql_using="gin",
            postgresql_ops={"normalized_alias": "gin_trgm_ops"},
        ),
        Index("ix_medication_aliases_product", "product_id"),
        Index("ix_medication_aliases_ingredient", "ingredient_id"),
        Index("ix_medication_aliases_concept", "concept_id"),
    )

    alias_text: Mapped[str] = mapped_column(String(255), nullable=False)
    normalized_alias: Mapped[str] = mapped_column(String(255), nullable=False)
    alias_type: Mapped[str] = mapped_column(String(32), nullable=False)
    target_type: Mapped[str] = mapped_column(String(24), nullable=False)
    ingredient_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("medication_ingredients.id", ondelete="RESTRICT"), nullable=True
    )
    concept_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("medication_concepts.id", ondelete="RESTRICT"), nullable=True
    )
    product_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("medication_products.id", ondelete="RESTRICT"), nullable=True
    )
    manufacturer_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("medication_manufacturers.id", ondelete="RESTRICT"), nullable=True
    )
    dosage_form_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("dosage_form_terms.id", ondelete="RESTRICT"), nullable=True
    )
    language_code: Mapped[str] = mapped_column(String(16), default="en", server_default="en", nullable=False)
    region_code: Mapped[str | None] = mapped_column(String(16), nullable=True)
    source_name: Mapped[str] = mapped_column(String(128), nullable=False)
    source_record_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    verification_status: Mapped[str] = mapped_column(
        String(24), default="provisional", server_default="provisional", nullable=False
    )
    approval_status: Mapped[str] = mapped_column(
        String(24), default="pending", server_default="pending", nullable=False
    )
    confidence: Mapped[float] = mapped_column(Float, default=1.0, server_default="1.0", nullable=False)
    valid_from: Mapped[date | None] = mapped_column(Date, nullable=True)
    valid_until: Mapped[date | None] = mapped_column(Date, nullable=True)
    catalogue_version_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("medication_catalogue_versions.id", ondelete="RESTRICT"), nullable=True
    )
    reviewed_by: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    evidence_records: Mapped[list[MedicationAliasEvidenceRow]] = relationship(back_populates="alias")


class MedicationAliasEvidenceRow(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Traceable supporting evidence for a medication alias (Phase 4.7)."""

    __tablename__ = "medication_alias_evidence"
    __table_args__ = (Index("ix_medication_alias_evidence_alias", "alias_id"),)

    alias_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("medication_aliases.id", ondelete="RESTRICT"), nullable=False
    )
    evidence_type: Mapped[str] = mapped_column(String(64), nullable=False)
    source_name: Mapped[str] = mapped_column(String(128), nullable=False)
    source_record_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    source_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    evidence_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    verification_method: Mapped[str] = mapped_column(String(64), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, default=1.0, server_default="1.0", nullable=False)
    reviewed_by: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    alias: Mapped[MedicationAliasRow] = relationship(back_populates="evidence_records")


class MedicationAliasSuggestionRow(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Pending fuzzy/phonetic alias suggestions awaiting clinician review (Phase 4.7)."""

    __tablename__ = "medication_alias_suggestions"
    __table_args__ = (
        CheckConstraint(
            "review_status IN ('pending', 'approved', 'rejected')",
            name="ck_medication_alias_suggestions_status",
        ),
        Index("ix_medication_alias_suggestions_norm", "normalized_alias"),
    )

    proposed_alias: Mapped[str] = mapped_column(String(255), nullable=False)
    normalized_alias: Mapped[str] = mapped_column(String(255), nullable=False)
    alias_type: Mapped[str] = mapped_column(String(32), default="spelling_variant", nullable=False)
    target_type: Mapped[str] = mapped_column(String(24), nullable=False)
    target_id: Mapped[str] = mapped_column(GUID(), nullable=False)
    suggestion_method: Mapped[str] = mapped_column(String(64), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    source_name: Mapped[str] = mapped_column(String(128), nullable=False)
    review_status: Mapped[str] = mapped_column(
        String(24), default="pending", server_default="pending", nullable=False
    )
    promoted_alias_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("medication_aliases.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_by: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)


class MedicationSupplementaryProfileRow(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Supplementary uses, side effects, classifications, and substitute-name candidates (248K CSV)."""

    __tablename__ = "medication_supplementary_profiles"
    __table_args__ = (
        CheckConstraint(
            "match_status IN ('matched', 'ambiguous', 'unmatched')",
            name="ck_medication_supp_match_status",
        ),
        Index("ix_medication_supp_norm_name", "normalized_name"),
        Index(
            "ix_medication_supp_norm_trgm",
            "normalized_name",
            postgresql_using="gin",
            postgresql_ops={"normalized_name": "gin_trgm_ops"},
        ),
        Index("ix_medication_supp_product", "matched_product_id"),
        Index("ix_medication_supp_source_rec", "source_name", "source_record_id"),
    )

    source_name: Mapped[str] = mapped_column(String(128), default="medicine_248k_csv", nullable=False)
    source_record_id: Mapped[str] = mapped_column(String(128), nullable=False)
    raw_name: Mapped[str] = mapped_column(String(255), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(255), nullable=False)
    matched_product_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("medication_products.id", ondelete="SET NULL"), nullable=True
    )
    match_status: Mapped[str] = mapped_column(
        String(24), default="unmatched", server_default="unmatched", nullable=False
    )
    match_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    substitutes_json: Mapped[str] = mapped_column(Text, default="[]", server_default="[]", nullable=False)
    side_effects_json: Mapped[str] = mapped_column(Text, default="[]", server_default="[]", nullable=False)
    uses_json: Mapped[str] = mapped_column(Text, default="[]", server_default="[]", nullable=False)
    chemical_class: Mapped[str | None] = mapped_column(String(128), nullable=True)
    therapeutic_class: Mapped[str | None] = mapped_column(String(128), nullable=True)
    action_class: Mapped[str | None] = mapped_column(String(128), nullable=True)
    habit_forming: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    catalogue_version_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("medication_catalogue_versions.id", ondelete="RESTRICT"), nullable=True
    )
    disclaimer: Mapped[str] = mapped_column(
        Text,
        default="Supplementary information only; substitute names are unverified candidates and not clinically approved substitutions.",
        server_default="Supplementary information only; substitute names are unverified candidates and not clinically approved substitutions.",
        nullable=False,
    )


class MedicationIdentityReviewRow(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Persistent clinician decision log for medication identity reviews (Phase 4.11)."""

    __tablename__ = "medication_identity_reviews"
    __table_args__ = (
        CheckConstraint(
            "decision IN ('confirmed', 'rejected', 'needs_review')",
            name="ck_medication_identity_review_decision",
        ),
        CheckConstraint(
            "target_type IS NULL OR target_type IN ('product', 'concept', 'ingredient')",
            name="ck_medication_identity_review_target_type",
        ),
        Index("ix_medication_identity_reviews_org", "organization_id", "reviewed_at"),
        Index("ix_medication_identity_reviews_patient", "patient_id", "reviewed_at"),
    )

    organization_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=True
    )
    patient_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("patients.id", ondelete="RESTRICT"), nullable=True
    )
    patient_medication_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("patient_medications.id", ondelete="RESTRICT"), nullable=True
    )
    raw_input: Mapped[str] = mapped_column(String(255), nullable=False)
    decision: Mapped[str] = mapped_column(String(24), nullable=False)
    target_type: Mapped[str | None] = mapped_column(String(24), nullable=True)
    target_id: Mapped[str | None] = mapped_column(GUID(), nullable=True)
    catalogue_version_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("medication_catalogue_versions.id", ondelete="RESTRICT"), nullable=True
    )
    resolver_outcome: Mapped[str | None] = mapped_column(String(32), nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_by: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )
