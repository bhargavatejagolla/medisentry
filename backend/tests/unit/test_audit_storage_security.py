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
