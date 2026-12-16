from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.dependencies import get_current_user
from app.auth.schemas import AuthenticatedUser
from app.clinical.context import build_clinical_patient_context
from app.db.base import Base
from app.db.models.identity import (
    OrganizationMembershipRow,
    OrganizationRow,
    PatientAccessRow,
    PermissionRow,
    ProfileRow,
    RolePermissionRow,
    RoleRow,
)
from app.db.models.patient import (
    ClinicalObservationRow,
    PatientAllergyRow,
    PatientConditionRow,
    PatientRow,
)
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


def test_context_uncertainty_staleness_contradictions_and_inactive_dx() -> None:
    db = _mem_session_factory()()
    try:
        org = OrganizationRow(slug="clinic-ctx", name="Clinic Ctx")
        db.add(org)
        db.flush()

        now = datetime(2026, 12, 13, 12, 0, tzinfo=UTC)
        patient = PatientRow(
            organization_id=org.id,
            display_name="Context Patient",
            age=62,
            weight_kg=None,
            egfr=70.0,
            pregnant=True,
            pregnancy_status="not_pregnant",  # contradictory with pregnant=True
            allergy_status="no_known_allergies",  # contradictory with active allergy below
        )
        db.add(patient)
        db.flush()

        db.add_all(
            [
                PatientConditionRow(
                    organization_id=org.id,
                    patient_id=patient.id,
                    condition_name="Hypertension",
                    clinical_status="active",
                    verification_status="confirmed",
                ),
                PatientConditionRow(
                    organization_id=org.id,
                    patient_id=patient.id,
                    condition_name="Acute Bronchitis",
                    clinical_status="resolved",
                    verification_status="confirmed",
                ),
                PatientAllergyRow(
                    organization_id=org.id,
                    patient_id=patient.id,
                    substance="Penicillin",
                    severity="severe",
                    clinical_status="active",
                    verification_status="confirmed",
                ),
                ClinicalObservationRow(
                    organization_id=org.id,
                    patient_id=patient.id,
                    observation_type="egfr",
                    value_numeric=35.0,  # >20% diff from 70.0 and >90d old
                    unit="mL/min/1.73m2",
                    observed_at=now - timedelta(days=150),
                ),
            ]
        )
        db.flush()

        ctx = build_clinical_patient_context(db, patient, reference_time=now)
        assert ctx.demographics.egfr == 35.0
        assert [d.condition_name for d in ctx.active_diagnoses] == ["Hypertension"]
        assert [d.condition_name for d in ctx.unconfirmed_diagnoses] == []
        assert [d.condition_name for d in ctx.inactive_or_resolved_diagnoses] == ["Acute Bronchitis"]
        assert "weight_kg" in ctx.data_quality.missing_context
        assert any("egfr observed" in s for s in ctx.data_quality.stale_observations)
        assert len(ctx.data_quality.contradictory_information) == 3

        # Assessment persists clinical_context inside summary
        result = run_and_persist_assessment(db, str(patient.id))
        assert result is not None
        assert result["clinical_context"] is not None
        assert result["clinical_context"]["active_diagnoses"] == ["Hypertension"]
        assert "weight_kg" in result["clinical_context"]["data_quality"]["missing_context"]
    finally:
        db.close()


def test_patient_context_endpoint_enforces_patient_access() -> None:
    factory = _mem_session_factory()
    db = factory()
    try:
        org = OrganizationRow(slug="clinic-ctx-api", name="Clinic Ctx API")
        user = ProfileRow(display_name="Dr. Ctx", status="active")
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

        allowed_patient = PatientRow(organization_id=org.id, display_name="Allowed", allergy_status="unknown", pregnancy_status="unknown")
        denied_patient = PatientRow(organization_id=org.id, display_name="Denied", allergy_status="unknown", pregnancy_status="unknown")
        db.add_all([allowed_patient, denied_patient])
        db.flush()

        db.add(
            PatientAccessRow(
                organization_id=org.id,
                patient_id=allowed_patient.id,
                user_id=user.id,
                access_level="read",
            )
        )
        db.commit()

        def override_db():
            s = factory()
            try:
                yield s
            finally:
                s.close()

        def override_user():
            return AuthenticatedUser(id=str(user.id), email="ctx@example.com", role="authenticated")

        app.dependency_overrides[get_db] = override_db
        app.dependency_overrides[get_current_user] = override_user

        client = TestClient(app)
        headers = {"X-Organization-Id": str(org.id)}

        ok_res = client.get(f"/clinical/patients/{allowed_patient.id}/context", headers=headers)
        assert ok_res.status_code == 200
        body = ok_res.json()
        assert body["allergy_status"] == "unknown"
        assert "allergy_status" in body["data_quality"]["missing_context"]
        assert "pregnancy_status" in body["data_quality"]["missing_context"]

        denied_res = client.get(f"/clinical/patients/{denied_patient.id}/context", headers=headers)
        assert denied_res.status_code == 404
    finally:
        app.dependency_overrides.clear()
        db.close()


def test_patient_reported_measurement_is_visible_but_not_used_for_clinical_dosing_context() -> None:
    db = _mem_session_factory()()
    try:
        org = OrganizationRow(slug="patient-reported-context", name="Patient Reported Context")
        db.add(org)
        db.flush()
        patient = PatientRow(
            organization_id=org.id,
            display_name="Patient Reported Context",
            age=45,
            weight_kg=72.0,
            egfr=88.0,
            allergy_status="unknown",
            pregnancy_status="unknown",
        )
        db.add(patient)
        db.flush()
        db.add(PatientConditionRow(
            organization_id=org.id,
            patient_id=patient.id,
            condition_name="Asthma",
            clinical_status="active",
            verification_status="unconfirmed",
            source="patient_reported",
        ))
        db.add(ClinicalObservationRow(
            organization_id=org.id,
            patient_id=patient.id,
            observation_type="weight",
            value_numeric=42.0,
            unit="kg",
            observed_at=datetime(2026, 12, 16, 10, 0, tzinfo=UTC),
            source="patient_reported",
            verification_status="unconfirmed",
        ))
        db.flush()

        ctx = build_clinical_patient_context(
            db, patient, reference_time=datetime(2026, 12, 16, 12, 0, tzinfo=UTC)
        )
        assert ctx.demographics.weight_kg == 72.0
        assert [item.condition_name for item in ctx.active_diagnoses] == []
        assert [item.condition_name for item in ctx.unconfirmed_diagnoses] == ["Asthma"]
        assert len(ctx.observations) == 1
        assert ctx.observations[0].value_numeric == 42.0
        assert ctx.observations[0].source == "patient_reported"
        assert ctx.observations[0].verification_status == "unconfirmed"
    finally:
        db.close()
