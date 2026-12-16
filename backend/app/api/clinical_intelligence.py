from __future__ import annotations

from dataclasses import asdict
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..authorization.patient_access import patient_access_exists
from ..authorization.permissions import AuthorizationContext, bind_rls_context, require_permission
from ..clinical.context import (
    ClinicalPatientContext,
    ContextDataQuality,
    ContextDemographics,
    ContextMedicationSummary,
    build_clinical_patient_context,
)
from ..clinical.contracts import ExpandedMedication
from ..clinical.duplicates import evaluate_duplicate_therapies
from ..clinical.renal import evaluate_renal_dose_safety
from ..clinical.evidence import (
    ClinicalEvidenceError,
    approve_evidence_record,
    get_evidence_detail,
    get_rule_evidence,
    list_clinical_sources,
    list_evidence_records,
    retire_evidence_record,
    seed_default_clinical_evidence_and_interactions,
)
from ..clinical.interactions import evaluate_ingredient_interactions, expand_patient_medications
from ..db.models.medication import PatientMedicationRow
from ..db.models.patient import PatientRow
from ..db.session import get_db

router = APIRouter(prefix="/clinical", tags=["clinical-intelligence"])


class MedicationEntryInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=255)
    ingredients: list[str] = Field(default_factory=list)


class EvaluateInteractionsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    medications: list[MedicationEntryInput] = Field(min_length=1, max_length=50)
    catalogue_version_id: str | None = Field(default=None, max_length=64)


class EvaluateRenalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    medications: list[MedicationEntryInput] = Field(min_length=1, max_length=50)
    catalogue_version_id: str | None = Field(default=None, max_length=64)
    egfr: float | None = Field(default=None, ge=0.0, le=250.0)
    egfr_is_stale: bool = False
    age: int | None = Field(default=None, ge=0, le=130)


@router.get("/sources")
def get_sources(
    context: AuthorizationContext = Depends(require_permission("patient.read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    bind_rls_context(db, context, "patient.read")
    return [asdict(s) for s in list_clinical_sources(db)]


@router.get("/evidence")
def get_evidence_list(
    review_status: str | None = Query(default=None),
    q: str | None = Query(default=None, max_length=200),
    limit: int = Query(default=50, ge=1, le=200),
    context: AuthorizationContext = Depends(require_permission("patient.read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    bind_rls_context(db, context, "patient.read")
    return [asdict(e) for e in list_evidence_records(db, review_status=review_status, query=q, limit=limit)]


@router.post("/demo-seed")
def seed_demo_fixtures(
    context: AuthorizationContext = Depends(require_permission("organization.manage")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Explicitly seed draft demonstration clinical sources/evidence/rules (never auto-approved)."""
    bind_rls_context(db, context, "organization.manage")
    seed_default_clinical_evidence_and_interactions(db, auto_approve=False)
    db.commit()
    return {"status": "seeded_draft", "auto_approved": False}


@router.get("/evidence/{evidence_id}")
def get_evidence(
    evidence_id: str,
    context: AuthorizationContext = Depends(require_permission("patient.read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    bind_rls_context(db, context, "patient.read")
    item = get_evidence_detail(db, evidence_id)
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence record not found.")
    return asdict(item)


@router.post("/evidence/{evidence_id}/approve")
def approve_evidence(
    evidence_id: str,
    context: AuthorizationContext = Depends(require_permission("patient.write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    bind_rls_context(db, context, "patient.write")
    try:
        item = approve_evidence_record(
            db,
            evidence_id,
            reviewed_by=str(context.user_id),
            organization_id=str(context.organization_id),
        )
        db.commit()
    except ClinicalEvidenceError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return asdict(item)


@router.post("/evidence/{evidence_id}/retire")
def retire_evidence(
    evidence_id: str,
    context: AuthorizationContext = Depends(require_permission("organization.manage")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    bind_rls_context(db, context, "organization.manage")
    try:
        item = retire_evidence_record(
            db,
            evidence_id,
            reviewed_by=str(context.user_id),
            organization_id=str(context.organization_id),
        )
        db.commit()
    except ClinicalEvidenceError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return asdict(item)


@router.get("/rules/{rule_id}/evidence")
def get_evidence_for_rule(
    rule_id: str,
    context: AuthorizationContext = Depends(require_permission("patient.read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    bind_rls_context(db, context, "patient.read")
    return [asdict(e) for e in get_rule_evidence(db, rule_id)]


@router.post("/interactions/evaluate")
def evaluate_interactions(
    body: EvaluateInteractionsRequest,
    context: AuthorizationContext = Depends(require_permission("patient.read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    bind_rls_context(db, context, "patient.read")

    explicit_expanded: list[ExpandedMedication] = []
    to_resolve: list[tuple[int, PatientMedicationRow]] = []
    for idx, item in enumerate(body.medications):
        if item.ingredients:
            explicit_expanded.append(
                ExpandedMedication(
                    entry_index=idx,
                    patient_medication_id=None,
                    original_name=item.name,
                    status="active",
                    concept_id=None,
                    product_id=None,
                    ingredients=tuple(" ".join(i.strip().lower().split()) for i in item.ingredients if i.strip()),
                    identity_confidence=0.0,
                    is_unresolved=False,
                    is_ambiguous=True,
                    resolution_method="user_supplied_unverified",
                )
            )
        else:
            to_resolve.append(
                (
                    idx,
                    PatientMedicationRow(original_name=item.name, status="active"),
                )
            )

    if to_resolve:
        resolved_rows = expand_patient_medications(
            db,
            [r for _, r in to_resolve],
            catalogue_version_id=body.catalogue_version_id,
        )
        for (orig_idx, _), exp in zip(to_resolve, resolved_rows, strict=True):
            explicit_expanded.append(
                ExpandedMedication(
                    entry_index=orig_idx,
                    patient_medication_id=exp.patient_medication_id,
                    original_name=exp.original_name,
                    status=exp.status,
                    concept_id=exp.concept_id,
                    product_id=exp.product_id,
                    ingredients=exp.ingredients,
                    identity_confidence=exp.identity_confidence,
                    is_unresolved=exp.is_unresolved,
                    is_ambiguous=exp.is_ambiguous,
                    resolution_method=exp.resolution_method,
                )
            )

    explicit_expanded.sort(key=lambda e: e.entry_index)
    findings = evaluate_ingredient_interactions(db, explicit_expanded)
    return {
        "expanded_medications": [asdict(e) for e in explicit_expanded],
        "findings": [asdict(f) for f in findings],
        "disclaimer": (
            "No interaction findings means no supported interaction was detected in the evaluated ingredients; "
            "it does not establish that the medication list is safe. Clinician decides."
        ),
    }


@router.post("/duplicates/evaluate")
def evaluate_duplicates(
    body: EvaluateInteractionsRequest,
    context: AuthorizationContext = Depends(require_permission("patient.read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    bind_rls_context(db, context, "patient.read")

    explicit_expanded: list[ExpandedMedication] = []
    to_resolve: list[tuple[int, PatientMedicationRow]] = []
    for idx, item in enumerate(body.medications):
        if item.ingredients:
            explicit_expanded.append(
                ExpandedMedication(
                    entry_index=idx,
                    patient_medication_id=None,
                    original_name=item.name,
                    status="active",
                    concept_id=None,
                    product_id=None,
                    ingredients=tuple(" ".join(i.strip().lower().split()) for i in item.ingredients if i.strip()),
                    identity_confidence=0.0,
                    is_unresolved=False,
                    is_ambiguous=True,
                    resolution_method="user_supplied_unverified",
                )
            )
        else:
            to_resolve.append(
                (
                    idx,
                    PatientMedicationRow(original_name=item.name, status="active"),
                )
            )

    if to_resolve:
        resolved_rows = expand_patient_medications(
            db,
            [r for _, r in to_resolve],
            catalogue_version_id=body.catalogue_version_id,
        )
        for (orig_idx, _), exp in zip(to_resolve, resolved_rows, strict=True):
            explicit_expanded.append(
                ExpandedMedication(
                    entry_index=orig_idx,
                    patient_medication_id=exp.patient_medication_id,
                    original_name=exp.original_name,
                    status=exp.status,
                    concept_id=exp.concept_id,
                    product_id=exp.product_id,
                    ingredients=exp.ingredients,
                    identity_confidence=exp.identity_confidence,
                    is_unresolved=exp.is_unresolved,
                    is_ambiguous=exp.is_ambiguous,
                    resolution_method=exp.resolution_method,
                )
            )

    explicit_expanded.sort(key=lambda e: e.entry_index)
    findings = evaluate_duplicate_therapies(db, explicit_expanded)
    return {
        "expanded_medications": [asdict(e) for e in explicit_expanded],
        "findings": [asdict(f) for f in findings],
        "disclaimer": (
            "No duplicate therapy findings means no supported duplication was detected in the evaluated entries; "
            "same-class therapy may still be clinically intentional. Clinician decides."
        ),
    }


@router.get("/patients/{patient_id}/context")
def get_patient_clinical_context(
    patient_id: str,
    context: AuthorizationContext = Depends(require_permission("patient.read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    bind_rls_context(db, context, "patient.read")
    patient = db.scalar(
        select(PatientRow)
        .options(
            selectinload(PatientRow.conditions),
            selectinload(PatientRow.allergies),
            selectinload(PatientRow.observations),
            selectinload(PatientRow.medications),
        )
        .where(
            PatientRow.id == patient_id,
            PatientRow.organization_id == str(context.organization_id),
            patient_access_exists(context, PatientRow.id, "read"),
        )
    )
    if patient is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found.")
    return build_clinical_patient_context(db, patient).to_dict()


@router.post("/renal/evaluate")
def evaluate_renal_safety(
    body: EvaluateRenalRequest,
    context: AuthorizationContext = Depends(require_permission("patient.read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    bind_rls_context(db, context, "patient.read")

    explicit_expanded: list[ExpandedMedication] = []
    to_resolve: list[tuple[int, PatientMedicationRow]] = []
    for idx, item in enumerate(body.medications):
        if item.ingredients:
            explicit_expanded.append(
                ExpandedMedication(
                    entry_index=idx,
                    patient_medication_id=None,
                    original_name=item.name,
                    status="active",
                    concept_id=None,
                    product_id=None,
                    ingredients=tuple(" ".join(i.strip().lower().split()) for i in item.ingredients if i.strip()),
                    identity_confidence=0.0,
                    is_unresolved=False,
                    is_ambiguous=True,
                    resolution_method="user_supplied_unverified",
                )
            )
        else:
            to_resolve.append((idx, PatientMedicationRow(original_name=item.name, status="active")))

    if to_resolve:
        resolved_rows = expand_patient_medications(
            db,
            [r for _, r in to_resolve],
            catalogue_version_id=body.catalogue_version_id,
        )
        for (orig_idx, _), exp in zip(to_resolve, resolved_rows, strict=True):
            explicit_expanded.append(
                ExpandedMedication(
                    entry_index=orig_idx,
                    patient_medication_id=exp.patient_medication_id,
                    original_name=exp.original_name,
                    status=exp.status,
                    concept_id=exp.concept_id,
                    product_id=exp.product_id,
                    ingredients=exp.ingredients,
                    identity_confidence=exp.identity_confidence,
                    is_unresolved=exp.is_unresolved,
                    is_ambiguous=exp.is_ambiguous,
                    resolution_method=exp.resolution_method,
                )
            )

    explicit_expanded.sort(key=lambda e: e.entry_index)
    stale = ("egfr marked stale by caller",) if body.egfr_is_stale else ()
    missing = ("egfr",) if body.egfr is None else ()
    ctx = ClinicalPatientContext(
        demographics=ContextDemographics(
            patient_id="ad-hoc",
            age=body.age,
            weight_kg=None,
            egfr=body.egfr,
            pregnant=False,
            pregnancy_status="unknown",
        ),
        allergy_status="unknown",
        active_allergies=(),
        inactive_or_unconfirmed_allergies=(),
        active_diagnoses=(),
        unconfirmed_diagnoses=(),
        inactive_or_resolved_diagnoses=(),
        observations=(),
        medications=ContextMedicationSummary(len(explicit_expanded), 0, 0, 0, 0),
        data_quality=ContextDataQuality(missing_context=missing, stale_observations=stale),
        context_built_at="",
    )
    findings = evaluate_renal_dose_safety(ctx, explicit_expanded)
    return {
        "expanded_medications": [asdict(e) for e in explicit_expanded],
        "findings": [asdict(f) for f in findings],
        "disclaimer": (
            "No renal findings means no supported renal rule matched the provided eGFR and resolved ingredients; "
            "verify current creatinine/CrCl clinically. Clinician decides."
        ),
    }
