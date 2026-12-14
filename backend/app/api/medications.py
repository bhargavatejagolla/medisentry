from __future__ import annotations

import json
from datetime import UTC, date, datetime
from typing import Any, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..audit.service import record_event
from ..services.monitoring_service import trigger_reassessment_request
from ..authorization.patient_access import require_patient_access
from ..authorization.permissions import AuthorizationContext, bind_rls_context, require_permission
from ..db.models import (
    MedicationChangeRow,
    MedicationSourceRow,
    OrganizationMembershipRow,
    PatientMedicationRow,
)
from ..db.session import get_db

router = APIRouter(prefix="/patients/{patient_id}/medications", tags=["patient-medications"])

MedicationStatus = Literal["active", "discontinued", "on_hold", "unknown", "historical"]
MedicationKind = Literal["prescribed", "reported", "administered", "unknown"]
VerificationStatus = Literal["unknown", "unconfirmed", "verified", "rejected"]


class MedicationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    original_name: str = Field(min_length=1, max_length=255)
    strength: str | None = Field(default=None, max_length=64)
    dose: str | None = Field(default=None, max_length=64)
    route: str | None = Field(default=None, max_length=64)
    frequency: str | None = Field(default=None, max_length=64)
    status: MedicationStatus = "unknown"
    medication_kind: MedicationKind = "reported"
    source_type: str = Field(default="patient_report", min_length=1, max_length=64)
    source_label: str | None = Field(default=None, max_length=255)
    start_date: date | None = None
    end_date: date | None = None
    effective_at: datetime | None = None
    prescribed_by: UUID | None = None
    verification_status: VerificationStatus = "unconfirmed"
    notes: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def validate_dates(self) -> MedicationCreate:
        if not self.original_name.strip():
            raise ValueError("original_name cannot be blank")
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("end_date cannot be earlier than start_date")
        return self


class MedicationUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    original_name: str | None = Field(default=None, min_length=1, max_length=255)
    strength: str | None = Field(default=None, max_length=64)
    dose: str | None = Field(default=None, max_length=64)
    route: str | None = Field(default=None, max_length=64)
    frequency: str | None = Field(default=None, max_length=64)
    status: MedicationStatus | None = None
    medication_kind: MedicationKind | None = None
    start_date: date | None = None
    end_date: date | None = None
    effective_at: datetime | None = None
    prescribed_by: UUID | None = None
    verification_status: VerificationStatus | None = None
    discontinuation_reason: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def validate_dates(self) -> MedicationUpdate:
        if self.original_name is not None and not self.original_name.strip():
            raise ValueError("original_name cannot be blank")
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("end_date cannot be earlier than start_date")
        return self


def _snapshot(row: PatientMedicationRow) -> dict[str, Any]:
    return {
        "id": row.id, "original_name": row.original_name, "normalized_name": row.normalized_name,
        "strength": row.strength, "dose": row.dose, "route": row.route, "frequency": row.frequency,
        "status": row.status, "source": row.source, "medication_kind": row.medication_kind,
        "start_date": row.start_date.isoformat() if row.start_date else None,
        "end_date": row.end_date.isoformat() if row.end_date else None,
        "effective_at": row.effective_at.isoformat() if row.effective_at else None,
        "prescribed_by": row.prescribed_by, "recorded_by": row.recorded_by,
        "verification_status": row.verification_status, "verified": row.verified,
        "discontinued_at": row.discontinued_at.isoformat() if row.discontinued_at else None,
        "discontinuation_reason": row.discontinuation_reason,
    }


def _serialize(row: PatientMedicationRow) -> dict[str, Any]:
    result = _snapshot(row)
    result.update({
        "source_type": row.source_record.source_type if row.source_record else None,
        "source_label": row.source_record.source_label if row.source_record else None,
        "source_captured_by": row.source_record.captured_by if row.source_record else None,
        "source_recorded_at": row.source_record.created_at.isoformat() if row.source_record and row.source_record.created_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
        "source_id": row.source_id,
        "concept_id": row.concept_id,
        "resolution_status": row.resolution_status,
        "resolution_confidence": row.resolution_confidence,
        "resolution_method": row.resolution_method,
        "resolution_ambiguity": row.resolution_ambiguity,
    })
    return result


def _validate_prescriber(db: Session, context: AuthorizationContext, user_id: UUID | None) -> str | None:
    if user_id is None:
        return None
    member = db.scalar(select(OrganizationMembershipRow).where(
        OrganizationMembershipRow.user_id == str(user_id),
        OrganizationMembershipRow.organization_id == str(context.organization_id),
        OrganizationMembershipRow.status == "active",
    ))
    if member is None:
        raise HTTPException(status_code=422, detail="Prescriber must be an active member of this organization")
    return str(user_id)


def _get_medication(db: Session, patient_id: str, medication_id: str) -> PatientMedicationRow:
    row = db.scalar(select(PatientMedicationRow).where(
        PatientMedicationRow.id == medication_id,
        PatientMedicationRow.patient_id == patient_id,
    ))
    if row is None:
        raise HTTPException(status_code=404, detail="Medication not found")
    return row


def _classify_medication_change(changes: dict[str, Any]) -> str:
    if "status" in changes:
        return "discontinued" if changes["status"] == "discontinued" else "status_changed"
    if any(k in changes for k in ("strength", "dose", "frequency")):
        return "dosage_changed"
    if any(k in changes for k in ("route", "original_name")):
        return "formulation_changed"
    if "verification_status" in changes:
        return "verification_changed"
    return "updated"


def _record_change(db: Session, row: PatientMedicationRow, context: AuthorizationContext,
                   change_type: str, previous: dict[str, Any] | None, effective_at: datetime | None = None) -> None:
    db.add(MedicationChangeRow(
        id=str(uuid4()), patient_medication_id=row.id, change_type=change_type,
        previous_state_json=json.dumps(previous, sort_keys=True) if previous else None,
        new_state_json=json.dumps(_snapshot(row), sort_keys=True), changed_by=str(context.user_id),
        effective_at=effective_at or datetime.now(UTC), recorded_at=datetime.now(UTC),
    ))


@router.get("")
def list_medications(
    patient_id: str,
    medication_status: MedicationStatus | None = Query(default=None, alias="status"),
    include_historical: bool = True,
    context: AuthorizationContext = Depends(require_permission("patient.read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    require_patient_access(db, context, patient_id, "read")
    bind_rls_context(db, context, "patient.read")
    query = select(PatientMedicationRow).where(PatientMedicationRow.patient_id == patient_id)
    if medication_status:
        query = query.where(PatientMedicationRow.status == medication_status)
    elif not include_historical:
        query = query.where(PatientMedicationRow.status != "historical")
    rows = db.scalars(query.order_by(PatientMedicationRow.updated_at.desc())).all()
    return [_serialize(row) for row in rows]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_medication(
    patient_id: str, payload: MedicationCreate,
    context: AuthorizationContext = Depends(require_permission("patient.update")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    patient = require_patient_access(db, context, patient_id, "write")
    if patient.archived_at is not None:
        raise HTTPException(status_code=409, detail="Archived patient records are read-only; restore the patient first")
    bind_rls_context(db, context, "patient.update")
    prescriber = _validate_prescriber(db, context, payload.prescribed_by)
    source = MedicationSourceRow(
        id=str(uuid4()), organization_id=str(context.organization_id), patient_id=patient_id,
        source_type=payload.source_type, source_label=payload.source_label,
        captured_by=str(context.user_id),
    )
    now = datetime.now(UTC)
    row = PatientMedicationRow(
        id=str(uuid4()), patient_id=patient_id, source_id=source.id,
        original_name=payload.original_name.strip(), strength=payload.strength, dose=payload.dose,
        route=payload.route, frequency=payload.frequency, status=payload.status,
        source="clinician" if payload.medication_kind == "prescribed" else "patient",
        medication_kind=payload.medication_kind, start_date=payload.start_date, end_date=payload.end_date,
        effective_at=payload.effective_at or now, prescribed_by=prescriber,
        recorded_by=str(context.user_id), verification_status=payload.verification_status,
        verified=payload.verification_status == "verified",
        verified_by=str(context.user_id) if payload.verification_status == "verified" else None,
        verified_at=now if payload.verification_status == "verified" else None,
    )
    db.add_all([source, row])
    db.flush()
    _record_change(db, row, context, "created", None, row.effective_at)
    record_event(db, action="medication_created", target_type="patient_medication", target_id=row.id,
                 actor_id=str(context.user_id), organization_id=str(context.organization_id), patient_id=patient_id,
                 details={"medication_kind": row.medication_kind, "status": row.status, "source_id": source.id})
    trigger_reassessment_request(
        db,
        patient_id,
        trigger_type="medication_change",
        reason=f"Medication added: {row.original_name} ({row.status})",
        context=context,
        trigger_ref_id=row.id,
        idempotency_key=f"med_create:{row.id}",
        auto_commit=False,
        verify_access=False,
    )
    db.commit()
    db.refresh(row)
    return _serialize(row)


@router.patch("/{medication_id}")
def update_medication(
    patient_id: str, medication_id: str, payload: MedicationUpdate,
    context: AuthorizationContext = Depends(require_permission("patient.update")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    patient = require_patient_access(db, context, patient_id, "write")
    if patient.archived_at is not None:
        raise HTTPException(status_code=409, detail="Archived patient records are read-only; restore the patient first")
    bind_rls_context(db, context, "patient.update")
    row = _get_medication(db, patient_id, medication_id)
    previous = _snapshot(row)
    changes = payload.model_dump(exclude_unset=True)
    if "prescribed_by" in changes:
        changes["prescribed_by"] = _validate_prescriber(db, context, changes["prescribed_by"])
    next_status = changes.get("status", row.status)
    resulting_start = changes.get("start_date", row.start_date)
    resulting_end = changes.get("end_date", row.end_date)
    if resulting_start and resulting_end and resulting_end < resulting_start:
        raise HTTPException(status_code=422, detail="end_date cannot be earlier than start_date")
    if "original_name" in changes and changes["original_name"] is not None:
        changes["original_name"] = changes["original_name"].strip()
    allowed = {"active": {"active", "on_hold", "discontinued", "historical", "unknown"},
               "on_hold": {"on_hold", "active", "discontinued", "unknown"},
               "unknown": {"unknown", "active", "on_hold", "discontinued", "historical"},
               "historical": {"historical", "active", "discontinued"},
               "discontinued": {"discontinued", "active", "historical"}}
    if next_status not in allowed.get(row.status, set()):
        raise HTTPException(status_code=409, detail=f"Invalid medication status transition: {row.status} -> {next_status}")
    for key, value in changes.items():
        if key == "prescribed_by" and isinstance(value, UUID):
            value = str(value)
        setattr(row, key, value)
    now = datetime.now(UTC)
    if row.status == "discontinued" and previous["status"] != "discontinued":
        row.discontinued_at = now
        row.end_date = row.end_date or now.date()
    elif row.status != "discontinued":
        row.discontinued_at = None
        row.discontinuation_reason = None
    if "verification_status" in changes:
        row.verified = row.verification_status == "verified"
        row.verified_by = str(context.user_id) if row.verified else None
        row.verified_at = now if row.verified else None
    row.updated_at = now
    db.flush()
    change_type = _classify_medication_change(changes)
    change_effective_at = changes.get("effective_at") or now
    _record_change(db, row, context, change_type, previous, change_effective_at)
    record_event(db, action="medication_updated", target_type="patient_medication", target_id=row.id,
                 actor_id=str(context.user_id), organization_id=str(context.organization_id), patient_id=patient_id,
                 details={"changed_fields": sorted(changes), "previous_status": previous["status"], "new_status": row.status})
    trigger_reassessment_request(
        db,
        patient_id,
        trigger_type="medication_change",
        reason=f"Medication {change_type.replace('_', ' ')}: {row.original_name}",
        context=context,
        trigger_ref_id=row.id,
        idempotency_key=f"med_update:{row.id}:{now.isoformat()}",
        auto_commit=False,
        verify_access=False,
    )
    db.commit()
    db.refresh(row)
    return _serialize(row)


@router.post("/{medication_id}/discontinue")
def discontinue_medication(
    patient_id: str, medication_id: str,
    reason: str = Query(min_length=1, max_length=2000),
    effective_at: datetime | None = None,
    context: AuthorizationContext = Depends(require_permission("patient.update")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    patient = require_patient_access(db, context, patient_id, "write")
    if patient.archived_at is not None:
        raise HTTPException(status_code=409, detail="Archived patient records are read-only; restore the patient first")
    bind_rls_context(db, context, "patient.update")
    row = _get_medication(db, patient_id, medication_id)
    if row.status == "discontinued":
        raise HTTPException(status_code=409, detail="Medication is already discontinued")
    previous = _snapshot(row)
    now = datetime.now(UTC)
    row.status = "discontinued"
    row.discontinued_at = now
    row.discontinuation_reason = reason
    row.end_date = row.end_date or (effective_at or now).date()
    row.updated_at = now
    db.flush()
    _record_change(db, row, context, "discontinued", previous, effective_at or now)
    record_event(db, action="medication_discontinued", target_type="patient_medication", target_id=row.id,
                 actor_id=str(context.user_id), organization_id=str(context.organization_id), patient_id=patient_id,
                 details={"reason": reason, "effective_at": (effective_at or now).isoformat()})
    trigger_reassessment_request(
        db,
        patient_id,
        trigger_type="medication_change",
        reason=f"Medication discontinued: {row.original_name} ({reason})",
        context=context,
        trigger_ref_id=row.id,
        idempotency_key=f"med_disc:{row.id}:{now.isoformat()}",
        auto_commit=False,
        verify_access=False,
    )
    db.commit()
    db.refresh(row)
    return _serialize(row)


@router.get("/{medication_id}/history")
def medication_history(
    patient_id: str, medication_id: str,
    context: AuthorizationContext = Depends(require_permission("patient.read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    require_patient_access(db, context, patient_id, "read")
    bind_rls_context(db, context, "patient.read")
    row = _get_medication(db, patient_id, medication_id)
    changes = db.scalars(select(MedicationChangeRow).where(
        MedicationChangeRow.patient_medication_id == row.id
    ).order_by(MedicationChangeRow.recorded_at.asc())).all()
    return [{"id": c.id, "change_type": c.change_type, "previous_state": json.loads(c.previous_state_json) if c.previous_state_json else None,
             "new_state": json.loads(c.new_state_json), "changed_by": c.changed_by,
             "effective_at": c.effective_at.isoformat(), "recorded_at": c.recorded_at.isoformat()} for c in changes]
