from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from ..authorization.patient_access import grant_patient_access, require_patient_access, revoke_patient_access
from ..authorization.permissions import AuthorizationContext, require_permission
from ..db.session import get_db
from ..domain.schemas import PatientMedicationInput
from ..services import assessment_service

router = APIRouter(prefix="/patients", tags=["patients"])


class PatientCreateRequest(BaseModel):
    age: int | None = None
    weight_kg: float | None = None
    egfr: float | None = None
    pregnant: bool = False
    diagnoses: list[str] = Field(default_factory=list)
    medications: list[PatientMedicationInput] = Field(default_factory=list)


class PatientAccessRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_id: UUID
    access_level: str = "read"
    reason: str | None = None


@router.get("")
def list_patients(
    context: AuthorizationContext = Depends(require_permission("patient.read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    return assessment_service.list_patients(db, context)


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
    patient = assessment_service.get_patient(db, patient_id, context)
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
