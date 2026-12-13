from __future__ import annotations

from datetime import date
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.authorization.permissions import AuthorizationContext
from app.db.models import Base, OrganizationMembershipRow, OrganizationRow, ProfileRow, RoleRow
from app.services import assessment_service


def _workspace() -> tuple[Session, AuthorizationContext]:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    db = sessionmaker(bind=engine, autoflush=False, autocommit=False)()
    user_id, organization_id, membership_id, role_id = [str(uuid4()) for _ in range(4)]
    db.add(OrganizationRow(id=organization_id, slug="clinic-one", name="Clinic One", status="active"))
    db.add(ProfileRow(id=user_id, display_name="Dr Example", email="doctor@example.test", status="active"))
    db.add(RoleRow(id=role_id, name="clinician"))
    db.flush()
    db.add(OrganizationMembershipRow(
        id=membership_id, organization_id=organization_id, user_id=user_id,
        role_id=role_id, status="active",
    ))
    db.commit()
    context = AuthorizationContext(
        user_id=__import__("uuid").UUID(user_id),
        organization_id=__import__("uuid").UUID(organization_id),
        membership_id=__import__("uuid").UUID(membership_id),
        permissions=frozenset({"patient.read", "patient.create", "patient.update"}),
        role_keys=frozenset({"clinician"}),
    )
    return db, context


def test_registration_creates_owned_patient_and_profile_aggregates() -> None:
    db, context = _workspace()
    try:
        patient = assessment_service.create_patient(db, {
            "display_name": "Jordan Example",
            "preferred_name": "Jordan",
            "date_of_birth": date(1985, 5, 10),
            "diagnoses": ["hypertension", "type 2 diabetes"],
            "identifiers": [{"type": "local", "value": "pt-001"}],
        }, context)
        assert patient["display_name"] == "Jordan Example"
        assert patient["preferred_name"] == "Jordan"
        assert patient["identifiers"][0]["value"] == "PT-001"
        assert patient["created_by"] == str(context.user_id)

        profile = assessment_service.get_patient_profile(db, patient["id"], context)
        assert profile is not None
        assert profile["clinical_summary"]["active_diagnoses"] == 2
        assert len(profile["clinical_context"]["conditions"]) == 2
        assert profile["status"] == "active"
    finally:
        db.close()


def test_duplicate_identity_is_flagged_without_auto_merge() -> None:
    db, context = _workspace()
    try:
        assessment_service.create_patient(db, {
            "display_name": "Jordan Example", "date_of_birth": date(1985, 5, 10),
        }, context)
        with pytest.raises(HTTPException) as exc:
            assessment_service.create_patient(db, {
                "display_name": "jordan example", "date_of_birth": date(1985, 5, 10),
            }, context)
        assert exc.value.status_code == 409
        assert exc.value.detail["code"] == "possible_duplicate"
    finally:
        db.close()


def test_archive_and_restore_preserve_patient_record() -> None:
    db, context = _workspace()
    try:
        patient = assessment_service.create_patient(db, {"display_name": "Jordan Example"}, context)
        archived = assessment_service.archive_patient(db, patient["id"], context, "duplicate review")
        assert archived is not None and archived["status"] == "archived"
        assert assessment_service.get_patient(db, patient["id"], context) is None
        restored = assessment_service.restore_patient(db, patient["id"], context)
        assert restored is not None and restored["status"] == "active"
        assert assessment_service.get_patient(db, patient["id"], context) is not None
    finally:
        db.close()
