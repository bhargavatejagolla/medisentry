from __future__ import annotations

import io
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import UploadFile
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool
from starlette.datastructures import Headers

from app.api.portal import (
    LinkPatientUserRequest,
    PatientCorrectionRequest,
    get_my_patient_record,
    link_user_to_patient,
    submit_patient_correction_request,
    upload_my_prescription_document,
)
from app.api.reconciliation import get_consolidated_medication_view
from app.auth.schemas import AuthenticatedUser
from app.authorization.permissions import load_authorization_context
from app.db.models import (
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
from app.prescriptions.service import list_organization_prescription_jobs
from app.services.assessment_service import run_and_persist_assessment


def _mem_db() -> Session:
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)()


class _FakeBucket:
    def __init__(self, store: dict[str, bytes]) -> None:
        self._store = store

    def upload(self, path: str, payload: bytes, _opts: dict[str, str]) -> None:
        self._store[path] = payload

    def remove(self, paths: list[str]) -> None:
        for path in paths:
            self._store.pop(path, None)


class _FakeStorageClient:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}
        self.storage = SimpleNamespace(from_=lambda _bucket: _FakeBucket(self.objects))


def test_phase10_9_full_three_role_hospital_workflow(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_storage = _FakeStorageClient()
    monkeypatch.setattr("app.storage.service._storage_client", lambda: fake_storage)

    db = _mem_db()
    org_id = str(uuid4())
    db.add(OrganizationRow(id=org_id, name="Chandrapuri District Hospital", slug="chandrapuri-10-9", status="active"))

    clin_role_id, pharm_role_id = str(uuid4()), str(uuid4())
    db.add(RoleRow(id=clin_role_id, name="clinician", description="clinician"))
    db.add(RoleRow(id=pharm_role_id, name="pharmacist", description="pharmacist"))

    perm_codes = (
        "patient.read",
        "patient.update",
        "document.read",
        "document.upload",
        "assessment.run",
        "assessment.read",
        "alert.read",
        "alert.review",
        "membership.role.assign",
    )
    perms = {code: str(uuid4()) for code in perm_codes}
    for code, pid in perms.items():
        db.add(PermissionRow(id=pid, code=code, description=code))
    db.flush()

    for code in perm_codes:
        db.add(RolePermissionRow(role_id=clin_role_id, permission_id=perms[code]))
    for code in ("patient.read", "document.read", "document.upload", "alert.read", "alert.review"):
        db.add(RolePermissionRow(role_id=pharm_role_id, permission_id=perms[code]))

    clin_uid, pharm_uid, pat_uid = uuid4(), uuid4(), uuid4()
    for uid, email, name in (
        (clin_uid, "doctor@chandrapuri.org", "Dr. Sharma"),
        (pharm_uid, "pharm@chandrapuri.org", "Pharmacist Meera"),
        (pat_uid, "patient@chandrapuri.org", "Ramesh Kumar"),
    ):
        db.add(ProfileRow(id=str(uid), email=email, display_name=name, status="active"))

    db.add(OrganizationMembershipRow(id=str(uuid4()), organization_id=org_id, user_id=str(clin_uid), role_id=clin_role_id, status="active"))
    db.add(OrganizationMembershipRow(id=str(uuid4()), organization_id=org_id, user_id=str(pharm_uid), role_id=pharm_role_id, status="active"))

    pat_id = str(uuid4())
    db.add(
        PatientRow(
            id=pat_id,
            organization_id=org_id,
            created_by=str(clin_uid),
            display_name="[SYNTHETIC] Ramesh Kumar",
            age=73,
            egfr=26,
            weight_kg=62.0,
            pregnant=False,
            diagnoses_json='["HTN", "DM2", "CKD 3b"]',
        )
    )
    db.add(PatientAccessRow(organization_id=org_id, patient_id=pat_id, user_id=str(clin_uid), access_level="write"))
    db.add(PatientAccessRow(organization_id=org_id, patient_id=pat_id, user_id=str(pharm_uid), access_level="read"))

    db.add(
        PatientMedicationRow(
            id=str(uuid4()),
            patient_id=pat_id,
            original_name="Glycomet 500",
            normalized_name="metformin",
            dose="500 mg",
            frequency="1-0-1",
            status="active",
            source="clinician",
        )
    )
    db.commit()

    clin_ctx = load_authorization_context(db, clin_uid, org_id)
    pharm_ctx = load_authorization_context(db, pharm_uid, org_id)

    # 1. Link patient account and upload prescription from /portal
    link_user_to_patient(pat_id, LinkPatientUserRequest(email="patient@chandrapuri.org"), context=clin_ctx, db=db)
    pat_user = AuthenticatedUser(id=pat_uid, email="patient@chandrapuri.org", role="authenticated")
    req = SimpleNamespace(client=SimpleNamespace(host="127.0.0.1"), headers={"user-agent": "pytest-e2e"})
    rx_file = UploadFile(
        file=io.BytesIO(b"\x89PNG\r\n\x1a\n" + b"0" * 64),
        filename="specialist_cardio_rx.png",
        headers=Headers({"content-type": "image/png"}),
    )
    uploaded = upload_my_prescription_document(
        pat_id,
        request=req,  # type: ignore[arg-type]
        file=rx_file,
        prescriber_name="Dr. Nair",
        prescriber_specialty="Cardiology",
        facility_name="District Heart Unit",
        prescription_date="2026-12-10",
        user=pat_user,
        db=db,
        x_request_id=None,
    )
    assert uploaded["processing_status"] == "queued"

    # 2. Pharmacist sees the queued OCR job with multi-doctor provenance
    pharm_queue = list_organization_prescription_jobs(db, pharm_ctx)
    assert len(pharm_queue) == 1
    assert pharm_queue[0]["id"] == uploaded["job_id"]
    assert pharm_queue[0]["prescriber_name"] == "Dr. Nair"

    # 3. Patient submits a medication correction request
    submit_patient_correction_request(
        pat_id,
        PatientCorrectionRequest(medication_name="Glycomet 500", message="Taking half tablet in evening"),
        user=pat_user,
        db=db,
    )

    # 4. Clinician inspects consolidated view & runs safety assessment
    consolidated = get_consolidated_medication_view(pat_id, context=clin_ctx, db=db)
    assert consolidated["active_medication_count"] == 1
    assert len(consolidated["multi_doctor_sources"]) == 1
    assert len(consolidated["patient_correction_requests"]) == 1

    assessment = run_and_persist_assessment(db, pat_id, clin_ctx)
    assert assessment is not None
    assert "disclaimer" in assessment
    assert assessment["summary"]["total_medications"] == 1

    # 5. Patient portal remains safe & non-diagnostic
    portal = get_my_patient_record(pat_id, user=pat_user, db=db)
    assert portal["documents"][0]["processing_status"] == "queued"
    assert "decision support only" in portal["safeguard_notice"].lower()
