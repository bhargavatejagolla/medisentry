from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..authorization.patient_access import require_patient_access
from ..authorization.permissions import AuthorizationContext, require_permission
from ..db.session import get_db
from ..domain.schemas import Patient
from ..engine.pipeline import run_assessment
from ..intelligence.groq_client import format_alert_prose
from ..services import assessment_service

router = APIRouter(prefix="/assessments", tags=["assessments"])


@router.post("/preview")
def assess_preview(
    patient: Patient,
    _context: AuthorizationContext = Depends(require_permission("assessment.preview")),
) -> dict[str, Any]:
    # Preview accepts a caller-supplied transient object and does not persist PHI.
    return run_assessment(patient, assessment_service.get_reference(),
                          prose_formatter=format_alert_prose).model_dump()


@router.post("/patients/{patient_id}")
def run_patient_assessment(
    patient_id: str,
    context: AuthorizationContext = Depends(require_permission("assessment.run")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    require_patient_access(db, context, patient_id, "write")
    assessment = assessment_service.run_and_persist_assessment(db, patient_id, context)
    if assessment is None:
        raise HTTPException(status_code=404, detail="Patient not found")
    return assessment


@router.get("/patients/{patient_id}/history")
def patient_assessment_history(
    patient_id: str,
    context: AuthorizationContext = Depends(require_permission("assessment.read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    require_patient_access(db, context, patient_id, "read")
    return assessment_service.get_patient_history(db, patient_id, context)


@router.get("/compare")
def compare_assessments(
    baseline_id: str = Query(..., min_length=1),
    current_id: str = Query(..., min_length=1),
    context: AuthorizationContext = Depends(require_permission("assessment.read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        diff = assessment_service.compare_assessments(db, baseline_id, current_id, context)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if diff is None:
        raise HTTPException(status_code=404, detail="One or both assessments not found")
    return diff


@router.get("/{assessment_id}")
def get_assessment(
    assessment_id: str,
    context: AuthorizationContext = Depends(require_permission("assessment.read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    assessment = assessment_service.get_assessment(db, assessment_id, context)
    if assessment is None:
        raise HTTPException(status_code=404, detail="Assessment not found")
    return assessment


@router.get("/{assessment_id}/findings")
def get_assessment_findings(
    assessment_id: str,
    context: AuthorizationContext = Depends(require_permission("assessment.read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    assessment = assessment_service.get_assessment(db, assessment_id, context)
    if assessment is None:
        raise HTTPException(status_code=404, detail="Assessment not found")
    return list(assessment["alerts"])


@router.get("/{assessment_id}/evidence")
def get_assessment_evidence(
    assessment_id: str,
    context: AuthorizationContext = Depends(require_permission("assessment.read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    evidence = assessment_service.get_assessment_evidence(db, assessment_id, context)
    if evidence is None:
        raise HTTPException(status_code=404, detail="Assessment not found")
    return evidence
