from __future__ import annotations

from datetime import date
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from ..authorization.patient_access import grant_patient_access, require_patient_access, revoke_patient_access
from ..authorization.permissions import AuthorizationContext, require_permission
from ..db.session import get_db
from ..domain.schemas import PatientMedicationInput
from ..services import assessment_service

router = APIRouter(prefix="/patients", tags=["patients"])


class PatientIdentifierInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: str = Field(default="local", min_length=1, max_length=64)
    value: str = Field(min_length=1, max_length=128)


class PatientCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    display_name: str = Field(min_length=1, max_length=255)
    preferred_name: str | None = Field(default=None, max_length=255)
    date_of_birth: date | None = None
    age: int | None = Field(default=None, ge=0, le=130)
    weight_kg: float | None = Field(default=None, gt=0, le=500)
    egfr: float | None = Field(default=None, ge=0, le=250)
    pregnant: bool = False
    pregnancy_status: Literal["unknown", "pregnant", "not_pregnant", "not_applicable"] = "unknown"
    diagnoses: list[str] = Field(default_factory=list, max_length=100)
    identifiers: list[PatientIdentifierInput] = Field(default_factory=list, max_length=10)
    medications: list[PatientMedicationInput] = Field(default_factory=list, max_length=100)
    allow_possible_duplicate: bool = False


class PatientUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    display_name: str | None = Field(default=None, min_length=1, max_length=255)
    preferred_name: str | None = Field(default=None, max_length=255)
    date_of_birth: date | None = None
    age: int | None = Field(default=None, ge=0, le=130)
    weight_kg: float | None = Field(default=None, gt=0, le=500)
    egfr: float | None = Field(default=None, ge=0, le=250)
    pregnant: bool | None = None
    pregnancy_status: Literal["unknown", "pregnant", "not_pregnant", "not_applicable"] | None = None
    allergy_status: Literal["unknown", "no_known_allergies", "known_allergies"] | None = None


class PatientArchiveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str | None = Field(default=None, max_length=1000)


class PatientAccessRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_id: UUID
    access_level: str = "read"
    reason: str | None = None


@router.get("")
def list_patients(
    q: str | None = Query(default=None, max_length=120),
    record_status: Literal["active", "archived", "all"] = Query(default="active", alias="status"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    context: AuthorizationContext = Depends(require_permission("patient.read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    return assessment_service.list_patients(db, context, q=q, record_status=record_status, limit=limit, offset=offset)


@router.post("", status_code=status.HTTP_201_CREATED)
def create_patient(
    payload: PatientCreateRequest,
    context: AuthorizationContext = Depends(require_permission("patient.create")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return assessment_service.create_patient(
        db, payload.model_dump(), context
    )


@router.get("/{patient_id}")
def get_patient(
    patient_id: str,
    context: AuthorizationContext = Depends(require_permission("patient.read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    patient = assessment_service.get_patient_profile(db, patient_id, context)
    if patient is None:
        raise HTTPException(status_code=404, detail="Patient not found")
    return patient


@router.patch("/{patient_id}")
def update_patient(
    patient_id: str,
    payload: PatientUpdateRequest,
    context: AuthorizationContext = Depends(require_permission("patient.update")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    patient = assessment_service.update_patient(db, patient_id, payload.model_dump(exclude_unset=True), context)
    if patient is None:
        raise HTTPException(status_code=404, detail="Patient not found")
    return patient


@router.post("/{patient_id}/archive")
def archive_patient(
    patient_id: str,
    payload: PatientArchiveRequest,
    context: AuthorizationContext = Depends(require_permission("patient.update")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    patient = assessment_service.archive_patient(db, patient_id, context, payload.reason)
    if patient is None:
        raise HTTPException(status_code=404, detail="Patient not found")
    return patient


@router.post("/{patient_id}/restore")
def restore_patient(
    patient_id: str,
    context: AuthorizationContext = Depends(require_permission("patient.update")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    patient = assessment_service.restore_patient(db, patient_id, context)
    if patient is None:
        raise HTTPException(status_code=404, detail="Patient not found")
    return patient


@router.post("/{patient_id}/access", status_code=status.HTTP_201_CREATED)
def add_patient_access(
    patient_id: str, payload: PatientAccessRequest,
    context: AuthorizationContext = Depends(require_permission("patient.update")),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    grant = grant_patient_access(
        db, context, patient_id, payload.user_id, payload.access_level, payload.reason
    )
    return {"id": grant.id, "patient_id": grant.patient_id,
            "user_id": grant.user_id, "access_level": grant.access_level,
            "status": "revoked" if grant.revoked_at is not None else "active"}


@router.delete("/{patient_id}/access/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_patient_access(
    patient_id: str, user_id: UUID,
    context: AuthorizationContext = Depends(require_permission("patient.update")),
    db: Session = Depends(get_db),
) -> None:
    revoke_patient_access(db, context, patient_id, user_id)
