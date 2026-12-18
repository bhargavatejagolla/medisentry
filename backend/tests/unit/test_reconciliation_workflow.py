from __future__ import annotations

from uuid import UUID

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from app.api.reconciliation import (
    CompleteRequest,
    ItemCreate,
    ItemReview,
    ItemsImport,
    SessionCreate,
    add_item,
    import_items,
    complete_session,
    create_session,
    review_item,
)
from app.authorization.permissions import AuthorizationContext
from app.db.models import (
    AuditEventRow,
    MedicationChangeRow,
    MedicationSourceRow,
    OrganizationMembershipRow,
    OrganizationRow,
    PatientAccessRow,
    PatientMedicationRow,
    PatientRow,
    ProfileRow,
    RoleRow,
)
from app.db.models import Base


@pytest.fixture
def workflow_db() -> tuple[Session, AuthorizationContext, PatientRow, PatientMedicationRow]:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, expire_on_commit=False)()
    org = OrganizationRow(slug="recon-test", name="Reconciliation Test")
    user = ProfileRow(display_name="Clinician")
    role = RoleRow(name="recon-clinician")
    db.add_all([org, user, role])
    db.flush()
    membership = OrganizationMembershipRow(organization_id=org.id, user_id=user.id, role_id=role.id, status="active")
    patient = PatientRow(organization_id=org.id, created_by=user.id, display_name="Test Patient")
    db.add_all([membership, patient])
    db.flush()
    db.add(PatientAccessRow(organization_id=org.id, patient_id=patient.id, user_id=user.id,
                            access_level="write", granted_by=user.id))
    medication = PatientMedicationRow(patient_id=patient.id, original_name="Metformin 500 mg",
                                      status="active", source="patient", medication_kind="reported",
                                      verification_status="unconfirmed", resolution_status="candidate")
    db.add(medication)
    db.commit()
    context = AuthorizationContext(
        user_id=UUID(user.id), organization_id=UUID(org.id), membership_id=UUID(membership.id),
        permissions=frozenset({"patient.read", "patient.update"}), role_keys=frozenset({"clinician"}),
    )
    yield db, context, patient, medication
    db.close()
    engine.dispose()


def test_reconciliation_continue_confirms_and_audits(workflow_db) -> None:
    db, context, patient, medication = workflow_db
    session = create_session(patient.id, SessionCreate(status="in_progress"), context, db)
    item = add_item(patient.id, session["id"], ItemCreate(reported_name="Metformin 500 mg"), context, db)
    assert item["match_status"] == "candidate"
    reviewed = review_item(patient.id, session["id"], item["id"], ItemReview(
        decision="continue", patient_medication_id=UUID(medication.id), match_status="confirmed"), context, db)
    assert reviewed["decision"] == "continue"
    completed = complete_session(patient.id, session["id"], CompleteRequest(completeness_acknowledged=True), context, db)
    assert completed["status"] == "completed"
    db.refresh(medication)
    assert medication.resolution_status == "confirmed"
    assert medication.verification_status == "unconfirmed"
    assert medication.source_id is not None
    assert db.get(MedicationSourceRow, medication.source_id) is not None
    changes = db.scalars(select(MedicationChangeRow).where(MedicationChangeRow.patient_medication_id == medication.id)).all()
    assert len(changes) == 1
    assert changes[0].reconciliation_session_id == session["id"]
    events = db.scalars(select(AuditEventRow).where(AuditEventRow.patient_id == patient.id)).all()
    assert any(event.action == "reconciliation_session_completed" for event in events)


def test_unresolved_entry_requires_explicit_limitations_and_is_not_synced(workflow_db) -> None:
    db, context, patient, medication = workflow_db
    session = create_session(patient.id, SessionCreate(status="in_progress"), context, db)
    item = add_item(patient.id, session["id"], ItemCreate(reported_name="Unclear tablet"), context, db)
    assert item["match_status"] == "unmatched"
    review_item(patient.id, session["id"], item["id"], ItemReview(
        decision="unable_to_verify", decision_reason="Patient could not identify the package."), context, db)
    with pytest.raises(HTTPException) as exc:
        complete_session(patient.id, session["id"], CompleteRequest(completeness_acknowledged=True), context, db)
    assert exc.value.status_code == 422
    completed = complete_session(patient.id, session["id"], CompleteRequest(
        completeness_acknowledged=True, limitations="One reported tablet remains unidentified."), context, db)
    assert completed["status"] == "completed"
    db.refresh(medication)
    assert medication.verification_status == "unconfirmed"
    assert medication.status == "active"
    assert len(db.scalars(select(MedicationChangeRow).where(MedicationChangeRow.reconciliation_session_id == session["id"])).all()) == 0


def test_stop_decision_discontinues_with_reason_and_history(workflow_db) -> None:
    db, context, patient, medication = workflow_db
    session = create_session(patient.id, SessionCreate(status="in_progress"), context, db)
    item = add_item(patient.id, session["id"], ItemCreate(reported_name="Metformin 500 mg"), context, db)
    review_item(patient.id, session["id"], item["id"], ItemReview(
        decision="stop", patient_medication_id=UUID(medication.id), match_status="confirmed", decision_reason="Clinician confirmed it was stopped."), context, db)
    complete_session(patient.id, session["id"], CompleteRequest(completeness_acknowledged=True), context, db)
    db.refresh(medication)
    assert medication.status == "discontinued"
    assert medication.discontinuation_reason == "Clinician confirmed it was stopped."
    history = db.scalars(select(MedicationChangeRow).where(MedicationChangeRow.patient_medication_id == medication.id)).all()
    assert history[0].change_type == "reconciliation_discontinued"


def test_bulk_import_and_unmatched_start_preserve_identity_uncertainty(workflow_db) -> None:
    db, context, patient, _medication = workflow_db
    session = create_session(patient.id, SessionCreate(status="in_progress"), context, db)
    imported = import_items(patient.id, session["id"], ItemsImport(items=[
        ItemCreate(reported_name="Unlisted tablet", strength="10 mg"),
        ItemCreate(reported_name="Second reported medicine"),
    ]), context, db)
    assert len(imported) == 2
    assert imported[0]["match_status"] == "unmatched"
    assert imported[1]["match_status"] == "unmatched"
    review_item(patient.id, session["id"], imported[0]["id"], ItemReview(
        decision="start", decision_reason="Clinician records the patient-reported medicine."), context, db)
    review_item(patient.id, session["id"], imported[1]["id"], ItemReview(
        decision="unable_to_verify", decision_reason="Packaging not available."), context, db)
    completed = complete_session(patient.id, session["id"], CompleteRequest(
        completeness_acknowledged=True,
        limitations="Both reported medicines remain unmatched; one could not be verified."), context, db)
    assert completed["status"] == "completed"
    created = db.scalar(select(PatientMedicationRow).where(
        PatientMedicationRow.patient_id == patient.id,
        PatientMedicationRow.original_name == "Unlisted tablet",
    ))
    assert created is not None
    assert created.status == "unknown"
    assert created.verification_status == "unconfirmed"
    assert created.resolution_status == "unmatched"
    assert created.resolution_ambiguity is False


def test_bulk_import_flags_duplicate_reported_entries(workflow_db) -> None:
    db, context, patient, _medication = workflow_db
    session = create_session(patient.id, SessionCreate(status="in_progress"), context, db)
    imported = import_items(patient.id, session["id"], ItemsImport(items=[
        ItemCreate(reported_name="Vitamin D"),
        ItemCreate(reported_name="  vitamin   d  "),
    ]), context, db)
    assert imported[0]["duplicate_of_item_id"] is None
    assert imported[1]["duplicate_of_item_id"] == imported[0]["id"]
    assert imported[1]["match_status"] == "ambiguous"
