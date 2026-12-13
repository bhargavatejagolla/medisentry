from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.clinical.context import build_clinical_patient_context
from app.clinical.contraindications import evaluate_patient_contraindications
from app.clinical.contracts import ExpandedMedication
from app.clinical.engine import run_clinical_orchestration
from app.db.base import Base
from app.db.models.identity import OrganizationRow
from app.db.models.medication import PatientMedicationRow
from app.db.models.patient import PatientAllergyRow, PatientConditionRow, PatientRow
from app.db.models.safety import ClinicalEvidenceRow
from app.services.assessment_service import run_and_persist_assessment


def _mem_session_factory() -> sessionmaker[Session]:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)


def test_allergy_cross_reactivity_unverified_and_refuted() -> None:
    db = _mem_session_factory()()
    try:
        org = OrganizationRow(slug="clinic-56a", name="Clinic 56a")
        db.add(org)
        db.flush()

        p = PatientRow(organization_id=org.id, display_name="Allergy Case", age=40, allergy_status="known_allergies", pregnancy_status="not_pregnant")
        db.add(p)
        db.flush()
        db.add_all(
            [
                PatientAllergyRow(organization_id=org.id, patient_id=p.id, substance="penicillin", severity="severe", clinical_status="active", verification_status="confirmed"),
                PatientAllergyRow(organization_id=org.id, patient_id=p.id, substance="ibuprofen", severity="moderate", clinical_status="active", verification_status="unconfirmed"),
                PatientAllergyRow(organization_id=org.id, patient_id=p.id, substance="metformin", severity="mild", clinical_status="active", verification_status="refuted"),
            ]
        )
        db.flush()
        ctx = build_clinical_patient_context(db, p)

        expanded = [
            ExpandedMedication(0, "m1", "Augmentin 625", "active", None, None, ("amoxicillin", "clavulanic acid"), 0.96, False, False, "combo"),
            ExpandedMedication(1, "m2", "Cephalexin 500mg", "active", None, None, ("cephalexin",), 0.96, False, False, "exact"),
            ExpandedMedication(2, "m3", "Ibuprofen 400mg", "active", None, None, ("ibuprofen",), 0.96, False, False, "exact"),
            ExpandedMedication(3, "m4", "Metformin 500mg", "active", None, None, ("metformin",), 0.96, False, False, "exact"),
        ]
        findings = evaluate_patient_contraindications(ctx, expanded)
        codes = {f.rule_code for f in findings}
        assert "ALLERGY-CONFIRMED-MATCH" in codes
        assert "ALLERGY-CROSS-REACTIVITY" in codes
        assert "ALLERGY-UNVERIFIED-MATCH" in codes
        unverified = next(f for f in findings if f.rule_code == "ALLERGY-UNVERIFIED-MATCH")
        assert unverified.uncertainty is True
        # Refuted metformin allergy must NOT trigger
        assert not any("Metformin" in f.title for f in findings if f.domain == "allergy")
    finally:
        db.close()


def test_pregnancy_age_weight_and_negated_condition() -> None:
    db = _mem_session_factory()()
    try:
        org = OrganizationRow(slug="clinic-56b", name="Clinic 56b")
        db.add(org)
        db.flush()

        # Unknown pregnancy with warfarin -> prompt, not contraindicated
        p_unk = PatientRow(organization_id=org.id, display_name="Unknown Preg", age=28, weight_kg=40.0, pregnancy_status="unknown", allergy_status="no_known_allergies")
        db.add(p_unk)
        db.flush()
        db.add_all(
            [
                PatientConditionRow(organization_id=org.id, patient_id=p_unk.id, condition_name="Asthma", clinical_status="resolved", verification_status="confirmed"),
                PatientConditionRow(organization_id=org.id, patient_id=p_unk.id, condition_name="Peptic Ulcer", clinical_status="active", verification_status="confirmed"),
            ]
        )
        m_para = PatientMedicationRow(patient_id=p_unk.id, original_name="Paracetamol 1000mg", normalized_name="paracetamol", dose="1000 mg", frequency="TDS", status="active")
        db.add(m_para)
        db.flush()

        ctx_unk = build_clinical_patient_context(db, p_unk)
        expanded = [
            ExpandedMedication(0, "m1", "Warfarin 5mg", "active", None, None, ("warfarin",), 0.98, False, False, "exact"),
            ExpandedMedication(1, "m2", "Propranolol 40mg", "active", None, None, ("propranolol",), 0.98, False, False, "exact"),
            ExpandedMedication(2, "m3", "Ibuprofen 400mg", "active", None, None, ("ibuprofen",), 0.98, False, False, "exact"),
            ExpandedMedication(3, m_para.id, "Paracetamol 1000mg", "active", None, None, ("paracetamol",), 0.98, False, False, "exact"),
        ]
        findings = evaluate_patient_contraindications(ctx_unk, expanded, med_rows=[m_para])
        codes = {f.rule_code for f in findings}
        assert "PREG-CONTEXT-UNKNOWN" in codes
        assert "PREG-CONTRAINDICATED" not in codes
        # Resolved asthma must NOT trigger propranolol contraindication
        assert "COND-NONSEL-BB-ASTHMA" not in codes
        # Active peptic ulcer MUST trigger ibuprofen contraindication
        assert "COND-NSAID-GI-HF" in codes
        # Weight 40kg * 60 = 2400mg < 3000mg/day -> WT-PARACETAMOL-CEILING
        assert "WT-PARACETAMOL-CEILING" in codes

        # Pediatric aspirin (<16) + geriatric amitriptyline (>=65)
        p_ped = PatientRow(organization_id=org.id, display_name="Child", age=10, pregnancy_status="not_applicable", allergy_status="no_known_allergies")
        db.add(p_ped)
        db.flush()
        ped_findings = evaluate_patient_contraindications(
            build_clinical_patient_context(db, p_ped),
            [ExpandedMedication(0, "m5", "Aspirin 75mg", "active", None, None, ("aspirin",), 0.98, False, False, "exact")],
        )
        assert any(f.rule_code == "AGE-PED-ASPIRIN-REYE" and f.severity == "high" for f in ped_findings)
    finally:
        db.close()


def test_orchestrator_polypharmacy_prioritization_and_reproducibility() -> None:
    db = _mem_session_factory()()
    try:
        org = OrganizationRow(slug="clinic-58", name="Clinic 58")
        db.add(org)
        db.flush()

        patient = PatientRow(
            organization_id=org.id,
            display_name="Elderly Polypharmacy",
            age=74,
            weight_kg=62.0,
            egfr=28.0,
            pregnant=True,
            pregnancy_status="pregnant",
            allergy_status="known_allergies",
        )
        db.add(patient)
        db.flush()
        db.add(PatientAllergyRow(organization_id=org.id, patient_id=patient.id, substance="penicillin", severity="severe", clinical_status="active", verification_status="confirmed"))
        db.add_all(
            [
                PatientMedicationRow(patient_id=patient.id, original_name="Warfarin 5mg", normalized_name="warfarin", status="active"),
                PatientMedicationRow(patient_id=patient.id, original_name="Metformin 500mg", normalized_name="metformin", status="active"),
                PatientMedicationRow(patient_id=patient.id, original_name="Amitriptyline 25mg", normalized_name="amitriptyline", status="active"),
                PatientMedicationRow(patient_id=patient.id, original_name="Enalapril 5mg", normalized_name="enalapril", status="active"),
                PatientMedicationRow(patient_id=patient.id, original_name="Spironolactone 25mg", normalized_name="spironolactone", status="active"),
            ]
        )
        db.commit()

        fixed_t = datetime(2026, 12, 13, 12, 0, tzinfo=UTC)
        run1 = run_clinical_orchestration(db, patient, reference_time=fixed_t)
        run2 = run_clinical_orchestration(db, patient, reference_time=fixed_t)
        assert [f.finding_id for f in run1.unified_findings] == [f.finding_id for f in run2.unified_findings]
        assert run1.polypharmacy_report.is_polypharmacy is True
        assert run1.polypharmacy_report.age_at_risk is True
        assert len(run1.polypharmacy_report.monitoring_requirements) >= 2
        # P1_critical findings must appear before P3_moderate / P4_advisory
        tiers = [f.dimensions.priority_tier for f in run1.unified_findings if f.dimensions is not None]
        assert tiers == sorted(tiers, key=lambda t: {"P1_critical": 0, "P2_high_review": 1, "P3_moderate": 2, "P4_advisory": 3}[t])

        persisted = run_and_persist_assessment(db, str(patient.id))
        assert persisted is not None
        assert persisted["summary"]["polypharmacy_intelligence"]["is_polypharmacy"] is True
        assert persisted["summary"]["total_alerts"] == len(persisted["alerts"])
        assert any(a["issue_type"] == "pregnancy" for a in persisted["alerts"])
        assert any("priority_dimensions" in a["reasoning"] for a in persisted["alerts"] if a["rule_id"] == "PREG-CONTRAINDICATED")
        ev_rows = list(db.scalars(select(ClinicalEvidenceRow).where(ClinicalEvidenceRow.assessment_id == persisted["id"])).all())
        assert len(ev_rows) >= 1
    finally:
        db.close()
