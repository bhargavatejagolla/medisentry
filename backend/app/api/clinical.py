from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..authorization.patient_access import require_patient_access
from ..authorization.permissions import AuthorizationContext, bind_rls_context, require_permission
from ..db.models import (
    AssessmentRow, ClinicalObservationRow, PatientAllergyRow, PatientConditionRow,
    PatientEncounterRow, PatientMedicationRow, PatientRow,
)
from ..db.session import get_db
from ..audit.service import record_event
from ..services.monitoring_service import trigger_reassessment_request

router = APIRouter(prefix="/patients/{patient_id}", tags=["patient-clinical-context"])


class ConditionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=255)
    code_system: str | None = Field(default=None, max_length=64)
    code: str | None = Field(default=None, max_length=64)
    clinical_status: Literal["active", "resolved", "inactive", "unknown"] = "active"
    verification_status: Literal["unconfirmed", "confirmed", "refuted"] = "unconfirmed"
    source: str = Field(default="clinician", min_length=1, max_length=64)
    onset_at: datetime | None = None
    resolved_at: datetime | None = None
    notes: str | None = Field(default=None, max_length=4000)
    encounter_id: UUID | None = None


class ConditionUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, min_length=1, max_length=255)
    clinical_status: Literal["active", "resolved", "inactive", "unknown"] | None = None
    verification_status: Literal["unconfirmed", "confirmed", "refuted"] | None = None
    onset_at: datetime | None = None
    resolved_at: datetime | None = None
    notes: str | None = Field(default=None, max_length=4000)


class AllergyCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    substance: str = Field(min_length=1, max_length=255)
    reaction: str | None = Field(default=None, max_length=2000)
    severity: Literal["mild", "moderate", "severe", "unknown"] = "unknown"
    clinical_status: Literal["active", "inactive", "resolved", "unknown"] = "active"
    verification_status: Literal["unconfirmed", "confirmed", "refuted"] = "unconfirmed"
    source: str = Field(default="clinician", min_length=1, max_length=64)
    onset_at: datetime | None = None
    notes: str | None = Field(default=None, max_length=4000)
    encounter_id: UUID | None = None


class AllergyUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reaction: str | None = Field(default=None, max_length=2000)
    severity: Literal["mild", "moderate", "severe", "unknown"] | None = None
    clinical_status: Literal["active", "inactive", "resolved", "unknown"] | None = None
    verification_status: Literal["unconfirmed", "confirmed", "refuted"] | None = None
    notes: str | None = Field(default=None, max_length=4000)


class ObservationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    observation_type: Literal["weight", "egfr", "serum_creatinine", "blood_pressure", "heart_rate", "temperature", "height", "bmi", "pregnancy_status", "other"]
    value_numeric: float | None = None
    value_text: str | None = Field(default=None, max_length=500)
    unit: str | None = Field(default=None, max_length=64)
    observed_at: datetime
    source: str = Field(default="clinician", min_length=1, max_length=64)
    verification_status: Literal["unconfirmed", "confirmed", "refuted"] = "unconfirmed"
    interpretation: str | None = Field(default=None, max_length=64)
    notes: str | None = Field(default=None, max_length=4000)
    encounter_id: UUID | None = None

    @model_validator(mode="after")
    def require_value(self) -> ObservationCreate:
        if (self.value_numeric is None) == (self.value_text is None):
            raise ValueError("Provide exactly one of value_numeric or value_text")
        return self


class EncounterCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    encounter_type: Literal["outpatient", "inpatient", "emergency", "telehealth", "pharmacy_review", "medication_review", "other"]
    started_at: datetime
    ended_at: datetime | None = None
    clinician_id: UUID | None = None
    encounter_status: Literal["planned", "in_progress", "completed", "cancelled"] = "completed"
    reason: str | None = Field(default=None, max_length=2000)
    summary: str | None = Field(default=None, max_length=8000)

    @model_validator(mode="after")
    def validate_times(self) -> EncounterCreate:
        if self.ended_at and self.ended_at < self.started_at:
            raise ValueError("Encounter end time cannot precede start time")
        return self


class EncounterUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    encounter_status: Literal["planned", "in_progress", "completed", "cancelled"] | None = None
    ended_at: datetime | None = None
    reason: str | None = Field(default=None, max_length=2000)
    summary: str | None = Field(default=None, max_length=8000)


def _patient(db: Session, patient_id: str, context: AuthorizationContext, write: bool = False) -> PatientRow:
    bind_rls_context(db, context, "patient.update" if write else "patient.read")
    patient = require_patient_access(db, context, patient_id, "write" if write else "read")
    if write and patient.archived_at is not None:
        raise HTTPException(status_code=409, detail="Archived patient records are read-only; restore the patient first")
    return patient


def _validate_encounter(db: Session, patient_id: str, context: AuthorizationContext, encounter_id: UUID | None) -> str | None:
    if encounter_id is None:
        return None
    encounter = db.scalar(select(PatientEncounterRow.id).where(PatientEncounterRow.id == str(encounter_id), PatientEncounterRow.patient_id == patient_id, PatientEncounterRow.organization_id == str(context.organization_id)))
    if encounter is None:
        raise HTTPException(status_code=422, detail="Encounter must belong to this patient and organization")
    return str(encounter_id)


def _event(db: Session, context: AuthorizationContext, patient_id: str, action: str, target_type: str, target_id: str, details: dict[str, Any] | None = None) -> None:
    record_event(db, action=action, target_type=target_type, target_id=target_id,
        actor_id=str(context.user_id), organization_id=str(context.organization_id),
        patient_id=patient_id, details=details or {})


def _condition(row: PatientConditionRow) -> dict[str, Any]:
    return {"id": row.id, "name": row.condition_name, "code_system": row.code_system,
        "code": row.code, "clinical_status": row.clinical_status,
        "verification_status": row.verification_status, "source": row.source,
        "onset_at": row.onset_at.isoformat() if row.onset_at else None,
        "resolved_at": row.resolved_at.isoformat() if row.resolved_at else None, "encounter_id": row.encounter_id,
        "recorded_at": row.recorded_at.isoformat(), "recorded_by": row.recorded_by, "notes": row.notes, "encounter_id": row.encounter_id}


def _allergy(row: PatientAllergyRow) -> dict[str, Any]:
    return {"id": row.id, "substance": row.substance, "reaction": row.reaction,
        "severity": row.severity, "clinical_status": row.clinical_status,
        "verification_status": row.verification_status, "source": row.source,
        "onset_at": row.onset_at.isoformat() if row.onset_at else None,
        "recorded_at": row.recorded_at.isoformat(), "recorded_by": row.recorded_by, "notes": row.notes}


def _observation(row: ClinicalObservationRow) -> dict[str, Any]:
    return {"id": row.id, "observation_type": row.observation_type,
        "value_numeric": row.value_numeric, "value_text": row.value_text, "unit": row.unit,
        "observed_at": row.observed_at.isoformat(), "recorded_at": row.recorded_at.isoformat(),
        "source": row.source, "verification_status": row.verification_status,
        "interpretation": row.interpretation, "notes": row.notes, "recorded_by": row.recorded_by, "encounter_id": row.encounter_id}


def _encounter(row: PatientEncounterRow) -> dict[str, Any]:
    return {"id": row.id, "encounter_type": row.encounter_type,
        "started_at": row.started_at.isoformat(), "ended_at": row.ended_at.isoformat() if row.ended_at else None,
        "clinician_id": row.clinician_id, "encounter_status": row.encounter_status,
        "reason": row.reason, "summary": row.summary,
        "recorded_by": row.recorded_by, "recorded_at": row.recorded_at.isoformat()}


@router.get("/clinical-context")
def get_clinical_context(patient_id: str, context: AuthorizationContext = Depends(require_permission("patient.read")), db: Session = Depends(get_db)) -> dict[str, Any]:
    _patient(db, patient_id, context)
    conditions = db.scalars(select(PatientConditionRow).where(PatientConditionRow.patient_id == patient_id).order_by(PatientConditionRow.recorded_at.desc())).all()
    allergies = db.scalars(select(PatientAllergyRow).where(PatientAllergyRow.patient_id == patient_id).order_by(PatientAllergyRow.recorded_at.desc())).all()
    observations = db.scalars(select(ClinicalObservationRow).where(ClinicalObservationRow.patient_id == patient_id).order_by(ClinicalObservationRow.observed_at.desc()).limit(100)).all()
    patient = db.get(PatientRow, patient_id)
    return {"patient_id": patient_id, "allergy_knowledge_status": patient.allergy_status if patient else "unknown",
        "conditions": [_condition(x) for x in conditions], "allergies": [_allergy(x) for x in allergies],
        "observations": [_observation(x) for x in observations],
        "context_completeness": {"diagnoses_recorded": bool(conditions), "allergy_status_recorded": bool(patient and patient.allergy_status != "unknown"), "observations_recorded": bool(observations)}}


@router.post("/conditions", status_code=status.HTTP_201_CREATED)
def add_condition(patient_id: str, payload: ConditionCreate, context: AuthorizationContext = Depends(require_permission("patient.update")), db: Session = Depends(get_db)) -> dict[str, Any]:
    patient = _patient(db, patient_id, context, True)
    row = PatientConditionRow(organization_id=str(context.organization_id), patient_id=patient_id,
        condition_name=payload.name.strip(), code_system=payload.code_system, code=payload.code,
        clinical_status=payload.clinical_status, verification_status=payload.verification_status,
        source=payload.source, recorded_by=str(context.user_id), onset_at=payload.onset_at,
        resolved_at=payload.resolved_at, notes=payload.notes, encounter_id=_validate_encounter(db, patient_id, context, payload.encounter_id))
    db.add(row); db.flush()
    _event(db, context, patient_id, "create", "patient_condition", row.id, {"clinical_status": row.clinical_status, "verification_status": row.verification_status})
    trigger_reassessment_request(
        db,
        patient_id,
        trigger_type="condition_change",
        reason=f"Condition recorded: {row.condition_name} ({row.clinical_status})",
        context=context,
        trigger_ref_id=row.id,
        idempotency_key=f"cond_create:{row.id}",
        auto_commit=False,
        verify_access=False,
    )
    db.commit(); db.refresh(row)
    return _condition(row)


@router.patch("/conditions/{condition_id}")
def update_condition(patient_id: str, condition_id: str, payload: ConditionUpdate, context: AuthorizationContext = Depends(require_permission("patient.update")), db: Session = Depends(get_db)) -> dict[str, Any]:
    _patient(db, patient_id, context, True)
    row = db.scalar(select(PatientConditionRow).where(PatientConditionRow.id == condition_id, PatientConditionRow.patient_id == patient_id, PatientConditionRow.organization_id == str(context.organization_id)))
    if row is None: raise HTTPException(status_code=404, detail="Condition not found")
    changes = payload.model_dump(exclude_unset=True)
    if "name" in changes: row.condition_name = changes.pop("name").strip()
    for key, value in changes.items(): setattr(row, key, value)
    _event(db, context, patient_id, "update", "patient_condition", row.id, {"updated_fields": list(payload.model_fields_set)})
    trigger_reassessment_request(
        db,
        patient_id,
        trigger_type="condition_change",
        reason=f"Condition updated: {row.condition_name} ({row.clinical_status})",
        context=context,
        trigger_ref_id=row.id,
        idempotency_key=f"cond_update:{row.id}:{datetime.now(UTC).isoformat()}",
        auto_commit=False,
        verify_access=False,
    )
    db.commit(); db.refresh(row)
    return _condition(row)


@router.post("/allergies", status_code=status.HTTP_201_CREATED)
def add_allergy(patient_id: str, payload: AllergyCreate, context: AuthorizationContext = Depends(require_permission("patient.update")), db: Session = Depends(get_db)) -> dict[str, Any]:
    patient = _patient(db, patient_id, context, True)
    row = PatientAllergyRow(organization_id=str(context.organization_id), patient_id=patient_id,
        substance=payload.substance.strip(), reaction=payload.reaction, severity=payload.severity,
        clinical_status=payload.clinical_status, verification_status=payload.verification_status,
        source=payload.source, recorded_by=str(context.user_id), onset_at=payload.onset_at, notes=payload.notes, encounter_id=_validate_encounter(db, patient_id, context, payload.encounter_id))
    db.add(row); patient.allergy_status = "known_allergies"; db.flush()
    _event(db, context, patient_id, "create", "patient_allergy", row.id, {"severity": row.severity, "verification_status": row.verification_status})
    db.commit(); db.refresh(row)
    return _allergy(row)


@router.patch("/allergies/{allergy_id}")
def update_allergy(patient_id: str, allergy_id: str, payload: AllergyUpdate, context: AuthorizationContext = Depends(require_permission("patient.update")), db: Session = Depends(get_db)) -> dict[str, Any]:
    _patient(db, patient_id, context, True)
    row = db.scalar(select(PatientAllergyRow).where(PatientAllergyRow.id == allergy_id, PatientAllergyRow.patient_id == patient_id, PatientAllergyRow.organization_id == str(context.organization_id)))
    if row is None: raise HTTPException(status_code=404, detail="Allergy not found")
    for key, value in payload.model_dump(exclude_unset=True).items(): setattr(row, key, value)
    _event(db, context, patient_id, "update", "patient_allergy", row.id, {"updated_fields": list(payload.model_fields_set)})
    db.commit(); db.refresh(row)
    return _allergy(row)


@router.post("/observations", status_code=status.HTTP_201_CREATED)
def add_observation(patient_id: str, payload: ObservationCreate, context: AuthorizationContext = Depends(require_permission("patient.update")), db: Session = Depends(get_db)) -> dict[str, Any]:
    patient = _patient(db, patient_id, context, True)
    row = ClinicalObservationRow(organization_id=str(context.organization_id), patient_id=patient_id,
        observation_type=payload.observation_type, value_numeric=payload.value_numeric,
        value_text=payload.value_text, unit=payload.unit, observed_at=payload.observed_at,
        source=payload.source, recorded_by=str(context.user_id), verification_status=payload.verification_status,
        interpretation=payload.interpretation, notes=payload.notes, encounter_id=_validate_encounter(db, patient_id, context, payload.encounter_id))
    # Keep legacy assessment inputs synchronized with the latest explicitly supplied values.
    if payload.verification_status == "confirmed" and payload.value_numeric is not None:
        if payload.observation_type == "weight": patient.weight_kg = payload.value_numeric
        elif payload.observation_type == "egfr": patient.egfr = payload.value_numeric
    if payload.observation_type == "pregnancy_status" and payload.value_text is not None and payload.verification_status == "confirmed":
        pregnancy_value = payload.value_text.strip().lower()
        if pregnancy_value in {"pregnant", "positive", "yes", "true"}:
            patient.pregnant = True
            patient.pregnancy_status = "pregnant"
        elif pregnancy_value in {"not pregnant", "negative", "no", "false"}:
            patient.pregnant = False
            patient.pregnancy_status = "not_pregnant"
        elif pregnancy_value in {"not applicable", "n/a"}:
            patient.pregnant = False
            patient.pregnancy_status = "not_applicable"
        else:
            patient.pregnancy_status = "unknown"
    db.add(row); db.flush()
    _event(db, context, patient_id, "create", "clinical_observation", row.id, {"observation_type": row.observation_type, "verification_status": row.verification_status})
    trigger_reassessment_request(
        db,
        patient_id,
        trigger_type="observation_change",
        reason=f"Clinical observation recorded: {row.observation_type}",
        context=context,
        trigger_ref_id=row.id,
        idempotency_key=f"obs_create:{row.id}",
        auto_commit=False,
        verify_access=False,
    )
    db.commit(); db.refresh(row)
    return _observation(row)


@router.post("/encounters", status_code=status.HTTP_201_CREATED)
def create_encounter(patient_id: str, payload: EncounterCreate, context: AuthorizationContext = Depends(require_permission("patient.update")), db: Session = Depends(get_db)) -> dict[str, Any]:
    _patient(db, patient_id, context, True)
    if payload.clinician_id and str(payload.clinician_id) != str(context.user_id):
        # Assignment to another clinician requires that clinician to be an active member of this organization.
        from ..db.models import OrganizationMembershipRow
        member = db.scalar(select(OrganizationMembershipRow.id).where(OrganizationMembershipRow.user_id == str(payload.clinician_id), OrganizationMembershipRow.organization_id == str(context.organization_id), OrganizationMembershipRow.status == "active"))
        if member is None: raise HTTPException(status_code=422, detail="Encounter clinician must be an active organization member")
    row = PatientEncounterRow(organization_id=str(context.organization_id), patient_id=patient_id,
        encounter_type=payload.encounter_type, started_at=payload.started_at, ended_at=payload.ended_at,
        clinician_id=str(payload.clinician_id) if payload.clinician_id else str(context.user_id),
        encounter_status=payload.encounter_status, reason=payload.reason, summary=payload.summary,
        recorded_by=str(context.user_id))
    db.add(row); db.flush()
    _event(db, context, patient_id, "create", "patient_encounter", row.id, {"encounter_type": row.encounter_type, "encounter_status": row.encounter_status})
    db.commit(); db.refresh(row)
    return _encounter(row)


@router.patch("/encounters/{encounter_id}")
def update_encounter(patient_id: str, encounter_id: str, payload: EncounterUpdate, context: AuthorizationContext = Depends(require_permission("patient.update")), db: Session = Depends(get_db)) -> dict[str, Any]:
    _patient(db, patient_id, context, True)
    row = db.scalar(select(PatientEncounterRow).where(PatientEncounterRow.id == encounter_id, PatientEncounterRow.patient_id == patient_id, PatientEncounterRow.organization_id == str(context.organization_id)))
    if row is None: raise HTTPException(status_code=404, detail="Encounter not found")
    changes = payload.model_dump(exclude_unset=True)
    if changes.get("ended_at") and changes["ended_at"] < row.started_at: raise HTTPException(status_code=422, detail="Encounter end time cannot precede start time")
    for key, value in changes.items(): setattr(row, key, value)
    _event(db, context, patient_id, "update", "patient_encounter", row.id, {"updated_fields": list(payload.model_fields_set)})
    db.commit(); db.refresh(row)
    return _encounter(row)


@router.get("/encounters")
def list_encounters(patient_id: str, limit: int = Query(default=50, ge=1, le=100), context: AuthorizationContext = Depends(require_permission("patient.read")), db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    _patient(db, patient_id, context)
    rows = db.scalars(select(PatientEncounterRow).where(PatientEncounterRow.patient_id == patient_id, PatientEncounterRow.organization_id == str(context.organization_id)).order_by(PatientEncounterRow.started_at.desc()).limit(limit)).all()
    return [_encounter(row) for row in rows]


@router.get("/timeline")
def patient_timeline(patient_id: str, limit: int = Query(default=100, ge=1, le=250), context: AuthorizationContext = Depends(require_permission("patient.read")), db: Session = Depends(get_db)) -> dict[str, Any]:
    _patient(db, patient_id, context)
    events: list[dict[str, Any]] = []
    for enc in db.scalars(select(PatientEncounterRow).where(PatientEncounterRow.patient_id == patient_id).order_by(PatientEncounterRow.started_at.desc()).limit(limit)).all():
        events.append({"id": enc.id, "type": "encounter", "occurred_at": enc.started_at.isoformat(), "title": enc.encounter_type.replace("_", " ").title(), "description": enc.reason or enc.summary, "status": enc.encounter_status, "source": "clinical_record"})
    for cond in db.scalars(select(PatientConditionRow).where(PatientConditionRow.patient_id == patient_id).order_by(PatientConditionRow.recorded_at.desc()).limit(limit)).all():
        events.append({"id": cond.id, "type": "condition", "occurred_at": cond.recorded_at.isoformat(), "title": f"Condition recorded: {cond.condition_name}", "description": cond.notes, "status": cond.clinical_status, "verification_status": cond.verification_status, "source": cond.source})
    for obs in db.scalars(select(ClinicalObservationRow).where(ClinicalObservationRow.patient_id == patient_id).order_by(ClinicalObservationRow.observed_at.desc()).limit(limit)).all():
        value = obs.value_text if obs.value_text is not None else obs.value_numeric
        events.append({"id": obs.id, "type": "observation", "occurred_at": obs.observed_at.isoformat(), "recorded_at": obs.recorded_at.isoformat(), "title": obs.observation_type.replace("_", " ").title(), "description": f"{value} {obs.unit or ''}".strip(), "verification_status": obs.verification_status, "source": obs.source})
    for allergy in db.scalars(select(PatientAllergyRow).where(PatientAllergyRow.patient_id == patient_id).order_by(PatientAllergyRow.recorded_at.desc()).limit(limit)).all():
        events.append({"id": allergy.id, "type": "allergy", "occurred_at": allergy.recorded_at.isoformat(), "title": f"Allergy recorded: {allergy.substance}", "description": allergy.reaction, "status": allergy.clinical_status, "verification_status": allergy.verification_status, "source": allergy.source})
    for med in db.scalars(select(PatientMedicationRow).where(PatientMedicationRow.patient_id == patient_id).order_by(PatientMedicationRow.created_at.desc()).limit(limit)).all():
        events.append({"id": med.id, "type": "medication", "occurred_at": med.created_at.isoformat(), "title": f"Medication recorded: {med.original_name}", "description": med.dose, "status": med.status, "verification_status": "confirmed" if med.verified else "unconfirmed", "source": med.source})
    for asmt in db.scalars(select(AssessmentRow).where(AssessmentRow.patient_id == patient_id).order_by(AssessmentRow.created_at.desc()).limit(limit)).all():
        events.append({"id": asmt.id, "type": "assessment", "occurred_at": asmt.created_at.isoformat(), "title": "Medication safety assessment", "description": "Historical assessment result", "source": "safety_engine"})
    def _chronology_key(event: dict[str, Any]) -> datetime:
        value = datetime.fromisoformat(event["occurred_at"].replace("Z", "+00:00"))
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
    events.sort(key=_chronology_key, reverse=True)
    return {"patient_id": patient_id, "events": events[:limit], "total_returned": min(len(events), limit), "chronology": "occurred_at_desc"}
