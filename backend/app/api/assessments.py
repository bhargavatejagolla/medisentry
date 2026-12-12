from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..authorization.permissions import require_permission
from ..db.session import get_db
from ..domain.schemas import Patient
from ..engine.pipeline import run_assessment
from ..intelligence.groq_client import format_alert_prose
from ..services import assessment_service

router = APIRouter(prefix="/assessments", tags=["assessments"])


@router.post("/preview", dependencies=[Depends(require_permission("assessment.preview"))])
def assess_preview(patient: Patient) -> dict[str, Any]:
    return run_assessment(
        patient,
        assessment_service.get_reference(),
        prose_formatter=format_alert_prose,
    ).model_dump()


@router.post("/patients/{patient_id}", dependencies=[Depends(require_permission("assessment.run"))])
def run_patient_assessment(
    patient_id: str, db: Session = Depends(get_db)
) -> dict[str, Any]:
    assessment = assessment_service.run_and_persist_assessment(db, patient_id)
    if assessment is None:
        raise HTTPException(status_code=404, detail="Patient not found")
    return assessment


@router.get("/patients/{patient_id}/history", dependencies=[Depends(require_permission("assessment.read"))])
def patient_assessment_history(
    patient_id: str, db: Session = Depends(get_db)
) -> list[dict[str, Any]]:
    if assessment_service.get_patient(db, patient_id) is None:
        raise HTTPException(status_code=404, detail="Patient not found")
    return assessment_service.get_patient_history(db, patient_id)


@router.get("/{assessment_id}", dependencies=[Depends(require_permission("assessment.read"))])
def get_assessment(
    assessment_id: str, db: Session = Depends(get_db)
) -> dict[str, Any]:
    assessment = assessment_service.get_assessment(db, assessment_id)
    if assessment is None:
        raise HTTPException(status_code=404, detail="Assessment not found")
    return assessment
