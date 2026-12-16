from __future__ import annotations

import io
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException, UploadFile
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool
from starlette.datastructures import Headers

from app.api.portal import (
    LinkPatientUserRequest,
    get_my_patient_record,
    link_user_to_patient,
    upload_my_prescription_document,
)
from app.auth.schemas import AuthenticatedUser
from app.authorization.permissions import load_authorization_context
from app.db.models import (
    Base,
    OrganizationMembershipRow,
    OrganizationRow,
    PatientAccessRow,
    PatientRow,
    PermissionRow,
    ProfileRow,
    RolePermissionRow,
    RoleRow,
)
from app.prescriptions.service import list_organization_prescription_jobs
from app.storage.service import list_patient_documents, upload_patient_document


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


def _make_upload(filename: str = "rx_cardiology.png", content_type: str = "image/png") -> UploadFile:
    png_bytes = b"\x89PNG\r\n\x1a\n" + b"0" * 64
    return UploadFile(
        file=io.BytesIO(png_bytes),
        filename=filename,
        headers=Headers({"content-type": content_type}),
    )


def test_phase10_7_staff_and_portal_prescription_intake_with_provenance(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_storage = _FakeStorageClient()
    monkeypatch.setattr("app.storage.service._storage_client", lambda: fake_storage)

    db = _mem_db()
    org_id = str(uuid4())
    db.add(OrganizationRow(id=org_id, name="District Hospital", slug="district-10-7", status="active"))

    clin_role_id = str(uuid4())
    pharm_role_id = str(uuid4())
    db.add(RoleRow(id=clin_role_id, name="clinician", description="clinician"))
    db.add(RoleRow(id=pharm_role_id, name="pharmacist", description="pharmacist"))

    perms = {
        p: str(uuid4())
        for p in ("patient.read", "document.read", "document.upload", "membership.role.assign")
    }
    for code, pid in perms.items():
        db.add(PermissionRow(id=pid, code=code, description=code))
    db.flush()

    for p in ("patient.read", "document.read", "document.upload"):
        db.add(RolePermissionRow(role_id=clin_role_id, permission_id=perms[p]))
        db.add(RolePermissionRow(role_id=pharm_role_id, permission_id=perms[p]))

    clin_uid, other_pharm_uid, pat_uid, stranger_uid = uuid4(), uuid4(), uuid4(), uuid4()
    for uid, email, name in (
        (clin_uid, "clin@hosp.org", "Dr Rao"),
        (other_pharm_uid, "pharm@hosp.org", "Pharm Meera"),
        (pat_uid, "pat@hosp.org", "Patient A"),
        (stranger_uid, "stranger@hosp.org", "Stranger"),
    ):
        db.add(ProfileRow(id=str(uid), email=email, display_name=name, status="active"))

    db.add(OrganizationMembershipRow(id=str(uuid4()), organization_id=org_id, user_id=str(clin_uid), role_id=clin_role_id, status="active"))
    db.add(OrganizationMembershipRow(id=str(uuid4()), organization_id=org_id, user_id=str(other_pharm_uid), role_id=pharm_role_id, status="active"))

    pat_id = str(uuid4())
    db.add(PatientRow(id=pat_id, organization_id=org_id, created_by=str(clin_uid), display_name="[SYNTHETIC] Pat A", age=68))
    db.add(PatientAccessRow(organization_id=org_id, patient_id=pat_id, user_id=str(clin_uid), access_level="write"))
    db.commit()

    clin_ctx = load_authorization_context(db, clin_uid, org_id)
    pharm_ctx = load_authorization_context(db, other_pharm_uid, org_id)

    # 1. Staff upload with multi-doctor provenance
    staff_doc = upload_patient_document(
        db,
        clin_ctx,
        pat_id,
        _make_upload("ortho_rx.png"),
        prescriber_name="Dr. Kulkarni",
        prescriber_specialty="Orthopaedics",
        facility_name="Chandrapuri Ortho Clinic",
        prescription_date="2026-11-20",
    )
    assert staff_doc.prescriber_name == "Dr. Kulkarni"
    assert staff_doc.prescriber_specialty == "Orthopaedics"
    assert staff_doc.facility_name == "Chandrapuri Ortho Clinic"
    assert staff_doc.prescription_date == "2026-11-20"

    docs_list = list_patient_documents(db, clin_ctx, pat_id)
    assert len(docs_list) == 1
    assert docs_list[0]["prescriber_name"] == "Dr. Kulkarni"
    assert docs_list[0]["prescription_date"] == "2026-11-20"

    # 2. Link Patient A and upload prescription via /portal (auto-queues OCR job)
    link_user_to_patient(
        pat_id,
        LinkPatientUserRequest(email="pat@hosp.org"),
        context=clin_ctx,
        db=db,
    )
    pat_user = AuthenticatedUser(id=pat_uid, email="pat@hosp.org", role="authenticated")
    stranger_user = AuthenticatedUser(id=stranger_uid, email="stranger@hosp.org", role="authenticated")

    req = SimpleNamespace(client=SimpleNamespace(host="127.0.0.1"), headers={"user-agent": "pytest"})
    portal_upload = upload_my_prescription_document(
        pat_id,
        request=req,  # type: ignore[arg-type]
        file=_make_upload("cardio_rx.png"),
        prescriber_name="Dr. Nair",
        prescriber_specialty="Cardiology",
        facility_name="District Heart Unit",
        prescription_date="2026-12-01",
        user=pat_user,
        db=db,
        x_request_id=None,
    )
    assert portal_upload["prescriber_name"] == "Dr. Nair"
    assert portal_upload["prescriber_specialty"] == "Cardiology"
    assert portal_upload["facility_name"] == "District Heart Unit"
    assert portal_upload["prescription_date"] == "2026-12-01"
    assert portal_upload["processing_status"] == "queued"
    assert portal_upload["job_id"]

    # 3. Portal record reflects uploaded prescription + OCR queue state
    portal_record = get_my_patient_record(pat_id, user=pat_user, db=db)
    cardio_docs = [d for d in portal_record["documents"] if d["id"] == portal_upload["id"]]
    assert len(cardio_docs) == 1
    assert cardio_docs[0]["processing_status"] == "queued"
    assert cardio_docs[0]["prescriber_name"] == "Dr. Nair"
    assert cardio_docs[0]["job_id"] == portal_upload["job_id"]

    # 4. Cross-patient upload rejected
    with pytest.raises(HTTPException) as exc:
        upload_my_prescription_document(
            pat_id,
            request=req,  # type: ignore[arg-type]
            file=_make_upload("unauth.png"),
            user=stranger_user,
            db=db,
            x_request_id=None,
        )
    assert exc.value.status_code == 403

    # 5. Organization OCR queue respects patient_access
    clin_jobs = list_organization_prescription_jobs(db, clin_ctx)
    assert len(clin_jobs) == 1
    assert clin_jobs[0]["id"] == portal_upload["job_id"]
    assert clin_jobs[0]["patient_display_name"] == "[SYNTHETIC] Pat A"
    assert clin_jobs[0]["prescriber_name"] == "Dr. Nair"
    assert clin_jobs[0]["prescription_date"] == "2026-12-01"

    pharm_jobs_before = list_organization_prescription_jobs(db, pharm_ctx)
    assert pharm_jobs_before == []
