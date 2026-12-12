from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import create_engine
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import (
    Base,
    ClinicalObservationRow,
    OrganizationMembershipRow,
    OrganizationRow,
    PatientAccessRow,
    PatientAllergyRow,
    PatientConditionRow,
    PatientRow,
    PermissionRow,
    ProfileRow,
    RolePermissionRow,
    RoleRow,
)


def _mem_session() -> Session:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)()


def test_all_foundation_tables_register_and_create() -> None:
    expected = {
        "profiles",
        "organizations",
        "roles",
        "permissions",
        "role_permissions",
        "organization_memberships",
        "patient_access",
        "patients",
        "patient_identifiers",
        "patient_conditions",
        "patient_allergies",
        "clinical_observations",
        "patient_encounters",
        "patient_care_teams",
        "patient_consents",
        "patient_medications",
        "assessments",
        "alerts",
    }
    assert expected.issubset(set(Base.metadata.tables.keys()))


def test_guid_compiles_for_postgres_and_sqlite() -> None:
    col = PatientRow.__table__.c.id
    pg_type = col.type.compile(dialect=postgresql.dialect())
    sq_type = col.type.compile(dialect=sqlite.dialect())
    assert "UUID" in pg_type.upper()
    assert "CHAR(36)" in sq_type.upper()


def test_identity_org_patient_and_clinical_relationships() -> None:
    db = _mem_session()
    try:
        org = OrganizationRow(slug="clinic-alpha", name="Clinic Alpha")
        user = ProfileRow(display_name="Dr. Rao", email="rao@clinic.test")
        role = RoleRow(name="clinician", description="Attending clinician")
        perm = PermissionRow(code="patients:read", description="Read patient records")
        db.add_all([org, user, role, perm])
        db.flush()

        db.add(RolePermissionRow(role_id=role.id, permission_id=perm.id))
        db.add(
            OrganizationMembershipRow(
                organization_id=org.id, user_id=user.id, role_id=role.id
            )
        )
        patient = PatientRow(organization_id=org.id, created_by=user.id, age=68)
        db.add(patient)
        db.flush()

        db.add(
            PatientAccessRow(
                organization_id=org.id,
                patient_id=patient.id,
                user_id=user.id,
                access_level="care_lead",
                granted_by=user.id,
            )
        )
        db.add(
            PatientConditionRow(
                organization_id=org.id,
                patient_id=patient.id,
                condition_name="Hypertension",
                recorded_by=user.id,
            )
        )
        db.add(
            PatientAllergyRow(
                organization_id=org.id,
                patient_id=patient.id,
                substance="Penicillin",
                severity="severe",
                recorded_by=user.id,
            )
        )
        db.add(
            ClinicalObservationRow(
                organization_id=org.id,
                patient_id=patient.id,
                observation_type="egfr",
                value_numeric=32.0,
                unit="mL/min/1.73m2",
                observed_at=datetime.now(UTC),
                recorded_by=user.id,
            )
        )
        db.commit()

        loaded = db.get(PatientRow, patient.id)
        assert loaded is not None
        assert loaded.allergy_status == "unknown"
        assert len(loaded.conditions) == 1
        assert len(loaded.allergies) == 1
        assert len(loaded.observations) == 1
        assert loaded.observations[0].unit == "mL/min/1.73m2"
    finally:
        db.close()
