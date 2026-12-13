from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.dependencies import get_current_user
from app.auth.schemas import AuthenticatedUser
from app.clinical.contracts import ExpandedMedication
from app.clinical.duplicates import evaluate_duplicate_therapies
from app.db.base import Base
from app.db.models.identity import (
    OrganizationMembershipRow,
    OrganizationRow,
    PermissionRow,
    ProfileRow,
    RolePermissionRow,
    RoleRow,
)
from app.db.models.medication import PatientMedicationRow
from app.db.models.patient import PatientRow
from app.db.models.safety import ClinicalEvidenceRow
from app.db.session import get_db
from app.main import app
from app.services.assessment_service import run_and_persist_assessment


def _mem_session_factory() -> sessionmaker[Session]:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)


def test_duplicate_categories_strength_combo_class_and_intentional() -> None:
    db = _mem_session_factory()()
    try:
        # 1. Different strength variant: Metformin 500mg + Glycomet 850mg
        # 2. Combo overlap: Augmentin 625 (amoxicillin + clavulanic acid) + Mox 500 (amoxicillin)
        # 3. Same class (non-intentional): Atorvastatin 20mg + Rosuvastatin 10mg
        # 4. Intentional combination candidate: Aspirin 75mg + Clopidogrel 75mg
        # 5. Discontinued drug: Ibuprofen 400mg (must be ignored)
        expanded = [
            ExpandedMedication(0, "m1", "Metformin 500mg", "active", None, None, ("metformin",), 0.98, False, False, "exact"),
            ExpandedMedication(1, "m2", "Glycomet 850mg", "active", None, None, ("metformin",), 0.95, False, False, "brand"),
            ExpandedMedication(2, "m3", "Augmentin 625", "active", None, None, ("amoxicillin", "clavulanic acid"), 0.96, False, False, "combo"),
            ExpandedMedication(3, "m4", "Mox 500mg", "active", None, None, ("amoxicillin",), 0.95, False, False, "brand"),
            ExpandedMedication(4, "m5", "Atorvastatin 20mg", "active", None, None, ("atorvastatin",), 0.98, False, False, "exact"),
            ExpandedMedication(5, "m6", "Rosuvastatin 10mg", "active", None, None, ("rosuvastatin",), 0.98, False, False, "exact"),
            ExpandedMedication(6, "m7", "Aspirin 75mg", "active", None, None, ("aspirin",), 0.98, False, False, "exact"),
            ExpandedMedication(7, "m8", "Clopidogrel 75mg", "active", None, None, ("clopidogrel",), 0.98, False, False, "exact"),
            ExpandedMedication(8, "m9", "Ibuprofen 400mg", "discontinued", None, None, ("ibuprofen",), 0.98, False, False, "exact"),
        ]

        findings = evaluate_duplicate_therapies(db, expanded)
        by_cat = {f.duplicate_category: [] for f in findings}
        for f in findings:
            by_cat[f.duplicate_category].append(f)

        assert len(by_cat["same_ingredient_different_strength"]) == 1
        met = by_cat["same_ingredient_different_strength"][0]
        assert met.shared_ingredient == "metformin"
        assert set(met.strengths_detected) == {"500 mg", "850 mg"}

        assert len(by_cat["combo_overlap"]) == 1
        amox = by_cat["combo_overlap"][0]
        assert amox.shared_ingredient == "amoxicillin"
        assert set(amox.involved_medication_names) == {"Augmentin 625", "Mox 500mg"}

        class_findings = by_cat["therapeutic_class_candidate"]
        statin = next(f for f in class_findings if f.shared_class == "statin")
        assert statin.severity == "moderate"
        assert statin.is_intentional_combination_candidate is False

        dapt = next(f for f in class_findings if f.shared_class == "antiplatelet")
        assert dapt.severity == "low"
        assert dapt.is_intentional_combination_candidate is True
        assert dapt.intentional_rationale is not None
    finally:
        db.close()


def test_total_daily_dose_ceiling_and_assessment_persistence() -> None:
    factory = _mem_session_factory()
    db = factory()
    try:
        org = OrganizationRow(slug="clinic-dup", name="Clinic Dup")
        doc1 = ProfileRow(display_name="Dr. OPD", status="active")
        doc2 = ProfileRow(display_name="Dr. Ortho", status="active")
        db.add_all([org, doc1, doc2])
        db.flush()

        patient = PatientRow(organization_id=org.id, display_name="Ramesh Kumar", age=55, egfr=75.0)
        db.add(patient)
        db.flush()

        m1 = PatientMedicationRow(
            patient_id=patient.id,
            original_name="Paracetamol 1000mg",
            normalized_name="paracetamol",
            dose="1000 mg",
            frequency="TDS",
            prescribed_by=doc1.id,
            source="clinician",
            status="active",
        )
        m2 = PatientMedicationRow(
            patient_id=patient.id,
            original_name="Crocin 650mg",
            normalized_name="paracetamol",
            dose="650 mg",
            frequency="TDS",
            prescribed_by=doc2.id,
            source="patient",
            status="active",
        )
        db.add_all([m1, m2])
        db.commit()

        result = run_and_persist_assessment(db, str(patient.id))
        assert result is not None
        dup_alerts = [a for a in result["alerts"] if a["issue_type"] == "duplicate"]
        assert any(a["rule_id"] == "DUP-DAILY-DOSE-CEILING" for a in dup_alerts)
        dose_alert = next(a for a in dup_alerts if a["rule_id"] == "DUP-DAILY-DOSE-CEILING")
        assert dose_alert["reasoning"]["estimated_total_daily_mg"] == 4950.0
        assert dose_alert["reasoning"]["daily_limit_mg"] == 4000.0
        assert result["summary"]["total_alerts"] == len(result["alerts"])

        ev_rows = list(db.scalars(select(ClinicalEvidenceRow).where(ClinicalEvidenceRow.evidence_type == "engine_generated_explanation")).all())
        assert len(ev_rows) >= 1
    finally:
        db.close()


def test_duplicates_evaluate_api_endpoint() -> None:
    factory = _mem_session_factory()
    db = factory()
    try:
        org = OrganizationRow(slug="clinic-dup-api", name="Clinic Dup API")
        user = ProfileRow(display_name="Clinician Dup", status="active")
        role = RoleRow(name="clinician", description="Clinician")
        p_read = PermissionRow(code="patient.read", description="Read patients")
        db.add_all([org, user, role, p_read])
        db.flush()
        db.add_all(
            [
                RolePermissionRow(role_id=role.id, permission_id=p_read.id),
                OrganizationMembershipRow(organization_id=org.id, user_id=user.id, role_id=role.id, status="active"),
            ]
        )
        db.commit()

        def override_db():
            s = factory()
            try:
                yield s
            finally:
                s.close()

        def override_user():
            return AuthenticatedUser(id=str(user.id), email="dup@example.com", role="authenticated")

        app.dependency_overrides[get_db] = override_db
        app.dependency_overrides[get_current_user] = override_user

        client = TestClient(app)
        res = client.post(
            "/clinical/duplicates/evaluate",
            headers={"X-Organization-Id": str(org.id)},
            json={
                "medications": [
                    {"name": "Augmentin 625", "ingredients": ["amoxicillin", "clavulanic acid"]},
                    {"name": "Mox 500mg", "ingredients": ["amoxicillin"]},
                ]
            },
        )
        assert res.status_code == 200
        body = res.json()
        assert len(body["findings"]) == 1
        assert body["findings"][0]["duplicate_category"] == "combo_overlap"
        assert body["findings"][0]["uncertainty"] is True
    finally:
        app.dependency_overrides.clear()
        db.close()
