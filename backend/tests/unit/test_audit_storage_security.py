from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.audit.service import record_event
from app.db.models import AuditEventRow, Base, OrganizationRow, ProfileRow, PatientRow
from app.storage.service import _detect_mime, _safe_filename


def test_audit_event_is_structured_and_attributed() -> None:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        org_id = "00000000-0000-4000-8000-000000000001"
        user_id = "00000000-0000-4000-8000-000000000002"
        patient_id = "00000000-0000-4000-8000-000000000003"
        db.add(OrganizationRow(id=org_id, name="Test Clinic", slug="test-clinic"))
        db.add(ProfileRow(id=user_id, display_name="Test User"))
        db.flush()
        db.add(PatientRow(id=patient_id, organization_id=org_id, age=30, pregnant=False))
        db.flush()
        event = record_event(
            db, action="read", target_type="patient", target_id=patient_id,
            actor_id=user_id, organization_id=org_id, patient_id=patient_id,
            details={"operation": "read"}, request_id="req-1",
        )
        db.commit()
        stored = db.get(AuditEventRow, event.id)
        assert stored is not None
        assert stored.actor_user_id == user_id
        assert stored.patient_id == patient_id
        assert stored.request_id == "req-1"
        assert '"operation":"read"' in stored.details_json


def test_document_content_type_uses_file_signature() -> None:
    assert _detect_mime(b"%PDF-1.7\n") == "application/pdf"
    assert _detect_mime(b"\xff\xd8\xff\xe0") == "image/jpeg"
    assert _detect_mime(b"\x89PNG\r\n\x1a\n") == "image/png"
    assert _detect_mime(b"not a pdf") is None


def test_filename_cannot_escape_patient_object_prefix() -> None:
    assert _safe_filename("../../private.pdf") == "private.pdf"
    assert _safe_filename("C:\\temp\\script.exe") == "script.exe"
    assert _safe_filename("../") == "clinical-document"


def test_security_migration_contains_private_storage_and_immutable_audit_controls() -> None:
    from pathlib import Path

    migration = Path(__file__).resolve().parents[2] / "migrations" / "versions" / "0005_private_storage_audit_hardening.py"
    source = migration.read_text(encoding="utf-8")
    assert "public=false" in source
    assert "file_size_limit=10485760" in source
    assert "medisentry_storage_can_access_patient" in source
    assert "CREATE POLICY patient_documents_storage_select" in source
    assert "Direct browser INSERT is intentionally not granted" in source
    assert "audit_events_immutable" in source
    assert "audit_events_no_truncate" in source
    assert "REVOKE UPDATE, DELETE, TRUNCATE" in source


def test_document_upload_binds_rls_and_rejects_archived_patient(monkeypatch) -> None:
    from datetime import UTC, datetime
    from io import BytesIO
    from types import SimpleNamespace
    from uuid import UUID

    import pytest
    from fastapi import HTTPException, UploadFile

    from app.authorization.permissions import AuthorizationContext
    from app.storage import service

    calls: list[tuple[str, str]] = []
    monkeypatch.setattr(service, "bind_rls_context", lambda db, context, permission: calls.append(("rls", permission)))
    monkeypatch.setattr(service, "require_patient_access", lambda db, context, patient_id, level: (
        calls.append(("access", level)) or SimpleNamespace(archived_at=datetime.now(UTC))
    ))
    monkeypatch.setattr(service, "_storage_client", lambda: pytest.fail("storage must not be called for archived patients"))

    context = AuthorizationContext(
        user_id=UUID("00000000-0000-4000-8000-000000000002"),
        organization_id=UUID("00000000-0000-4000-8000-000000000001"),
        membership_id=UUID("00000000-0000-4000-8000-000000000004"),
        permissions=frozenset({"document.upload"}), role_keys=frozenset({"clinician"}),
    )
    upload = UploadFile(filename="note.pdf", file=BytesIO(b"%PDF-1.7\n"), headers=None)
    with pytest.raises(HTTPException) as error:
        service.upload_patient_document(None, context, "00000000-0000-4000-8000-000000000003", upload)
    assert error.value.status_code == 409
    assert calls == [("rls", "document.upload"), ("access", "write")]
