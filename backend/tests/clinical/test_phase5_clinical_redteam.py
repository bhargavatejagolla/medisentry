"""Clinical Red-Team Validation Suite (Gate 2).

Verifies uncertainty handling, incomplete context communication, provenance
separation, discontinued/combination/renal rules, and OCR verification gates.
"""
from __future__ import annotations

import json
from pathlib import Path
from uuid import uuid4

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.models.identity import OrganizationRow
from app.db.models.medication import PatientMedicationRow
from app.db.models.patient import PatientRow
from app.domain.enums import MedStatus, Severity
from app.domain.schemas import Patient, PatientMedicationInput
from app.engine.pipeline import run_assessment
from app.h4.reference import load_h4_reference
from app.h4.resolver import H4MedicationResolver
from app.h4.safety import evaluate_patient_h4
from app.services.assessment_service import get_reference, run_and_persist_assessment

ROOT_DIR = Path(__file__).resolve().parents[3]
H4_DATA_DIR = ROOT_DIR / "dataset" / "new" / "H4_Medication_Safety_Checker" / "data"


def _mem_session() -> Session:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)()


def test_redteam_1_misspelled_and_ambiguous_require_evidence_or_review() -> None:
    ref = get_reference()
    # Unrecognizable gibberish must remain unresolved, never hallucinated to a random drug
    p = Patient(
        id=uuid4(),
        age=65,
        egfr=70.0,
        pregnant=False,
        diagnoses=[],
        medications=[
            PatientMedicationInput(original_name="Zyxqvutramol 999mg"),
            PatientMedicationInput(original_name="Metfomin 500mg"),  # slight misspelling -> low/fuzzy confidence
        ],
    )
    out = run_assessment(p, ref)
    assert any("Zyxqvutramol" in u.original_name for u in out.unresolved_medications)
    # Any fuzzy match below 0.92 confidence must flag uncertainty=True
    for alert in out.alerts:
        if any(c < 0.92 for c in alert.match_confidences):
            assert alert.uncertainty is True


def test_redteam_2_missing_medication_history_and_missing_renal_never_claim_safe() -> None:
    db = _mem_session()
    try:
        org = OrganizationRow(slug="redteam-org", name="RedTeam Hospital")
        db.add(org)
        db.flush()

        # Patient with NO eGFR and NO medications -> must still include disclaimer + incomplete context
        p_empty = PatientRow(
            organization_id=org.id,
            display_name="Empty History Patient",
            age=72,
            egfr=None,
            pregnancy_status="unknown",
            allergy_status="unknown",
            diagnoses_json=json.dumps([]),
        )
        db.add(p_empty)
        db.commit()

        res_empty = run_and_persist_assessment(db, str(p_empty.id))
        assert res_empty is not None
        assert "decision support only" in res_empty["disclaimer"].lower()
        assert "clinician" in res_empty["disclaimer"].lower()
        assert "no issue was found in what this system saw" in res_empty["no_issue_statement"].lower()
        assert "incomplete" in res_empty["no_issue_statement"].lower()

        # Patient on Metformin with missing eGFR -> must NOT assume normal renal function
        p_no_egfr = PatientRow(
            organization_id=org.id,
            display_name="Missing eGFR Patient",
            age=70,
            egfr=None,
            pregnancy_status="not_pregnant",
            allergy_status="no_known_allergies",
            diagnoses_json=json.dumps(["Type 2 Diabetes"]),
        )
        db.add(p_no_egfr)
        db.flush()
        db.add(
            PatientMedicationRow(
                patient_id=p_no_egfr.id,
                original_name="Metformin 500mg",
                normalized_name="metformin",
                status="active",
                verified=True,
                verification_status="verified",
            )
        )
        db.commit()
        res_no_egfr = run_and_persist_assessment(db, str(p_no_egfr.id))
        assert res_no_egfr is not None
        assert any(a["rule_id"] == "RENAL-CONTEXT-MISSING" for a in res_no_egfr["alerts"])
    finally:
        db.close()


def test_redteam_3_discontinued_and_combination_handling() -> None:
    ref = get_reference()
    # Discontinued Aspirin must not interact with active Warfarin
    p = Patient(
        id=uuid4(),
        age=66,
        egfr=75.0,
        pregnant=False,
        diagnoses=[],
        medications=[
            PatientMedicationInput(original_name="Warfarin", status=MedStatus.ACTIVE),
            PatientMedicationInput(original_name="Aspirin", status=MedStatus.DISCONTINUED),
        ],
    )
    out = run_assessment(p, ref)
    assert not any("Aspirin" in n for a in out.alerts for n in a.med_names)

    # H4 combination product Glycomet-GP 1 expands to glimepiride + metformin and never self-interacts
    h4_ref = load_h4_reference(H4_DATA_DIR)
    h4_res = H4MedicationResolver(h4_ref)
    combo = h4_res.resolve_entry("Tab Glycomet-GP 1 OD")
    assert tuple(sorted(combo.generics)) == ("glimepiride", "metformin")
    alerts = evaluate_patient_h4(
        patient_id="RT-COMBO",
        entries=[combo],
        egfr=80.0,
        is_pregnant=False,
        active_conditions=set(),
        ref=h4_ref,
    )
    assert not any(a.issue_type == "interaction" for a in alerts)


def test_redteam_4_unverified_ocr_and_conflicting_records_preserve_provenance() -> None:
    db = _mem_session()
    try:
        org = OrganizationRow(slug="redteam-prov", name="Provenance Hospital")
        db.add(org)
        db.flush()
        p = PatientRow(
            organization_id=org.id,
            display_name="Conflict Patient",
            age=68,
            egfr=65.0,
            pregnancy_status="not_pregnant",
            allergy_status="no_known_allergies",
            diagnoses_json=json.dumps([]),
        )
        db.add(p)
        db.flush()
        # One verified prescription + one unverified OCR extraction with conflicting strength
        db.add_all([
            PatientMedicationRow(
                patient_id=p.id,
                original_name="Metformin 500mg",
                normalized_name="metformin",
                strength="500 mg",
                dose="500 mg",
                source="clinician",
                verified=True,
                verification_status="verified",
                status="active",
            ),
            PatientMedicationRow(
                patient_id=p.id,
                original_name="Metformin 850mg",
                normalized_name="metformin",
                strength="850 mg",
                dose="850 mg",
                source="upload",
                verified=False,
                verification_status="unconfirmed",
                status="active",
            ),
        ])
        db.commit()

        res = run_and_persist_assessment(db, str(p.id))
        assert res is not None
        assert any(a["issue_type"] == "duplicate" for a in res["alerts"])

        # Unverified OCR/upload record must remain unverified in DB (never silently promoted)
        meds = db.query(PatientMedicationRow).filter(PatientMedicationRow.patient_id == p.id).all()
        ocr_med = [m for m in meds if m.source == "upload"][0]
        assert ocr_med.verified is False
        assert ocr_med.verification_status == "unconfirmed"
    finally:
        db.close()
