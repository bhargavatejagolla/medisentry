from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.authorization.patient_access import patient_access_exists, require_patient_access
from app.authorization.permissions import AuthorizationContext
from app.db.models import (
    Base,
    OrganizationMembershipRow,
    OrganizationRow,
    PatientAccessRow,
    PatientCareTeamRow,
    PatientRow,
    ProfileRow,
    RoleRow,
)


@pytest.fixture
def db() -> Iterator[Session]:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    session = Session(engine)
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def setup_patient(db: Session) -> tuple[str, str, str, PatientRow, AuthorizationContext]:
    user_id, other_id, org_id = str(uuid4()), str(uuid4()), str(uuid4())
    role = RoleRow(name="clinician", description="Clinician")
    db.add_all([
        role,
        ProfileRow(id=user_id, display_name="User One", status="active"),
        ProfileRow(id=other_id, display_name="User Two", status="active"),
        OrganizationRow(id=org_id, name="Clinic", slug=f"clinic-{org_id[:8]}"),
    ])
    db.flush()
    db.add_all([
        OrganizationMembershipRow(user_id=user_id, organization_id=org_id, role_id=role.id, status="active"),
        OrganizationMembershipRow(user_id=other_id, organization_id=org_id, role_id=role.id, status="active"),
    ])
    patient = PatientRow(organization_id=org_id, age=60, diagnoses_json="[]")
    db.add(patient)
    db.flush()
    context = AuthorizationContext(
        user_id=UUID(user_id),
        organization_id=UUID(org_id),
        membership_id=uuid4(),
        permissions=frozenset({"patient.read", "patient.update"}),
        role_keys=frozenset({"clinician"}),
    )
    return user_id, other_id, org_id, patient, context


def test_only_explicit_patient_grant_allows_read(db: Session) -> None:
    user_id, _, org_id, patient, context = setup_patient(db)
    db.add(PatientAccessRow(
        organization_id=org_id,
        patient_id=patient.id,
        user_id=user_id,
        granted_by=user_id,
        access_level="read",
    ))
    db.commit()
    assert db.scalar(select(PatientRow).where(
        PatientRow.id == patient.id, patient_access_exists(context, patient.id, "read")
    )) is not None
    with pytest.raises(HTTPException) as error:
        require_patient_access(db, context, str(uuid4()), "read")
    assert error.value.status_code == 404


def test_no_access_is_denied_even_with_org_membership(db: Session) -> None:
    _, _, _, patient, context = setup_patient(db)
    with pytest.raises(HTTPException) as error:
        require_patient_access(db, context, patient.id, "read")
    assert error.value.status_code == 404


def test_explicit_read_grant_does_not_allow_write(db: Session) -> None:
    user_id, _, org_id, patient, context = setup_patient(db)
    db.add(PatientAccessRow(
        organization_id=org_id,
        patient_id=patient.id,
        user_id=user_id,
        granted_by=user_id,
        access_level="read",
    ))
    db.commit()
    with pytest.raises(HTTPException) as error:
        require_patient_access(db, context, patient.id, "write")
    assert error.value.status_code == 404


def test_care_team_clinician_can_read_and_write(db: Session) -> None:
    user_id, _, org_id, patient, context = setup_patient(db)
    db.add(PatientCareTeamRow(
        organization_id=org_id,
        patient_id=patient.id,
        user_id=user_id,
        role_label="clinician",
        active=True,
    ))
    db.commit()
    assert require_patient_access(db, context, patient.id, "read").id == patient.id
    assert require_patient_access(db, context, patient.id, "write").id == patient.id
    with pytest.raises(HTTPException):
        require_patient_access(db, context, patient.id, "manage")


def test_inactive_care_team_assignment_is_denied(db: Session) -> None:
    user_id, _, org_id, patient, context = setup_patient(db)
    db.add(PatientCareTeamRow(
        organization_id=org_id,
        patient_id=patient.id,
        user_id=user_id,
        role_label="clinician",
        active=False,
    ))
    db.commit()
    with pytest.raises(HTTPException):
        require_patient_access(db, context, patient.id, "read")


def test_cross_organization_patient_access_is_denied(db: Session) -> None:
    user_id, _, org_id, patient, context = setup_patient(db)
    other_org_id = str(uuid4())
    db.add(OrganizationRow(id=other_org_id, name="Other Clinic", slug=f"other-{other_org_id[:8]}"))
    db.flush()
    patient.organization_id = other_org_id
    db.add(PatientAccessRow(
        organization_id=other_org_id,
        patient_id=patient.id,
        user_id=user_id,
        granted_by=user_id,
        access_level="care_lead",
    ))
    db.commit()
    with pytest.raises(HTTPException) as error:
        require_patient_access(db, context, patient.id, "read")
    assert error.value.status_code == 404


def test_reviewer_care_team_is_read_only(db: Session) -> None:
    user_id, _, org_id, patient, context = setup_patient(db)
    db.add(PatientCareTeamRow(
        organization_id=org_id,
        patient_id=patient.id,
        user_id=user_id,
        role_label="reviewer",
        active=True,
    ))
    db.commit()
    assert require_patient_access(db, context, patient.id, "read").id == patient.id
    with pytest.raises(HTTPException):
        require_patient_access(db, context, patient.id, "write")


def test_revoked_patient_grant_is_denied(db: Session) -> None:
    user_id, _, org_id, patient, context = setup_patient(db)
    db.add(PatientAccessRow(
        organization_id=org_id,
        patient_id=patient.id,
        user_id=user_id,
        granted_by=user_id,
        access_level="care_lead",
        revoked_at=datetime.now(UTC),
    ))
    db.commit()
    with pytest.raises(HTTPException):
        require_patient_access(db, context, patient.id, "read")


def test_inactive_organization_membership_invalidates_patient_grant(db: Session) -> None:
    user_id, _, org_id, patient, context = setup_patient(db)
    db.add(PatientAccessRow(
        organization_id=org_id,
        patient_id=patient.id,
        user_id=user_id,
        granted_by=user_id,
        access_level="care_lead",
    ))
    db.flush()
    membership = db.scalar(select(OrganizationMembershipRow).where(
        OrganizationMembershipRow.user_id == user_id,
    ))
    assert membership is not None
    membership.status = "suspended"
    db.commit()
    with pytest.raises(HTTPException):
        require_patient_access(db, context, patient.id, "read")
