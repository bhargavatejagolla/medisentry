from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.dependencies import get_current_user
from app.auth.schemas import AuthenticatedUser
from app.clinical.context import build_clinical_patient_context
from app.clinical.contracts import ExpandedMedication
from app.clinical.renal import evaluate_renal_dose_safety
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
from app.db.models.patient import ClinicalObservationRow, PatientRow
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


def test_renal_contraindication_dose_ceiling_missing_and_stale_egfr() -> None:
    db = _mem_session_factory()()
    try:
        org = OrganizationRow(slug="clinic-ren", name="Clinic Ren")
        db.add(org)
        db.flush()

        # 1. Missing eGFR -> missing_renal_context (uncertainty=True)
        p_missing = PatientRow(organization_id=org.id, display_name="No eGFR", age=60, egfr=None)
        db.add(p_missing)
        db.flush()
        ctx_missing = build_clinical_patient_context(db, p_missing)
        expanded = [
            ExpandedMedication(0, "m1", "Metformin 500mg", "active", None, None, ("metformin",), 0.98, False, False, "exact")
        ]
        res_missing = evaluate_renal_dose_safety(ctx_missing, expanded)
        assert len(res_missing) == 1
        assert res_missing[0].renal_category == "missing_renal_context"
        assert res_missing[0].uncertainty is True

        # 2. Stale eGFR=38 (<45) with Metformin 1000mg BD (2000mg/day > 1000mg/day ceiling)
        now = datetime(2026, 12, 13, 12, 0, tzinfo=UTC)
        p_stale = PatientRow(organization_id=org.id, display_name="Stale CKD", age=68, egfr=38.0)
        db.add(p_stale)
        db.flush()
        db.add(
            ClinicalObservationRow(
                organization_id=org.id,
                patient_id=p_stale.id,
                observation_type="egfr",
                value_numeric=38.0,
                unit="mL/min/1.73m2",
                observed_at=now - timedelta(days=120),
            )
        )
        m_met = PatientMedicationRow(
            patient_id=p_stale.id,
            original_name="Metformin 1000mg",
            normalized_name="metformin",
            dose="1000 mg",
            frequency="BD",
            status="active",
        )
        db.add(m_met)
        db.flush()
        db.refresh(p_stale)

        ctx_stale = build_clinical_patient_context(db, p_stale, reference_time=now)
        exp_met = [
            ExpandedMedication(0, m_met.id, "Metformin 1000mg", "active", None, None, ("metformin",), 0.98, False, False, "exact")
        ]
        res_stale = evaluate_renal_dose_safety(ctx_stale, exp_met, med_rows=[m_met])
        assert len(res_stale) == 1
        assert res_stale[0].renal_category == "daily_dose_exceeded"
        assert res_stale[0].severity == "high"
        assert res_stale[0].egfr_is_stale is True
        assert res_stale[0].uncertainty is True
        assert res_stale[0].estimated_daily_mg == 2000.0
        assert res_stale[0].recommended_max_daily_mg == 1000.0
    finally:
        db.close()


def test_renal_assessment_persistence_and_api_endpoint() -> None:
    factory = _mem_session_factory()
    db = factory()
    try:
        org = OrganizationRow(slug="clinic-ren-api", name="Clinic Ren API")
        user = ProfileRow(display_name="Dr. Ren", status="active")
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

        patient = PatientRow(organization_id=org.id, display_name="CKD Patient", age=72, egfr=24.0)
        db.add(patient)
        db.flush()
        db.add(
            PatientMedicationRow(
                patient_id=patient.id,
                original_name="Metformin 500mg",
                normalized_name="metformin",
                status="active",
            )
        )
        db.commit()

        result = run_and_persist_assessment(db, str(patient.id))
        assert result is not None
        renal_alerts = [a for a in result["alerts"] if a["issue_type"] == "renal"]
        assert any(a["rule_id"] == "RENAL-METFORMIN-LT30" for a in renal_alerts)
        assert result["summary"]["total_alerts"] == len(result["alerts"])
        ev_rows = list(db.scalars(select(ClinicalEvidenceRow).where(ClinicalEvidenceRow.evidence_type == "engine_generated_explanation")).all())
        assert len(ev_rows) >= 1

        def override_db():
            s = factory()
            try:
                yield s
            finally:
                s.close()

        def override_user():
            return AuthenticatedUser(id=str(user.id), email="ren@example.com", role="authenticated")

        app.dependency_overrides[get_db] = override_db
        app.dependency_overrides[get_current_user] = override_user

        client = TestClient(app)
        res = client.post(
            "/clinical/renal/evaluate",
            headers={"X-Organization-Id": str(org.id)},
            json={
                "medications": [{"name": "Metformin 500mg", "ingredients": ["metformin"]}],
                "egfr": 25.0,
            },
        )
        assert res.status_code == 200
        body = res.json()
        assert len(body["findings"]) == 1
        assert body["findings"][0]["rule_code"] == "RENAL-METFORMIN-LT30"
    finally:
        app.dependency_overrides.clear()
        db.close()
