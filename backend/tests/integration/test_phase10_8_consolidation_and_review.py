from __future__ import annotations

from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.portal import (
    LinkPatientUserRequest,
    PatientCorrectionRequest,
    link_user_to_patient,
    submit_patient_correction_request,
)
from app.api.reconciliation import get_consolidated_medication_view
from app.auth.schemas import AuthenticatedUser
from app.authorization.permissions import load_authorization_context
from app.db.models import (
    Base,
    OrganizationMembershipRow,
    OrganizationRow,
    PatientAccessRow,
    PatientDocumentRow,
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


def test_phase10_8_consolidated_multi_doctor_view_duplicates_and_corrections() -> None:
    db = _mem_db()
    org_id = str(uuid4())
    db.add(OrganizationRow(id=org_id, name="Chandrapuri District Hospital", slug="chandrapuri-10-8", status="active"))

    clin_role_id = str(uuid4())
    db.add(RoleRow(id=clin_role_id, name="clinician", description="clinician"))
    perms = {p: str(uuid4()) for p in ("patient.read", "membership.role.assign")}
    for code, pid in perms.items():
        db.add(PermissionRow(id=pid, code=code, description=code))
    db.flush()
    db.add(RolePermissionRow(role_id=clin_role_id, permission_id=perms["patient.read"]))

    clin_uid, unauth_clin_uid, pat_uid = uuid4(), uuid4(), uuid4()
    for uid, email, name in (
        (clin_uid, "clin@hosp.org", "Dr Rao"),
        (unauth_clin_uid, "other@hosp.org", "Dr Other"),
        (pat_uid, "pat@hosp.org", "Patient A"),
    ):
        db.add(ProfileRow(id=str(uid), email=email, display_name=name, status="active"))

    db.add(OrganizationMembershipRow(id=str(uuid4()), organization_id=org_id, user_id=str(clin_uid), role_id=clin_role_id, status="active"))
    db.add(OrganizationMembershipRow(id=str(uuid4()), organization_id=org_id, user_id=str(unauth_clin_uid), role_id=clin_role_id, status="active"))

    pat_id = str(uuid4())
    db.add(PatientRow(id=pat_id, organization_id=org_id, created_by=str(clin_uid), display_name="[SYNTHETIC] Elderly Polypharmacy", age=73, egfr=None, weight_kg=None))
    db.add(PatientAccessRow(organization_id=org_id, patient_id=pat_id, user_id=str(clin_uid), access_level="write"))

    # Two active entries sharing the same normalized generic (duplicate therapy signal)
    db.add(PatientMedicationRow(
        id=str(uuid4()), patient_id=pat_id,
        original_name="Glycomet 500", normalized_name="metformin",
        dose="500 mg", frequency="1-0-1", status="active", source="opd_rx",
        resolution_ambiguity=False,
    ))
    db.add(PatientMedicationRow(
        id=str(uuid4()), patient_id=pat_id,
        original_name="Metformin SR 500", normalized_name="metformin",
        dose="500 mg", frequency="OD", status="active", source="specialist_rx",
        resolution_ambiguity=True,
    ))

    # Multi-doctor prescription documents
    db.add(PatientDocumentRow(
        id=str(uuid4()), organization_id=org_id, patient_id=pat_id, uploaded_by=str(clin_uid),
        bucket_id="patient-documents", object_path="o/p/1.png", original_filename="cardio_rx.png",
        content_type="image/png", size_bytes=120, sha256_hex="a" * 64,
        prescriber_name="Dr. Nair", prescriber_specialty="Cardiology",
        facility_name="District Heart Unit", prescription_date="2026-12-01",
    ))
    db.add(PatientDocumentRow(
        id=str(uuid4()), organization_id=org_id, patient_id=pat_id, uploaded_by=str(clin_uid),
        bucket_id="patient-documents", object_path="o/p/2.png", original_filename="ortho_rx.png",
        content_type="image/png", size_bytes=120, sha256_hex="b" * 64,
        prescriber_name="Dr. Kulkarni", prescriber_specialty="Orthopaedics",
        facility_name="OPD Clinic", prescription_date="2026-11-15",
    ))
    db.commit()

    clin_ctx = load_authorization_context(db, clin_uid, org_id)
    unauth_ctx = load_authorization_context(db, unauth_clin_uid, org_id)

    # Link patient and submit a portal correction request
    link_user_to_patient(pat_id, LinkPatientUserRequest(email="pat@hosp.org"), context=clin_ctx, db=db)
    pat_user = AuthenticatedUser(id=pat_uid, email="pat@hosp.org", role="authenticated")
    submit_patient_correction_request(
        pat_id,
        PatientCorrectionRequest(medication_name="Glycomet 500", message="Stopped last week per OPD advice"),
        user=pat_user,
        db=db,
    )

    view = get_consolidated_medication_view(pat_id, context=clin_ctx, db=db)
    assert view["active_medication_count"] == 2
    assert len(view["multi_doctor_sources"]) == 2
    assert {s["prescriber_name"] for s in view["multi_doctor_sources"]} == {"Dr. Nair", "Dr. Kulkarni"}

    assert len(view["duplicate_generic_groups"]) == 1
    assert view["duplicate_generic_groups"][0]["generic_name"] == "metformin"
    assert view["duplicate_generic_groups"][0]["count"] == 2

    gap_codes = {g["code"] for g in view["completeness_gaps"]}
    assert {"missing_egfr", "missing_weight", "unresolved_medications", "ambiguous_medications", "patient_corrections_pending"} <= gap_codes

    assert len(view["patient_correction_requests"]) == 1
    assert view["patient_correction_requests"][0]["medication_name"] == "Glycomet 500"
    assert "decision support only" in view["safeguard_notice"].lower()
    assert "not mean this medication list is safe" in view["safeguard_notice"].lower()

    # Unauthorized clinician rejected (404 to avoid patient existence leak)
    with pytest.raises(HTTPException) as exc:
        get_consolidated_medication_view(pat_id, context=unauth_ctx, db=db)
    assert exc.value.status_code == 404
