from __future__ import annotations

import json
from datetime import UTC, date, datetime
from typing import Any, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..audit.service import record_event
from ..authorization.patient_access import require_patient_access
from ..authorization.permissions import AuthorizationContext, bind_rls_context, require_permission
from ..db.models import (
    AuditEventRow,
    MedicationChangeRow,
    MedicationReconciliationItemRow,
    MedicationReconciliationSessionRow,
    MedicationSourceRow,
    OrganizationMembershipRow,
    PatientDocumentRow,
    PatientEncounterRow,
    PatientMedicationRow,
    PatientRow,
)
from ..db.session import get_db

router = APIRouter(prefix="/patients/{patient_id}/reconciliations", tags=["medication-reconciliation"])
consolidated_router = APIRouter(prefix="/patients/{patient_id}", tags=["medication-reconciliation"])

SessionStatus = Literal["draft", "in_progress", "needs_review", "completed", "cancelled"]
Decision = Literal["unreviewed", "continue", "start", "stop", "change", "duplicate", "not_taking", "unable_to_verify"]
MatchStatus = Literal["unmatched", "candidate", "ambiguous", "confirmed", "rejected"]
MedStatus = Literal["active", "discontinued", "on_hold", "unknown", "historical"]
MedKind = Literal["prescribed", "reported", "administered", "unknown"]


class SessionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    encounter_id: UUID | None = None
    source_label: str | None = Field(default=None, max_length=255)
    reconciliation_notes: str | None = Field(default=None, max_length=4000)
    status: Literal["draft", "in_progress"] = "draft"


class SessionUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["in_progress", "needs_review", "cancelled"] | None = None
    source_label: str | None = Field(default=None, max_length=255)
    reconciliation_notes: str | None = Field(default=None, max_length=4000)


class ItemCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reported_name: str = Field(min_length=1, max_length=255)
    strength: str | None = Field(default=None, max_length=64)
    dose: str | None = Field(default=None, max_length=64)
    route: str | None = Field(default=None, max_length=64)
    frequency: str | None = Field(default=None, max_length=64)
    reported_status: MedStatus = "unknown"
    medication_kind: MedKind = "reported"
    source_type: str = Field(default="patient_report", min_length=1, max_length=64)
    source_label: str | None = Field(default=None, max_length=255)
    prescribed_by: UUID | None = None
    start_date: date | None = None
    end_date: date | None = None
    effective_at: datetime | None = None
    patient_medication_id: UUID | None = None
    notes: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def validate_item(self) -> ItemCreate:
        if not self.reported_name.strip():
            raise ValueError("reported_name cannot be blank")
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("end_date cannot be earlier than start_date")
        return self


class ItemsImport(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[ItemCreate] = Field(min_length=1, max_length=100)


class ItemReview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Decision
    patient_medication_id: UUID | None = None
    match_status: MatchStatus | None = None
    decision_reason: str | None = Field(default=None, max_length=2000)
    duplicate_of_item_id: UUID | None = None
    strength: str | None = Field(default=None, max_length=64)
    dose: str | None = Field(default=None, max_length=64)
    route: str | None = Field(default=None, max_length=64)
    frequency: str | None = Field(default=None, max_length=64)
    reported_status: MedStatus | None = None
    start_date: date | None = None
    end_date: date | None = None
    effective_at: datetime | None = None

    @model_validator(mode="after")
    def validate_decision(self) -> ItemReview:
        if self.decision in {"stop", "change", "duplicate", "not_taking", "unable_to_verify"} and not (self.decision_reason and self.decision_reason.strip()):
            raise ValueError("A reason is required for this reconciliation decision")
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("end_date cannot be earlier than start_date")
        return self


class CompleteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    completeness_acknowledged: bool
    limitations: str | None = Field(default=None, max_length=4000)


def _patient(
    db: Session,
    patient_id: str,
    context: AuthorizationContext,
    write: bool,
    rls_permission: str = "prescription.reconcile",
) -> PatientRow:
    bind_rls_context(db, context, rls_permission if write else "patient.read")
    patient = require_patient_access(db, context, patient_id, "write" if write else "read")
    if write and patient.archived_at is not None:
        raise HTTPException(status_code=409, detail="Archived patient records are read-only")
    return patient


def _serialize_item(row: MedicationReconciliationItemRow) -> dict[str, Any]:
    return {
        "id": row.id, "session_id": row.session_id, "patient_medication_id": row.patient_medication_id,
        "reported_name": row.reported_name, "strength": row.strength, "dose": row.dose,
        "route": row.route, "frequency": row.frequency, "reported_status": row.reported_status,
        "medication_kind": row.medication_kind, "source_type": row.source_type,
        "source_label": row.source_label, "prescribed_by": row.prescribed_by,
        "start_date": row.start_date.isoformat() if row.start_date else None,
        "end_date": row.end_date.isoformat() if row.end_date else None,
        "effective_at": row.effective_at.isoformat() if row.effective_at else None,
        "match_status": row.match_status, "match_confidence": row.match_confidence,
        "match_method": row.match_method, "decision": row.decision,
        "decision_reason": row.decision_reason, "reviewed_by": row.reviewed_by,
        "reviewed_at": row.reviewed_at.isoformat() if row.reviewed_at else None,
        "duplicate_of_item_id": row.duplicate_of_item_id, "created_at": row.created_at.isoformat() if row.created_at else None,
    }


def _serialize_session(row: MedicationReconciliationSessionRow, include_items: bool = False) -> dict[str, Any]:
    result: dict[str, Any] = {
        "id": row.id, "patient_id": row.patient_id, "organization_id": row.organization_id,
        "encounter_id": row.encounter_id, "started_by": row.started_by,
        "completed_by": row.completed_by, "status": row.status,
        "completeness_acknowledged": row.completeness_acknowledged,
        "limitations": row.limitations, "source_label": row.source_label,
        "reconciliation_notes": row.reconciliation_notes,
        "completed_at": row.completed_at.isoformat() if row.completed_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }
    if include_items:
        result["items"] = [_serialize_item(item) for item in row.items]
        result["summary"] = {
            "total": len(row.items),
            "reviewed": sum(item.decision != "unreviewed" for item in row.items),
            "unresolved": sum(item.decision == "unable_to_verify" or item.match_status in {"unmatched", "candidate", "ambiguous", "rejected"} for item in row.items),
        }
    return result


def _get_session(db: Session, patient_id: str, session_id: str, lock: bool = False) -> MedicationReconciliationSessionRow:
    query = select(MedicationReconciliationSessionRow).options(selectinload(MedicationReconciliationSessionRow.items)).where(
        MedicationReconciliationSessionRow.id == session_id,
        MedicationReconciliationSessionRow.patient_id == patient_id,
    )
    if lock:
        query = query.with_for_update()
    row = db.scalar(query)
    if row is None:
        raise HTTPException(status_code=404, detail="Reconciliation session not found")
    return row


def _get_item(session: MedicationReconciliationSessionRow, item_id: str) -> MedicationReconciliationItemRow:
    item = next((candidate for candidate in session.items if candidate.id == item_id), None)
    if item is None:
        raise HTTPException(status_code=404, detail="Reconciliation item not found")
    return item


def _match_existing(db: Session, patient_id: str, reported_name: str) -> tuple[str, str | None, float | None]:
    """Conservative exact-text candidate matching; clinical identity is never auto-confirmed."""
    key = " ".join(reported_name.casefold().split())
    rows = db.scalars(select(PatientMedicationRow).where(
        PatientMedicationRow.patient_id == patient_id,
        PatientMedicationRow.status != "discontinued",
    )).all()
    matches = [row for row in rows if " ".join(row.original_name.casefold().split()) == key]
    if len(matches) == 1:
        return "candidate", matches[0].id, 1.0
    if len(matches) > 1:
        return "ambiguous", None, 1.0
    return "unmatched", None, None


def _snapshot(row: PatientMedicationRow) -> dict[str, Any]:
    return {"id": row.id, "source_id": row.source_id, "original_name": row.original_name, "strength": row.strength, "dose": row.dose,
        "route": row.route, "frequency": row.frequency, "status": row.status,
        "medication_kind": row.medication_kind, "verification_status": row.verification_status,
        "start_date": row.start_date.isoformat() if row.start_date else None,
        "end_date": row.end_date.isoformat() if row.end_date else None,
        "effective_at": row.effective_at.isoformat() if row.effective_at else None,
        "discontinued_at": row.discontinued_at.isoformat() if row.discontinued_at else None,
        "discontinuation_reason": row.discontinuation_reason}


def _attach_reconciliation_source(db: Session, medication: PatientMedicationRow,
                                   item: MedicationReconciliationItemRow,
                                   session: MedicationReconciliationSessionRow,
                                   context: AuthorizationContext) -> None:
    source = MedicationSourceRow(
        id=str(uuid4()), organization_id=str(context.organization_id),
        patient_id=medication.patient_id, source_type=item.source_type,
        source_label=item.source_label or session.source_label,
        captured_by=str(context.user_id),
    )
    db.add(source)
    db.flush()
    medication.source_id = source.id


def _record_med_change(db: Session, row: PatientMedicationRow, session: MedicationReconciliationSessionRow,
                       actor_id: str, change_type: str, previous: dict[str, Any], effective_at: datetime) -> None:
    db.add(MedicationChangeRow(
        id=str(uuid4()), patient_medication_id=row.id, reconciliation_session_id=session.id,
        change_type=change_type, previous_state_json=json.dumps(previous, sort_keys=True),
        new_state_json=json.dumps(_snapshot(row), sort_keys=True), changed_by=actor_id,
        effective_at=effective_at, recorded_at=datetime.now(UTC),
    ))


def _audit(db: Session, context: AuthorizationContext, patient_id: str, action: str, target_type: str,
           target_id: str, details: dict[str, Any] | None = None) -> None:
    record_event(db, action=action, target_type=target_type, target_id=target_id,
        actor_id=str(context.user_id), organization_id=str(context.organization_id),
        patient_id=patient_id, details=details or {})


def _validate_medication_link(db: Session, patient_id: str, medication_id: str | None) -> PatientMedicationRow | None:
    if medication_id is None:
        return None
    row = db.scalar(select(PatientMedicationRow).where(
        PatientMedicationRow.id == medication_id, PatientMedicationRow.patient_id == patient_id
    ).with_for_update())
    if row is None:
        raise HTTPException(status_code=422, detail="Linked medication must belong to this patient")
    return row


@router.post("", status_code=status.HTTP_201_CREATED)
def create_session(patient_id: str, payload: SessionCreate,
                   context: AuthorizationContext = Depends(require_permission("prescription.reconcile")),
                   db: Session = Depends(get_db)) -> dict[str, Any]:
    _patient(db, patient_id, context, True)
    if payload.encounter_id:
        encounter = db.scalar(select(PatientEncounterRow.id).where(
            PatientEncounterRow.id == str(payload.encounter_id), PatientEncounterRow.patient_id == patient_id,
            PatientEncounterRow.organization_id == str(context.organization_id)))
        if encounter is None:
            raise HTTPException(status_code=422, detail="Encounter must belong to this patient and organization")
    now = datetime.now(UTC)
    row = MedicationReconciliationSessionRow(
        id=str(uuid4()), organization_id=str(context.organization_id), patient_id=patient_id,
        encounter_id=str(payload.encounter_id) if payload.encounter_id else None,
        started_by=str(context.user_id), status=payload.status, source_label=payload.source_label,
        reconciliation_notes=payload.reconciliation_notes, created_at=now, updated_at=now,
    )
    db.add(row)
    _audit(db, context, patient_id, "reconciliation_session_created", "medication_reconciliation_session", row.id,
           {"status": row.status, "encounter_id": row.encounter_id})
    db.commit()
    db.refresh(row)
    return _serialize_session(row)


@router.get("")
def list_sessions(patient_id: str, context: AuthorizationContext = Depends(require_permission("patient.read")),
                  db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    _patient(db, patient_id, context, False)
    rows = db.scalars(select(MedicationReconciliationSessionRow).where(
        MedicationReconciliationSessionRow.patient_id == patient_id
    ).order_by(MedicationReconciliationSessionRow.created_at.desc())).all()
    return [_serialize_session(row) for row in rows]


@router.get("/{session_id}")
def get_session(patient_id: str, session_id: str,
                context: AuthorizationContext = Depends(require_permission("patient.read")),
                db: Session = Depends(get_db)) -> dict[str, Any]:
    _patient(db, patient_id, context, False)
    return _serialize_session(_get_session(db, patient_id, session_id), True)


@router.patch("/{session_id}")
def update_session(patient_id: str, session_id: str, payload: SessionUpdate,
                   context: AuthorizationContext = Depends(require_permission("prescription.reconcile")),
                   db: Session = Depends(get_db)) -> dict[str, Any]:
    _patient(db, patient_id, context, True)
    row = _get_session(db, patient_id, session_id, True)
    if row.status in {"completed", "cancelled"}:
        raise HTTPException(status_code=409, detail="Completed or cancelled sessions are immutable")
    changes = payload.model_dump(exclude_unset=True)
    next_status = changes.get("status", row.status)
    allowed = {"draft": {"draft", "in_progress", "cancelled"},
               "in_progress": {"in_progress", "needs_review", "cancelled"},
               "needs_review": {"needs_review", "in_progress", "cancelled"}}
    if next_status not in allowed.get(row.status, set()):
        raise HTTPException(status_code=409, detail=f"Invalid reconciliation status transition: {row.status} -> {next_status}")
    for key, value in changes.items():
        setattr(row, key, value)
    row.updated_at = datetime.now(UTC)
    _audit(db, context, patient_id, "reconciliation_session_updated", "medication_reconciliation_session", row.id,
           {"changed_fields": sorted(changes), "status": row.status})
    db.commit()
    return _serialize_session(row)


def _build_item(db: Session, patient_id: str, session: MedicationReconciliationSessionRow,
                payload: ItemCreate) -> MedicationReconciliationItemRow:
    linked = _validate_medication_link(db, patient_id, str(payload.patient_medication_id) if payload.patient_medication_id else None)
    match_status, candidate_id, confidence = _match_existing(db, patient_id, payload.reported_name)
    if linked:
        match_status, candidate_id, confidence = "candidate", linked.id, 1.0
    prescriber_id = None
    if payload.prescribed_by:
        membership = db.scalar(select(OrganizationMembershipRow.id).where(
            OrganizationMembershipRow.user_id == str(payload.prescribed_by),
            OrganizationMembershipRow.organization_id == str(session.organization_id),
            OrganizationMembershipRow.status == "active",
        ))
        if membership is None:
            raise HTTPException(status_code=422, detail="Prescriber must be an active member of this organization")
        prescriber_id = str(payload.prescribed_by)
    normalized_name = " ".join(payload.reported_name.casefold().split())
    prior_items = db.scalars(select(MedicationReconciliationItemRow).where(
        MedicationReconciliationItemRow.session_id == session.id
    )).all()
    duplicate = next((existing for existing in prior_items
        if " ".join(existing.reported_name.casefold().split()) == normalized_name), None)
    if duplicate:
        match_status = "ambiguous"
    now = datetime.now(UTC)
    return MedicationReconciliationItemRow(
        id=str(uuid4()), session_id=session.id, patient_medication_id=candidate_id,
        reported_name=payload.reported_name.strip(), strength=payload.strength, dose=payload.dose,
        route=payload.route, frequency=payload.frequency, reported_status=payload.reported_status,
        medication_kind=payload.medication_kind, source_type=payload.source_type,
        source_label=payload.source_label, prescribed_by=prescriber_id,
        start_date=payload.start_date, end_date=payload.end_date,
        effective_at=payload.effective_at, dose_details=payload.notes,
        duplicate_of_item_id=duplicate.id if duplicate else None,
        match_status=match_status, match_confidence=confidence,
        match_method="exact_text_candidate" if candidate_id else None,
        decision="unreviewed", created_at=now, updated_at=now,
    )


@router.post("/{session_id}/items", status_code=status.HTTP_201_CREATED)
def add_item(patient_id: str, session_id: str, payload: ItemCreate,
             context: AuthorizationContext = Depends(require_permission("prescription.reconcile")),
             db: Session = Depends(get_db)) -> dict[str, Any]:
    _patient(db, patient_id, context, True)
    session = _get_session(db, patient_id, session_id, True)
    if session.status not in {"draft", "in_progress", "needs_review"}:
        raise HTTPException(status_code=409, detail="Cannot add items to a completed or cancelled session")
    item = _build_item(db, patient_id, session, payload)
    db.add(item)
    session.status = "needs_review" if item.match_status in {"unmatched", "candidate", "ambiguous", "rejected"} else "in_progress"
    session.updated_at = datetime.now(UTC)
    _audit(db, context, patient_id, "reconciliation_item_added", "medication_reconciliation_item", item.id,
           {"session_id": session.id, "match_status": item.match_status, "reported_name": item.reported_name})
    db.commit()
    db.refresh(item)
    return _serialize_item(item)


@router.post("/{session_id}/items/import", status_code=status.HTTP_201_CREATED)
def import_items(patient_id: str, session_id: str, payload: ItemsImport,
                 context: AuthorizationContext = Depends(require_permission("prescription.reconcile")),
                 db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    _patient(db, patient_id, context, True)
    session = _get_session(db, patient_id, session_id, True)
    if session.status not in {"draft", "in_progress", "needs_review"}:
        raise HTTPException(status_code=409, detail="Cannot import into a completed or cancelled session")
    rows: list[MedicationReconciliationItemRow] = []
    for item_payload in payload.items:
        item_row = _build_item(db, patient_id, session, item_payload)
        db.add(item_row)
        db.flush()
        rows.append(item_row)
    session.status = "needs_review" if any(row.match_status in {"unmatched", "ambiguous"} for row in rows) else "in_progress"
    session.updated_at = datetime.now(UTC)
    for row in rows:
        _audit(db, context, patient_id, "reconciliation_item_imported", "medication_reconciliation_item", row.id,
               {"session_id": session.id, "match_status": row.match_status, "reported_name": row.reported_name})
    db.commit()
    for row in rows:
        db.refresh(row)
    return [_serialize_item(row) for row in rows]


@router.patch("/{session_id}/items/{item_id}")
def review_item(patient_id: str, session_id: str, item_id: str, payload: ItemReview,
                context: AuthorizationContext = Depends(require_permission("prescription.reconcile")),
                db: Session = Depends(get_db)) -> dict[str, Any]:
    _patient(db, patient_id, context, True)
    session = _get_session(db, patient_id, session_id, True)
    if session.status in {"completed", "cancelled"}:
        raise HTTPException(status_code=409, detail="Completed or cancelled sessions are immutable")
    item = _get_item(session, item_id)
    if payload.decision == "start":
        linked_id = None
    elif "patient_medication_id" in payload.model_fields_set:
        linked_id = str(payload.patient_medication_id) if payload.patient_medication_id else None
    else:
        linked_id = item.patient_medication_id
    linked = _validate_medication_link(db, patient_id, linked_id)
    if payload.decision in {"continue", "stop", "change", "not_taking"} and linked is None:
        raise HTTPException(status_code=422, detail="This decision requires a medication linked to this patient")
    if payload.decision in {"continue", "stop", "change", "not_taking"} and payload.match_status != "confirmed" and item.match_status != "confirmed":
        raise HTTPException(status_code=422, detail="Confirm the medication match before applying this decision to an existing medication")
    if payload.decision == "change" and not any(getattr(payload, field) is not None for field in ("strength", "dose", "route", "frequency", "reported_status", "start_date", "end_date")):
        raise HTTPException(status_code=422, detail="Provide at least one medication detail to change")
    if payload.decision == "duplicate":
        if payload.duplicate_of_item_id is None:
            raise HTTPException(status_code=422, detail="Select the reconciliation item this entry duplicates")
        if str(payload.duplicate_of_item_id) == item.id or not any(x.id == str(payload.duplicate_of_item_id) for x in session.items):
            raise HTTPException(status_code=422, detail="Duplicate target must be another item in this session")
    item.patient_medication_id = linked.id if linked else None
    if payload.match_status:
        item.match_status = payload.match_status
    elif linked and item.match_status == "unmatched":
        item.match_status = "candidate"
    item.decision = payload.decision
    item.decision_reason = payload.decision_reason.strip() if payload.decision_reason else None
    item.duplicate_of_item_id = str(payload.duplicate_of_item_id) if payload.duplicate_of_item_id else None
    item.reviewed_by = str(context.user_id)
    item.reviewed_at = datetime.now(UTC)
    for field in ("strength", "dose", "route", "frequency", "reported_status", "start_date", "end_date", "effective_at"):
        value = getattr(payload, field)
        if value is not None:
            setattr(item, field, value)
    item.updated_at = datetime.now(UTC)
    unresolved = any(
        x.decision == "unreviewed"
        or x.decision == "unable_to_verify"
        or x.match_status in {"unmatched", "candidate", "ambiguous", "rejected"}
        for x in session.items
    )
    session.status = "needs_review" if unresolved else "in_progress"
    session.updated_at = datetime.now(UTC)
    _audit(db, context, patient_id, "reconciliation_item_reviewed", "medication_reconciliation_item", item.id,
           {"session_id": session.id, "decision": item.decision, "match_status": item.match_status,
            "linked_medication_id": item.patient_medication_id, "reason_recorded": bool(item.decision_reason)})
    db.commit()
    db.refresh(item)
    return _serialize_item(item)


@router.post("/{session_id}/complete")
def complete_session(patient_id: str, session_id: str, payload: CompleteRequest,
                     context: AuthorizationContext = Depends(require_permission("prescription.reconcile")),
                     db: Session = Depends(get_db)) -> dict[str, Any]:
    _patient(db, patient_id, context, True)
    session = _get_session(db, patient_id, session_id, True)
    if session.status in {"completed", "cancelled"}:
        raise HTTPException(status_code=409, detail="Session is already closed")
    items = session.items
    if not items:
        raise HTTPException(status_code=409, detail="Add and review at least one medication entry before completion")
    unreviewed = [item for item in items if item.decision == "unreviewed"]
    if unreviewed:
        raise HTTPException(status_code=409, detail=f"{len(unreviewed)} medication entr(y/ies) still require clinician review")
    unresolved = [item for item in items if item.decision == "unable_to_verify" or item.match_status in {"unmatched", "candidate", "ambiguous", "rejected"}]
    if not payload.completeness_acknowledged:
        raise HTTPException(status_code=422, detail="Acknowledge the completeness limitations before completing reconciliation")
    if unresolved and not (payload.limitations and payload.limitations.strip()):
        raise HTTPException(status_code=422, detail="Document unresolved medication limitations before completing reconciliation")

    now = datetime.now(UTC)
    # Validate all linked medication references before applying any changes.
    linked_rows: dict[str, PatientMedicationRow] = {}
    actionable_links: dict[str, str] = {}
    for item in items:
        if item.patient_medication_id and item.decision in {"continue", "stop", "change"}:
            prior_decision = actionable_links.get(item.patient_medication_id)
            if prior_decision is not None:
                raise HTTPException(status_code=409, detail="A medication is linked to multiple conflicting decisions; mark duplicate entries explicitly before completion")
            actionable_links[item.patient_medication_id] = item.decision
    for item in items:
        if item.patient_medication_id:
            linked = _validate_medication_link(db, patient_id, item.patient_medication_id)
            if linked:
                linked_rows[linked.id] = linked

    for item in items:
        medication = linked_rows.get(item.patient_medication_id or "")
        effective_at = item.effective_at or now
        has_clinical_verify_authority = (
            "prescription.verify" in context.permissions
            or "assessment.run" in context.permissions
        )
        has_clinical_evidence = (
            item.medication_kind == "prescribed"
            or item.source_type in {"prescription", "prescription_document", "clinician_order", "ehr"}
        )
        if item.decision == "continue":
            if medication is None or item.match_status != "confirmed":
                raise HTTPException(status_code=409, detail=f"Medication match for '{item.reported_name}' must be confirmed before continuation")
            previous = _snapshot(medication)
            _attach_reconciliation_source(db, medication, item, session, context)
            medication.status = "active"
            medication.resolution_status = "confirmed"
            if has_clinical_verify_authority and has_clinical_evidence:
                medication.verification_status = "verified"
                medication.verified = True
                medication.verified_by = str(context.user_id)
                medication.verified_at = now
            medication.recorded_by = str(context.user_id)
            medication.updated_at = now
            _record_med_change(db, medication, session, str(context.user_id), "reconciliation_continued", previous, effective_at)
            _audit(db, context, patient_id, "medication_reconciliation_continued", "patient_medication", medication.id, {"session_id": session.id, "item_id": item.id, "clinically_verified": medication.verified})
        elif item.decision == "start":
            source = MedicationSourceRow(id=str(uuid4()), organization_id=str(context.organization_id), patient_id=patient_id,
                source_type=item.source_type, source_label=item.source_label or session.source_label,
                captured_by=str(context.user_id))
            # A confirmed catalogue/text match resolves identity, but does not by itself
            # establish clinical verification without verification authority and clinical evidence.
            identity_confirmed = item.match_status == "confirmed"
            clinically_verified = bool(
                identity_confirmed and has_clinical_verify_authority and has_clinical_evidence
            )
            med = PatientMedicationRow(
                id=str(uuid4()), patient_id=patient_id, source_id=source.id,
                original_name=item.reported_name, strength=item.strength, dose=item.dose,
                route=item.route, frequency=item.frequency,
                status=item.reported_status if identity_confirmed else "unknown",
                source="clinician" if item.medication_kind == "prescribed" else "patient",
                medication_kind=item.medication_kind, start_date=item.start_date, end_date=item.end_date,
                effective_at=effective_at, prescribed_by=item.prescribed_by,
                discontinued_at=now if identity_confirmed and item.reported_status == "discontinued" else None,
                discontinuation_reason=(item.decision_reason or "Reported as discontinued during reconciliation") if identity_confirmed and item.reported_status == "discontinued" else None,
                recorded_by=str(context.user_id),
                verification_status="verified" if clinically_verified else "unconfirmed",
                verified=clinically_verified,
                verified_by=str(context.user_id) if clinically_verified else None,
                verified_at=now if clinically_verified else None,
                resolution_status="confirmed" if identity_confirmed else "unmatched",
                resolution_ambiguity=item.match_status == "ambiguous",
            )
            db.add_all([source, med])
            db.flush()
            item.patient_medication_id = med.id
            _record_med_change(db, med, session, str(context.user_id), "reconciliation_started", {}, effective_at)
            _audit(db, context, patient_id, "medication_reconciliation_started", "patient_medication", med.id,
                   {"session_id": session.id, "item_id": item.id, "identity_confirmed": identity_confirmed, "clinically_verified": clinically_verified})
        elif item.decision == "stop":
            if medication is None:
                raise HTTPException(status_code=409, detail=f"Medication link missing for stop decision: {item.reported_name}")
            previous = _snapshot(medication)
            _attach_reconciliation_source(db, medication, item, session, context)
            medication.status = "discontinued"
            medication.discontinued_at = now
            medication.discontinuation_reason = item.decision_reason
            medication.end_date = medication.end_date or effective_at.date()
            medication.recorded_by = str(context.user_id)
            medication.updated_at = now
            _record_med_change(db, medication, session, str(context.user_id), "reconciliation_discontinued", previous, effective_at)
            _audit(db, context, patient_id, "medication_reconciliation_discontinued", "patient_medication", medication.id,
                   {"session_id": session.id, "item_id": item.id, "reason": item.decision_reason})
        elif item.decision == "change":
            if medication is None:
                raise HTTPException(status_code=409, detail=f"Medication link missing for change decision: {item.reported_name}")
            previous = _snapshot(medication)
            _attach_reconciliation_source(db, medication, item, session, context)
            for field in ("strength", "dose", "route", "frequency", "start_date", "end_date"):
                value = getattr(item, field)
                if value is not None:
                    setattr(medication, field, value)
            if item.reported_status:
                medication.status = item.reported_status
                if item.reported_status == "discontinued":
                    medication.discontinued_at = now
                    medication.discontinuation_reason = item.decision_reason or "Reported as discontinued during reconciliation"
                    medication.end_date = medication.end_date or effective_at.date()
                elif item.reported_status != "discontinued":
                    medication.discontinued_at = None
                    medication.discontinuation_reason = None
            medication.recorded_by = str(context.user_id)
            medication.updated_at = now
            _record_med_change(db, medication, session, str(context.user_id), "reconciliation_changed", previous, effective_at)
            _audit(db, context, patient_id, "medication_reconciliation_changed", "patient_medication", medication.id,
                   {"session_id": session.id, "item_id": item.id, "reason": item.decision_reason})
        elif item.decision in {"duplicate", "not_taking", "unable_to_verify"}:
            _audit(db, context, patient_id, f"medication_reconciliation_{item.decision}", "medication_reconciliation_item", item.id,
                   {"session_id": session.id, "reason": item.decision_reason, "no_medication_mutation": True})

    session.status = "completed"
    session.completeness_acknowledged = payload.completeness_acknowledged
    session.limitations = payload.limitations.strip() if payload.limitations else None
    session.completed_by = str(context.user_id)
    session.completed_at = now
    session.updated_at = now
    _audit(db, context, patient_id, "reconciliation_session_completed", "medication_reconciliation_session", session.id,
           {"item_count": len(items), "unresolved_count": len(unresolved), "limitations_documented": bool(session.limitations)})
    db.commit()
    return _serialize_session(_get_session(db, patient_id, session.id), True)


@consolidated_router.get("/consolidated-view")
def get_consolidated_medication_view(
    patient_id: str,
    context: AuthorizationContext = Depends(require_permission("patient.read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    bind_rls_context(db, context, "patient.read")
    patient = require_patient_access(db, context, patient_id, "read")

    meds = db.scalars(
        select(PatientMedicationRow)
        .where(PatientMedicationRow.patient_id == patient_id)
        .order_by(PatientMedicationRow.created_at.desc())
    ).all()

    docs = db.scalars(
        select(PatientDocumentRow)
        .where(
            PatientDocumentRow.patient_id == patient_id,
            PatientDocumentRow.organization_id == str(context.organization_id),
            PatientDocumentRow.status == "active",
        )
        .order_by(PatientDocumentRow.created_at.desc())
    ).all()

    correction_events = db.scalars(
        select(AuditEventRow)
        .where(
            AuditEventRow.organization_id == str(context.organization_id),
            AuditEventRow.action == "patient_correction_request",
            AuditEventRow.target_type == "patient",
            AuditEventRow.target_id == patient_id,
        )
        .order_by(AuditEventRow.occurred_at.desc())
        .limit(20)
    ).all()

    active_meds = [m for m in meds if m.status == "active"]
    by_generic: dict[str, list[PatientMedicationRow]] = {}
    for med in active_meds:
        key = (med.normalized_name or med.original_name or "").strip().lower()
        if key:
            by_generic.setdefault(key, []).append(med)

    duplicate_groups = [
        {
            "generic_name": key,
            "count": len(group),
            "entries": [
                {
                    "id": item.id,
                    "original_name": item.original_name,
                    "dose": item.dose,
                    "frequency": item.frequency,
                    "source": item.source,
                }
                for item in group
            ],
        }
        for key, group in by_generic.items()
        if len(group) >= 2
    ]

    completeness_gaps: list[dict[str, str]] = []
    if patient.egfr is None:
        completeness_gaps.append({
            "code": "missing_egfr",
            "label": "Renal function (eGFR) not recorded — kidney-dose rules cannot be verified.",
        })
    if patient.weight_kg is None:
        completeness_gaps.append({
            "code": "missing_weight",
            "label": "Body weight not recorded — weight-based dosing checks are limited.",
        })
    unresolved_count = sum(1 for m in active_meds if m.resolved_med_id is None)
    if unresolved_count:
        completeness_gaps.append({
            "code": "unresolved_medications",
            "label": f"{unresolved_count} active medication(s) are not resolved to a canonical catalogue identity.",
        })
    ambiguous_count = sum(1 for m in active_meds if m.resolution_ambiguity)
    if ambiguous_count:
        completeness_gaps.append({
            "code": "ambiguous_medications",
            "label": f"{ambiguous_count} active medication(s) have ambiguous identity resolution requiring verification.",
        })
    if correction_events:
        completeness_gaps.append({
            "code": "patient_corrections_pending",
            "label": f"{len(correction_events)} patient-reported medication correction request(s) await staff review.",
        })

    parsed_corrections: list[dict[str, Any]] = []
    for ev in correction_events:
        try:
            details = json.loads(ev.details_json) if ev.details_json else {}
        except ValueError:
            details = {}
        parsed_corrections.append({
            "id": ev.id,
            "medication_name": str(details.get("medication_name") or "Unspecified medication"),
            "message": str(details.get("message") or ""),
            "requires_staff_review": bool(details.get("requires_staff_review", True)),
            "created_at": ev.occurred_at.isoformat() if ev.occurred_at else None,
        })

    return {
        "patient_id": patient.id,
        "display_name": patient.display_name,
        "age": patient.age,
        "egfr": patient.egfr,
        "weight_kg": patient.weight_kg,
        "pregnant": patient.pregnant,
        "active_medication_count": len(active_meds),
        "total_medication_count": len(meds),
        "multi_doctor_sources": [
            {
                "document_id": d.id,
                "filename": d.original_filename,
                "prescriber_name": d.prescriber_name,
                "prescriber_specialty": d.prescriber_specialty,
                "facility_name": d.facility_name,
                "prescription_date": d.prescription_date,
                "uploaded_at": d.created_at.isoformat() if d.created_at else None,
            }
            for d in docs
        ],
        "duplicate_generic_groups": duplicate_groups,
        "completeness_gaps": completeness_gaps,
        "patient_correction_requests": parsed_corrections,
        "safeguard_notice": (
            "Decision support only · clinician decides. No issue found in what was seen does not mean "
            "this medication list is safe, because the list may be incomplete."
        ),
    }
