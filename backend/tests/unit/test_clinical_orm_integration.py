from __future__ import annotations

from datetime import UTC, datetime

import pytest
from sqlalchemy import create_engine
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, configure_mappers, sessionmaker
from sqlalchemy.schema import CreateTable

from app.db.models import (
    AlertReviewRow,
    AlertRow,
    AssessmentMedicationSnapshotRow,
    AssessmentRow,
    AuditEventRow,
    Base,
    ClinicalEvidenceRow,
    MedicationAdministrationRow,
    MedicationCatalogueVersionRow,
    MedicationChangeRow,
    MedicationConceptIngredientRow,
    MedicationConceptRow,
    MedicationIngredientRow,
    MedicationOrderRow,
    MedicationProductRow,
    MedicationReconciliationItemRow,
    MedicationReconciliationSessionRow,
    MedicationSourceRow,
    OrganizationRow,
    PatientMedicationRow,
    PatientRow,
    ProfileRow,
)


def _mem_session() -> Session:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)()


def test_mappers_configure_and_create_33_tables() -> None:
    configure_mappers()
    assert len(Base.metadata.tables) == 58


def test_postgres_and_sqlite_ddl_compile() -> None:
    for table in Base.metadata.tables.values():
        pg_ddl = str(CreateTable(table).compile(dialect=postgresql.dialect()))
        sq_ddl = str(CreateTable(table).compile(dialect=sqlite.dialect()))
        assert table.name in pg_ddl
        assert table.name in sq_ddl


def test_full_clinical_orm_graph_smoke() -> None:
    db = _mem_session()
    try:
        org = OrganizationRow(slug="metro-clinic", name="Metro Clinic")
        user = ProfileRow(display_name="Dr. Sen")
        cat_ver = MedicationCatalogueVersionRow(
            version_tag="rxnorm-2026-12", source_name="RxNorm", status="published", is_active=True
        )
        ingredient = MedicationIngredientRow(
            canonical_name="Metformin",
            drug_class="Biguanide",
            renal_adjustment_flag=True,
        )
        db.add_all([org, user, cat_ver, ingredient])
        db.flush()

        concept = MedicationConceptRow(
            catalogue_version_id=cat_ver.id,
            concept_name="Metformin 500mg Oral Tablet",
            strength_text="500mg",
            dosage_form="Tablet",
            route="Oral",
        )
        db.add(concept)
        db.flush()

        db.add(
            MedicationConceptIngredientRow(
                concept_id=concept.id,
                ingredient_id=ingredient.id,
                amount_text="500 mg",
            )
        )
        product = MedicationProductRow(
            concept_id=concept.id,
            product_name="Glucophage 500",
            is_brand=True,
        )
        patient = PatientRow(organization_id=org.id, created_by=user.id, age=68, egfr=28.0)
        db.add_all([product, patient])
        db.flush()

        source = MedicationSourceRow(
            organization_id=org.id,
            patient_id=patient.id,
            source_type="patient_report",
            captured_by=user.id,
        )
        db.add(source)
        db.flush()

        med = PatientMedicationRow(
            patient_id=patient.id,
            concept_id=concept.id,
            source_id=source.id,
            original_name="Metfornin 500mg",
            normalized_name="metformin",
            resolution_confidence=0.89,
            resolution_method="fuzzy",
            resolution_status="ambiguous",
            resolution_ambiguity=True,
        )
        recon_session = MedicationReconciliationSessionRow(
            organization_id=org.id,
            patient_id=patient.id,
            started_by=user.id,
            status="in_progress",
        )
        db.add_all([med, recon_session])
        db.flush()

        recon_item = MedicationReconciliationItemRow(
            session_id=recon_session.id,
            patient_medication_id=med.id,
            source_id=source.id,
            candidate_concept_id=concept.id,
            reported_name="Metfornin 500mg",
            match_status="ambiguous",
            match_confidence=0.89,
            decision="continue",
            reviewed_by=user.id,
        )
        change = MedicationChangeRow(
            patient_medication_id=med.id,
            reconciliation_session_id=recon_session.id,
            change_type="reconciled",
            new_state_json='{"status": "active"}',
            changed_by=user.id,
        )
        order = MedicationOrderRow(
            organization_id=org.id,
            patient_id=patient.id,
            concept_id=concept.id,
            prescribed_by=user.id,
            ordered_name="Metformin 500mg",
        )
        db.add_all([recon_item, change, order])
        db.flush()

        admin = MedicationAdministrationRow(
            patient_id=patient.id,
            order_id=order.id,
            concept_id=concept.id,
            administered_by=user.id,
            status="given",
        )
        assessment = AssessmentRow(
            patient_id=patient.id,
            reconciliation_session_id=recon_session.id,
            triggered_by=user.id,
            reference_version="v1",
            summary_json='{"total_alerts": 1}',
            disclaimer="Clinician decides.",
            no_issue_statement="No issue found in what was seen.",
        )
        db.add_all([admin, assessment])
        db.flush()

        snapshot = AssessmentMedicationSnapshotRow(
            assessment_id=assessment.id,
            patient_medication_id=med.id,
            original_name=med.original_name,
            resolved_med_id="MED001",
            match_confidence=0.89,
            status="active",
        )
        alert = AlertRow(
            assessment_id=assessment.id,
            issue_type="renal",
            severity="moderate",
            rule_id="REN001",
            reference_version="v1",
            med_ids_json='["MED001"]',
            med_names_json='["Metformin"]',
            match_confidences_json="[0.89]",
            suggested_action="Reduce dose at eGFR < 30.",
            title="Moderate potential renal",
        )
        db.add_all([snapshot, alert])
        db.flush()

        evidence = ClinicalEvidenceRow(
            assessment_id=assessment.id,
            alert_id=alert.id,
            evidence_type="renal_rule",
            source_name="HC-04 Reference",
            source_version="v1",
            locator="REN001",
            summary_text="eGFR < 30 threshold matched.",
            retrieved_at=datetime.now(UTC),
        )
        review = AlertReviewRow(
            alert_id=alert.id,
            reviewer_id=user.id,
            decision="acknowledge",
            reason="Verified eGFR and ordered repeat lab.",
        )
        audit = AuditEventRow(
            organization_id=org.id,
            patient_id=patient.id,
            actor_user_id=user.id,
            action="alert.reviewed",
            target_type="alert",
            target_id=alert.id,
            outcome="success",
        )
        db.add_all([evidence, review, audit])
        db.commit()

        loaded_alert = db.get(AlertRow, alert.id)
        assert loaded_alert is not None
        assert len(loaded_alert.reviews) == 1
        assert len(loaded_alert.evidence_records) == 1
    finally:
        db.close()


def test_confidence_constraint_rejects_above_one() -> None:
    db = _mem_session()
    try:
        patient = PatientRow(age=50)
        db.add(patient)
        db.flush()

        bad_med = PatientMedicationRow(
            patient_id=patient.id,
            original_name="Metformin",
            resolution_confidence=1.5,
        )
        db.add(bad_med)
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
    finally:
        db.close()


def test_existing_patient_medication_and_assessment_links_remain_intact() -> None:
    db = _mem_session()
    try:
        patient = PatientRow(age=45)
        db.add(patient)
        db.flush()
        med = PatientMedicationRow(patient_id=patient.id, original_name="Paracetamol")
        assessment = AssessmentRow(
            patient_id=patient.id,
            reference_version="v1",
            summary_json="{}",
            disclaimer="Clinician decides.",
            no_issue_statement="No issue found.",
        )
        db.add_all([med, assessment])
        db.commit()

        loaded = db.get(PatientRow, patient.id)
        assert loaded is not None
        assert len(loaded.medications) == 1
        assert len(loaded.assessments) == 1
    finally:
        db.close()
