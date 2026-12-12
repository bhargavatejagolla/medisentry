from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..authorization.permissions import require_permission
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


@router.get("", dependencies=[Depends(require_permission("patient.read"))])
def list_patients(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return assessment_service.list_patients(db)


@router.post("", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_permission("patient.create"))])
def create_patient(
    payload: PatientCreateRequest, db: Session = Depends(get_db)
) -> dict[str, Any]:
    return assessment_service.create_patient(db, payload.model_dump())


@router.get("/{patient_id}", dependencies=[Depends(require_permission("patient.read"))])
def get_patient(patient_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    patient = assessment_service.get_patient(db, patient_id)
    if patient is None:
        raise HTTPException(status_code=404, detail="Patient not found")
    return patient
