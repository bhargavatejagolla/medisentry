from __future__ import annotations

from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.auth import list_my_organizations
from app.api.portal import (
    LinkPatientUserRequest,
    PatientCorrectionRequest,
    get_my_linked_patients,
    get_my_patient_record,
    link_user_to_patient,
    submit_patient_correction_request,
)
from app.auth.schemas import AuthenticatedUser
from app.authorization.permissions import load_authorization_context
from app.db.models import (
    AuditEventRow,
    Base,
    OrganizationMembershipRow,
    OrganizationRow,
    PatientAccessRow,
    PatientMedicationRow,
    PatientRow,
    PermissionRow,
    ProfileRow,
    RolePermissionRow,
    RoleRow,
)


def _mem_db() -> Session:
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)()


def test_phase10_6_patient_link_isolation_and_three_roles() -> None:
    db = _mem_db()
    org_id = str(uuid4())
    db.add(OrganizationRow(id=org_id, name="Demo Hospital", slug="demo-10-6", status="active"))

    roles = {
        "clinician": str(uuid4()),
        "pharmacist": str(uuid4()),
    }
    for rname, rid in roles.items():
        db.add(RoleRow(id=rid, name=rname, description=rname))

    perms = {
        p: str(uuid4())
        for p in (
            "patient.read",
            "patient.create",
            "patient.update",
            "assessment.run",
            "alert.read",
            "alert.review",
            "membership.role.assign",
        )
    }
    for code, pid in perms.items():
        db.add(PermissionRow(id=pid, code=code, description=code))
    db.flush()

    for p in ("patient.read", "patient.create", "patient.update", "assessment.run", "alert.read", "alert.review"):
        db.add(RolePermissionRow(role_id=roles["clinician"], permission_id=perms[p]))
    for p in ("patient.read", "patient.update", "alert.read", "alert.review"):
        db.add(RolePermissionRow(role_id=roles["pharmacist"], permission_id=perms[p]))

    clin_uid, pharm_uid, pat_a_uid, pat_b_uid = uuid4(), uuid4(), uuid4(), uuid4()
    for uid, email, name in (
        (clin_uid, "clin@demo.org", "Dr Clin"),
        (pharm_uid, "pharm@demo.org", "Pharm Rev"),
        (pat_a_uid, "pata@demo.org", "Patient A"),
        (pat_b_uid, "patb@demo.org", "Patient B"),
    ):
        db.add(ProfileRow(id=str(uid), email=email, display_name=name, status="active"))

    db.add(OrganizationMembershipRow(id=str(uuid4()), organization_id=org_id, user_id=str(clin_uid), role_id=roles["clinician"], status="active"))
    db.add(OrganizationMembershipRow(id=str(uuid4()), organization_id=org_id, user_id=str(pharm_uid), role_id=roles["pharmacist"], status="active"))

    pat_a_id, pat_b_id = str(uuid4()), str(uuid4())
    db.add(PatientRow(id=pat_a_id, organization_id=org_id, created_by=str(clin_uid), display_name="[SYNTHETIC] Pat A", age=65))
    db.add(PatientRow(id=pat_b_id, organization_id=org_id, created_by=str(clin_uid), display_name="[SYNTHETIC] Pat B", age=70))
    db.add(PatientAccessRow(id=str(uuid4()), organization_id=org_id, patient_id=pat_a_id, user_id=str(clin_uid), access_level="write", granted_by=str(clin_uid)))
    db.add(PatientAccessRow(id=str(uuid4()), organization_id=org_id, patient_id=pat_b_id, user_id=str(clin_uid), access_level="write", granted_by=str(clin_uid)))
    db.add(PatientMedicationRow(id=str(uuid4()), patient_id=pat_a_id, original_name="Metformin 500 mg", normalized_name="metformin", status="active", verified=True, verification_status="verified"))
    db.commit()

    # 1. Clinician links Patient A user to Patient A record
    clin_ctx = load_authorization_context(db, clin_uid, UUID(org_id))
    link_res = link_user_to_patient(patient_id=pat_a_id, payload=LinkPatientUserRequest(email="pata@demo.org"), context=clin_ctx, db=db)
    assert link_res["status"] == "verified"

    # 2. Patient A /auth/organizations returns patient role only
    pat_a_user = AuthenticatedUser(id=pat_a_uid, email="pata@demo.org", role="authenticated")
    pat_orgs = list_my_organizations(user=pat_a_user, db=db)
    assert len(pat_orgs) == 1
    assert pat_orgs[0]["roles"] == ["patient"]
    assert "patient.own.read" in pat_orgs[0]["permissions"]

    # 3. Patient A has NO staff OrganizationMembership -> staff context rejected (403)
    with pytest.raises(HTTPException) as exc_staff:
        load_authorization_context(db, pat_a_uid, UUID(org_id))
    assert exc_staff.value.status_code == 403

    # 4. Patient A reads own record OK, Patient B denied (403)
    links = get_my_linked_patients(user=pat_a_user, db=db)
    assert len(links) == 1 and links[0]["patient_id"] == pat_a_id
    rec_a = get_my_patient_record(patient_id=pat_a_id, user=pat_a_user, db=db)
    assert rec_a["patient"]["id"] == pat_a_id
    assert len(rec_a["medications"]) == 1

    with pytest.raises(HTTPException) as exc_cross:
        get_my_patient_record(patient_id=pat_b_id, user=pat_a_user, db=db)
    assert exc_cross.value.status_code == 403

    # 5. Patient A correction creates audit event without mutating PatientMedicationRow
    corr = submit_patient_correction_request(
        patient_id=pat_a_id,
        payload=PatientCorrectionRequest(medication_name="Metformin 500 mg", message="Doctor stopped this last week"),
        user=pat_a_user,
        db=db,
    )
    assert corr["status"] == "submitted_for_review"
    med_row = db.scalar(select(PatientMedicationRow).where(PatientMedicationRow.patient_id == pat_a_id))
    assert med_row is not None and med_row.status == "active"
    audit = db.scalar(select(AuditEventRow).where(AuditEventRow.id == corr["audit_event_id"]))
    assert audit is not None and audit.action == "patient_correction_request"

    # 6. Pharmacist vs Clinician boundaries
    pharm_ctx = load_authorization_context(db, pharm_uid, UUID(org_id))
    assert "patient.update" in pharm_ctx.permissions
    assert "alert.review" in pharm_ctx.permissions
    assert "assessment.run" not in pharm_ctx.permissions
    assert "membership.role.assign" not in pharm_ctx.permissions
