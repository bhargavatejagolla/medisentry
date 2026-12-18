"""Phase 5.1 — Clinical Safety Engine Validation Suite.

Validates deterministic interaction detection, duplicate therapy, contraindications,
renal rules, pregnancy considerations, polypharmacy, severity classification,
and dual-evaluator deduplication/reproducibility across both engine/ and clinical/.
"""
from __future__ import annotations

import json
from uuid import uuid4

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.models.medication import PatientMedicationRow
from app.db.models.identity import OrganizationRow
from app.db.models.patient import (
    PatientAllergyRow,
    PatientConditionRow,
    PatientRow,
)
from app.domain.enums import IssueType, Severity
from app.domain.schemas import Patient, PatientMedicationInput
from app.engine.pipeline import run_assessment
from app.services.assessment_service import get_reference, run_and_persist_assessment


def _mem_session() -> Session:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)()


def _seed_patient(
    db: Session,
    *,
    age: int = 65,
    egfr: float | None = 75.0,
    pregnant: bool = False,
    pregnancy_status: str = "not_pregnant",
    allergy_status: str = "no_known_allergies",
    diagnoses: list[str] | None = None,
    meds: list[dict] | None = None,
    allergies: list[dict] | None = None,
) -> PatientRow:
    org = OrganizationRow(slug=f"org-{uuid4().hex[:8]}", name="Validation Hospital")
    db.add(org)
    db.flush()

    p = PatientRow(
        organization_id=org.id,
        display_name="Validation Patient",
        age=age,
        weight_kg=62.0,
        egfr=egfr,
        pregnant=pregnant,
        pregnancy_status=pregnancy_status,
        allergy_status=allergy_status,
        diagnoses_json=json.dumps(diagnoses or []),
    )
    db.add(p)
    db.flush()

    for dx in diagnoses or []:
        db.add(
            PatientConditionRow(
                organization_id=org.id,
                patient_id=p.id,
                condition_name=dx,
                clinical_status="active",
                verification_status="confirmed",
                source="clinician_recorded",
            )
        )

    for al in allergies or []:
        db.add(
            PatientAllergyRow(
                organization_id=org.id,
                patient_id=p.id,
                substance=al["substance"],
                reaction=al.get("reaction", "rash"),
                severity=al.get("severity", "severe"),
                clinical_status="active",
                verification_status=al.get("verification_status", "confirmed"),
                source="clinician_recorded",
            )
        )

    for m in meds or []:
        db.add(
            PatientMedicationRow(
                patient_id=p.id,
                original_name=m["original_name"],
                normalized_name=m.get("normalized_name"),
                dose=m.get("dose"),
                strength=m.get("strength"),
                frequency=m.get("frequency"),
                status=m.get("status", "active"),
                verified=m.get("verified", True),
                verification_status=m.get("verification_status", "verified"),
            )
        )
    db.commit()
    db.refresh(p)
    return p


def test_5_1_interaction_and_no_self_interaction_on_combo() -> None:
    db = _mem_session()
    try:
        # Warfarin + Ibuprofen (high bleeding interaction) + Glycomet-GP 1 (must not self-interact)
        p = _seed_patient(
            db,
            age=68,
            egfr=70.0,
            meds=[
                {"original_name": "Warfarin 5mg", "normalized_name": "warfarin", "dose": "5 mg", "frequency": "OD"},
                {"original_name": "Ibuprofen 400mg", "normalized_name": "ibuprofen", "dose": "400 mg", "frequency": "BD"},
                {"original_name": "Glycomet-GP 1", "normalized_name": "metformin + glimepiride"},
                {"original_name": "Aspirin 75mg", "normalized_name": "aspirin", "status": "discontinued"},
            ],
        )
        res = run_and_persist_assessment(db, str(p.id))
        assert res is not None
        alerts = res["alerts"]

        # Warfarin + Ibuprofen must be flagged as high interaction
        ddi = [
            a for a in alerts
            if a["issue_type"] == "interaction"
            and any("warfarin" in n.lower() for n in a["med_names"])
            and any("ibuprofen" in n.lower() for n in a["med_names"])
        ]
        assert ddi, "Expected Warfarin + Ibuprofen interaction alert"
        assert any(a["severity"] == "high" for a in ddi)
        assert all(a["suggested_action"] for a in ddi)

        # Glycomet-GP 1 must never self-interact with its own ingredients
        self_int = [
            a for a in alerts
            if a["issue_type"] == "interaction"
            and len(a["med_names"]) == 1
            and "glycomet" in a["med_names"][0].lower()
        ]
        assert not self_int, f"Combo product should never self-interact: {self_int}"

        # Discontinued Aspirin must not trigger active Warfarin+Aspirin alerts
        discont_int = [
            a for a in alerts
            if any("aspirin" in n.lower() for n in a["med_names"])
        ]
        assert not discont_int, f"Discontinued medication triggered alert: {discont_int}"
    finally:
        db.close()


def test_5_1_duplicate_therapy_and_conflicting_strengths() -> None:
    db = _mem_session()
    try:
        p = _seed_patient(
            db,
            age=62,
            egfr=75.0,
            meds=[
                {"original_name": "Metformin 500mg", "normalized_name": "metformin", "strength": "500 mg", "dose": "500 mg", "frequency": "BD"},
                {"original_name": "Metformin 850mg", "normalized_name": "metformin", "strength": "850 mg", "dose": "850 mg", "frequency": "BD"},
                {"original_name": "Ibuprofen 400mg", "normalized_name": "ibuprofen", "dose": "400 mg", "frequency": "BD"},
                {"original_name": "Diclofenac 50mg", "normalized_name": "diclofenac", "dose": "50 mg", "frequency": "BD"},
            ],
        )
        res = run_and_persist_assessment(db, str(p.id))
        assert res is not None
        dup_alerts = [a for a in res["alerts"] if a["issue_type"] == "duplicate"]
        assert dup_alerts, "Expected duplicate alerts"

        rule_ids = {a["rule_id"] for a in dup_alerts}
        assert "conflicting_strengths" in rule_ids or "DUP-ING-EXACT" in rule_ids
        assert any("nsaid" in (a.get("title") or "").lower() or "duplicate_therapeutic_class" == a["rule_id"] or "DUP-CLASS" in a["rule_id"] for a in dup_alerts)
    finally:
        db.close()


def test_5_1_contraindications_pregnancy_allergy_and_beers() -> None:
    db = _mem_session()
    try:
        # Case A: Confirmed pregnancy + Warfarin + Enalapril + Penicillin allergy -> Amoxicillin + Asthma -> Propranolol
        p_preg = _seed_patient(
            db,
            age=29,
            egfr=95.0,
            pregnant=True,
            pregnancy_status="pregnant",
            allergy_status="known_allergies",
            diagnoses=["Asthma"],
            allergies=[{"substance": "Penicillin", "reaction": "anaphylaxis", "severity": "severe", "verification_status": "confirmed"}],
            meds=[
                {"original_name": "Warfarin 5mg", "normalized_name": "warfarin"},
                {"original_name": "Enalapril 5mg", "normalized_name": "enalapril"},
                {"original_name": "Amoxicillin 500mg", "normalized_name": "amoxicillin"},
                {"original_name": "Propranolol 40mg", "normalized_name": "propranolol"},
            ],
        )
        res_preg = run_and_persist_assessment(db, str(p_preg.id))
        assert res_preg is not None
        alerts = res_preg["alerts"]

        assert any(a["issue_type"] == "pregnancy" and a["severity"] == "high" for a in alerts)
        assert any(a["issue_type"] == "allergy" and a["severity"] == "high" for a in alerts)
        assert any(a["rule_id"] == "COND-NONSEL-BB-ASTHMA" and a["severity"] == "high" for a in alerts)

        # Case B: Unknown pregnancy + high teratogen (Warfarin) -> PREG-CONTEXT-UNKNOWN (low, uncertainty=True)
        p_unk = _seed_patient(
            db,
            age=27,
            egfr=95.0,
            pregnant=False,
            pregnancy_status="unknown",
            meds=[{"original_name": "Warfarin 5mg", "normalized_name": "warfarin"}],
        )
        res_unk = run_and_persist_assessment(db, str(p_unk.id))
        assert res_unk is not None
        preg_unk = [a for a in res_unk["alerts"] if a["rule_id"] == "PREG-CONTEXT-UNKNOWN"]
        assert preg_unk and preg_unk[0]["severity"] == "low" and preg_unk[0]["uncertainty"] is True

        # Case C: Geriatric Beers (>= 65) on Amitriptyline
        p_ger = _seed_patient(
            db,
            age=74,
            egfr=70.0,
            meds=[{"original_name": "Amitriptyline 25mg", "normalized_name": "amitriptyline"}],
        )
        res_ger = run_and_persist_assessment(db, str(p_ger.id))
        assert res_ger is not None
        assert any(a["rule_id"] == "AGE-GER-BEERS-TCA" and a["severity"] == "moderate" for a in res_ger["alerts"])
    finally:
        db.close()


def test_5_1_renal_thresholds_and_missing_egfr() -> None:
    db = _mem_session()
    try:
        # eGFR 25 (<30) -> High renal alert on Metformin
        p_lt30 = _seed_patient(
            db,
            age=71,
            egfr=25.0,
            meds=[{"original_name": "Metformin 500mg", "normalized_name": "metformin", "dose": "500 mg", "frequency": "BD"}],
        )
        r_lt30 = run_and_persist_assessment(db, str(p_lt30.id))
        assert r_lt30 is not None
        assert any(a["issue_type"] == "renal" and a["severity"] == "high" for a in r_lt30["alerts"])

        # eGFR 38 (30-44) + Metformin 500mg BD (1000mg/day <= 1000mg ceiling) -> Moderate renal adjustment
        p_lt45 = _seed_patient(
            db,
            age=71,
            egfr=38.0,
            meds=[{"original_name": "Metformin 500mg", "normalized_name": "metformin", "dose": "500 mg", "frequency": "BD"}],
        )
        r_lt45 = run_and_persist_assessment(db, str(p_lt45.id))
        assert r_lt45 is not None
        assert any(a["issue_type"] == "renal" and a["severity"] == "moderate" for a in r_lt45["alerts"])

        # eGFR 38 (30-44) + Metformin 1000mg BD (2000mg/day > 1000mg ceiling) -> Escalated to high
        p_lt45_hi = _seed_patient(
            db,
            age=71,
            egfr=38.0,
            meds=[{"original_name": "Metformin 1000mg", "normalized_name": "metformin", "dose": "1000 mg", "frequency": "BD"}],
        )
        r_lt45_hi = run_and_persist_assessment(db, str(p_lt45_hi.id))
        assert r_lt45_hi is not None
        assert any(a["issue_type"] == "renal" and a["severity"] == "high" for a in r_lt45_hi["alerts"])

        # Missing eGFR -> incomplete context surfaced explicitly, no fabricated high renal contraindication
        p_none = _seed_patient(
            db,
            age=71,
            egfr=None,
            meds=[{"original_name": "Metformin 500mg", "normalized_name": "metformin"}],
        )
        r_none = run_and_persist_assessment(db, str(p_none.id))
        assert r_none is not None
        assert not any(a["rule_id"] == "RENAL-METFORMIN-LT30" for a in r_none["alerts"])
    finally:
        db.close()


def test_5_1_polypharmacy_elderly_8_plus_and_determinism() -> None:
    db = _mem_session()
    try:
        meds_8 = [
            {"original_name": "Metformin", "normalized_name": "metformin"},
            {"original_name": "Warfarin", "normalized_name": "warfarin"},
            {"original_name": "Ibuprofen", "normalized_name": "ibuprofen"},
            {"original_name": "Aspirin", "normalized_name": "aspirin"},
            {"original_name": "Lisinopril", "normalized_name": "lisinopril"},
            {"original_name": "Atorvastatin", "normalized_name": "atorvastatin"},
            {"original_name": "Omeprazole", "normalized_name": "omeprazole"},
            {"original_name": "Paracetamol", "normalized_name": "paracetamol"},
        ]
        p = _seed_patient(db, age=76, egfr=52.0, meds=meds_8)

        run1 = run_and_persist_assessment(db, str(p.id))
        run2 = run_and_persist_assessment(db, str(p.id))
        assert run1 is not None and run2 is not None

        poly = run1.get("polypharmacy_review")
        assert poly is not None
        assert poly["active_medication_count"] == 8
        assert poly["is_polypharmacy"] is True

        # Determinism: identical rule IDs and severities across consecutive runs
        sig1 = sorted((a["issue_type"], a["rule_id"], a["severity"]) for a in run1["alerts"])
        sig2 = sorted((a["issue_type"], a["rule_id"], a["severity"]) for a in run2["alerts"])
        assert sig1 == sig2

        # Severity & action invariants
        valid_sevs = {"high", "moderate", "low", "review_recommended"}
        for a in run1["alerts"]:
            assert a["severity"] in valid_sevs
            assert a["suggested_action"].strip()
    finally:
        db.close()


def test_5_1_pure_engine_renal_flag_only_never_fabricates_severity() -> None:
    ref = get_reference()
    patient = Patient(
        id=uuid4(),
        age=70,
        weight_kg=65.0,
        egfr=42.0,
        pregnant=False,
        diagnoses=[],
        medications=[PatientMedicationInput(original_name="Ibuprofen")],
    )
    out = run_assessment(patient, ref)
    renal_flag_alerts = [a for a in out.alerts if a.rule_id == "renal_flag_only"]
    if renal_flag_alerts:
        assert all(a.severity == Severity.REVIEW_RECOMMENDED for a in renal_flag_alerts)
        assert all(a.issue_type == IssueType.RENAL for a in renal_flag_alerts)
