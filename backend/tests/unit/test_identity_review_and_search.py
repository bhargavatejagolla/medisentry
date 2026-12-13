from __future__ import annotations

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker

from app.db.base import Base
from app.db.models.audit import AuditEventRow
from app.db.models.identity import OrganizationRow, ProfileRow
from app.db.models.medication import (
    MedicationCatalogueVersionRow,
    MedicationChangeRow,
    MedicationConceptRow,
    MedicationIdentityReviewRow,
    MedicationIngredientRow,
    MedicationProductRow,
    PatientMedicationRow,
)
from app.db.models.patient import PatientRow
from app.medications.identity_review import list_identity_reviews, submit_identity_review
from app.medications.search import search_medication_catalogue


def _mem_session() -> Session:
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)()


def test_persistent_identity_review_patient_sync_and_unified_search() -> None:
    db = _mem_session()
    try:
        org = OrganizationRow(slug="clinic-1", name="Clinic 1")
        clinician = ProfileRow(display_name="Dr. Rao", status="active")
        v1 = MedicationCatalogueVersionRow(
            version_tag="v1-pub", source_name="local", status="published", is_active=True
        )
        v2 = MedicationCatalogueVersionRow(
            version_tag="v2-draft", source_name="local", status="draft", is_active=False
        )
        ing = MedicationIngredientRow(canonical_name="Metformin", normalized_name="metformin")
        db.add_all([org, clinician, v1, v2, ing])
        db.flush()

        concept = MedicationConceptRow(
            catalogue_version_id=v1.id,
            concept_name="Metformin 500mg Tablet",
            normalized_name="metformin 500mg tablet",
        )
        db.add(concept)
        db.flush()

        prod = MedicationProductRow(
            concept_id=concept.id,
            product_name="Glycomet 500",
            normalized_product_name="glycomet 500",
            catalogue_version_id=v1.id,
            is_brand=True,
        )
        patient = PatientRow(organization_id=org.id, created_by=clinician.id, age=55)
        db.add_all([prod, patient])
        db.flush()

        pmed = PatientMedicationRow(
            patient_id=patient.id,
            original_name="Glycomet 500",
            status="active",
            resolution_status="candidate",
            verification_status="unconfirmed",
        )
        db.add(pmed)
        db.flush()

        # Unified search returns products, concepts, ingredients, and respects version filter
        s_v1 = search_medication_catalogue(db, "Metformin", catalogue_version_id=v1.id)
        assert len(s_v1["concepts"]) == 1
        assert len(s_v1["ingredients"]) == 1
        s_v2 = search_medication_catalogue(db, "Glycomet", catalogue_version_id=v2.id)
        assert s_v2["total"] == 0

        # Confirm identity -> updates PatientMedicationRow, writes MedicationChangeRow + AuditEventRow
        rev = submit_identity_review(
            db,
            organization_id=org.id,
            reviewed_by=clinician.id,
            raw_input="Glycomet 500",
            decision="confirmed",
            target_type="product",
            target_id=prod.id,
            catalogue_version_id=v1.id,
            patient_id=patient.id,
            patient_medication_id=pmed.id,
            resolver_outcome="candidate",
            confidence=0.82,
            reason="Verified against patient strip",
        )
        assert rev.decision == "confirmed"

        db.refresh(pmed)
        assert pmed.verified is True
        assert pmed.verification_status == "verified"
        assert pmed.resolution_status == "confirmed"
        assert pmed.concept_id == concept.id
        assert pmed.resolved_med_id == prod.id

        assert db.scalar(select(func.count(MedicationChangeRow.id))) == 1
        assert db.scalar(select(func.count(AuditEventRow.id))) == 1
        assert db.scalar(select(func.count(MedicationIdentityReviewRow.id))) == 1

        reviews = list_identity_reviews(db, organization_id=org.id, patient_id=patient.id)
        assert len(reviews) == 1
        assert reviews[0]["decision"] == "confirmed"
    finally:
        db.close()
