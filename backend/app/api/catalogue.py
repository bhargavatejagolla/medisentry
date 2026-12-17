from __future__ import annotations

from dataclasses import asdict
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..authorization.patient_access import require_patient_access
from ..authorization.permissions import (
    AuthorizationContext,
    bind_rls_context,
    require_any_permission,
    require_permission,
)
from ..db.models.medication import MedicationAliasSuggestionRow
from ..db.session import get_db
from ..domain.schemas import PatientMedicationInput
from ..engine.normalizer import parse_medication_input
from ..engine.resolver import MedicationResolver
from ..medications.aliases import approve_alias_suggestion, reject_alias_suggestion
from ..medications.governance import (
    CatalogueGovernanceError,
    list_catalogue_versions,
    publish_catalogue_version,
)
from ..medications.identity_review import (
    IdentityReviewError,
    list_identity_reviews,
    submit_identity_review,
)
from ..medications.resolver import ResolverInput, resolve_medication_against_catalogue
from ..medications.search import (
    compare_two_products,
    get_medication_candidates,
    get_medication_classifications,
    get_medication_detail,
    get_medication_ingredients,
    search_medication_catalogue,
)
from ..services.assessment_service import get_reference

router = APIRouter(prefix="/medications", tags=["medication-intelligence"])


class ResolveMedicationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    medication_name: str = Field(min_length=1, max_length=255)
    catalogue_version_id: str | None = Field(default=None, max_length=64)
    include_unverified_aliases: bool = False
    max_candidates: int = Field(default=5, ge=1, le=20)


class CompareProductsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product_id_a: str = Field(min_length=1, max_length=64)
    product_id_b: str = Field(min_length=1, max_length=64)


class RejectAliasSuggestionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rejection_reason: str = Field(min_length=2, max_length=500)


class IdentityReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    raw_input: str = Field(min_length=1, max_length=255)
    decision: str = Field(pattern="^(confirmed|rejected|needs_review)$")
    target_type: str | None = Field(default=None, pattern="^(product|concept|ingredient)$")
    target_id: str | None = Field(default=None, max_length=64)
    catalogue_version_id: str | None = Field(default=None, max_length=64)
    patient_id: str | None = Field(default=None, max_length=64)
    patient_medication_id: str | None = Field(default=None, max_length=64)
    resolver_outcome: str | None = Field(default=None, max_length=32)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    reason: str | None = Field(default=None, max_length=1000)


@router.get("/reviews")
def get_identity_reviews(
    patient_id: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    context: AuthorizationContext = Depends(require_permission("patient.read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    bind_rls_context(db, context, "patient.read")
    if patient_id is not None:
        require_patient_access(db, context, patient_id, "read")
    return list_identity_reviews(
        db,
        organization_id=str(context.organization_id),
        patient_id=patient_id,
        limit=limit,
    )


@router.post("/reviews", status_code=status.HTTP_201_CREATED)
def create_identity_review(
    body: IdentityReviewRequest,
    context: AuthorizationContext = Depends(
        require_any_permission("medication.identity.resolve", "prescription.review")
    ),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    perm = (
        "medication.identity.resolve"
        if "medication.identity.resolve" in context.permissions
        else "prescription.review"
    )
    bind_rls_context(db, context, perm)
    if body.patient_id is not None:
        require_patient_access(db, context, body.patient_id, "write")
    try:
        review = submit_identity_review(
            db,
            organization_id=str(context.organization_id),
            reviewed_by=str(context.user_id),
            raw_input=body.raw_input,
            decision=body.decision,
            target_type=body.target_type,
            target_id=body.target_id,
            catalogue_version_id=body.catalogue_version_id,
            patient_id=body.patient_id,
            patient_medication_id=body.patient_medication_id,
            resolver_outcome=body.resolver_outcome,
            confidence=body.confidence,
            reason=body.reason,
        )
        db.commit()
    except IdentityReviewError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return {
        "id": review.id,
        "decision": review.decision,
        "target_type": review.target_type,
        "target_id": review.target_id,
        "patient_id": review.patient_id,
        "patient_medication_id": review.patient_medication_id,
        "catalogue_version_id": review.catalogue_version_id,
        "reviewed_by": review.reviewed_by,
        "reviewed_at": review.reviewed_at.isoformat(),
    }


@router.get("/governance/versions")
def get_catalogue_versions(
    context: AuthorizationContext = Depends(require_permission("patient.read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    bind_rls_context(db, context, "patient.read")
    return list_catalogue_versions(db)


@router.post("/governance/versions/{version_id}/publish")
def publish_version(
    version_id: str,
    context: AuthorizationContext = Depends(require_permission("governance.manage")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    bind_rls_context(db, context, "governance.manage")
    try:
        ver = publish_catalogue_version(db, version_id, reviewed_by=str(context.user_id))
        db.commit()
    except CatalogueGovernanceError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return {
        "id": ver.id,
        "version_tag": ver.version_tag,
        "status": ver.status,
        "is_active": ver.is_active,
        "published_at": ver.published_at.isoformat() if ver.published_at else None,
    }


@router.get("/aliases/suggestions")
def list_alias_suggestions(
    review_status: str = Query(default="pending"),
    limit: int = Query(default=50, ge=1, le=200),
    context: AuthorizationContext = Depends(require_permission("patient.read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    bind_rls_context(db, context, "patient.read")
    rows = list(
        db.scalars(
            select(MedicationAliasSuggestionRow)
            .where(MedicationAliasSuggestionRow.review_status == review_status)
            .limit(limit)
        ).all()
    )
    return [
        {
            "id": r.id,
            "proposed_alias": r.proposed_alias,
            "normalized_alias": r.normalized_alias,
            "alias_type": r.alias_type,
            "target_type": r.target_type,
            "target_id": r.target_id,
            "suggestion_method": r.suggestion_method,
            "confidence": r.confidence,
            "review_status": r.review_status,
        }
        for r in rows
    ]


@router.post("/aliases/suggestions/{suggestion_id}/approve")
def approve_suggestion(
    suggestion_id: str,
    catalogue_version_id: str | None = Query(default=None),
    context: AuthorizationContext = Depends(require_permission("medication.identity.resolve")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    bind_rls_context(db, context, "medication.identity.resolve")
    alias = approve_alias_suggestion(
        db,
        suggestion_id,
        reviewed_by=str(context.user_id),
        catalogue_version_id=catalogue_version_id,
    )
    db.commit()
    return {
        "alias_id": alias.id,
        "alias_text": alias.alias_text,
        "verification_status": alias.verification_status,
        "approval_status": alias.approval_status,
    }


@router.post("/aliases/suggestions/{suggestion_id}/reject")
def reject_suggestion(
    suggestion_id: str,
    body: RejectAliasSuggestionRequest,
    context: AuthorizationContext = Depends(require_permission("medication.identity.resolve")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    bind_rls_context(db, context, "medication.identity.resolve")
    row = reject_alias_suggestion(
        db,
        suggestion_id,
        reviewed_by=str(context.user_id),
        rejection_reason=body.rejection_reason,
    )
    db.commit()
    return {"id": row.id, "review_status": row.review_status, "rejection_reason": row.rejection_reason}


@router.get("/search")
def search_medications(
    q: str = Query(min_length=1, max_length=200),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    catalogue_version_id: str | None = Query(default=None),
    include_live_lookup: bool = Query(default=False),
    context: AuthorizationContext = Depends(require_permission("patient.read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    bind_rls_context(db, context, "patient.read")
    return search_medication_catalogue(
        db,
        q,
        limit=limit,
        offset=offset,
        catalogue_version_id=catalogue_version_id,
        include_live_lookup=include_live_lookup,
    )


@router.post("/resolve")
def resolve_medication_name(
    body: ResolveMedicationRequest,
    context: AuthorizationContext = Depends(require_permission("patient.read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    bind_rls_context(db, context, "patient.read")
    parsed = parse_medication_input(body.medication_name)
    catalogue_res = resolve_medication_against_catalogue(
        db,
        ResolverInput(
            raw_text=body.medication_name,
            catalogue_version_id=body.catalogue_version_id,
            max_candidates=body.max_candidates,
            include_unverified_aliases=body.include_unverified_aliases,
        ),
    )
    legacy_resolved = MedicationResolver(get_reference()).resolve(
        PatientMedicationInput(original_name=body.medication_name),
        input_index=0,
    )
    return {
        "raw_input": body.medication_name,
        "parsed": {
            "normalized_name": parsed.normalized_name,
            "strength_text": parsed.strength_text,
            "dosage_form_tokens": list(parsed.dosage_form_tokens),
            "release_tokens": list(parsed.release_tokens),
        },
        "catalogue_resolution": asdict(catalogue_res),
        "engine_resolution": legacy_resolved.model_dump(),
    }


@router.post("/compare")
def compare_medication_products(
    body: CompareProductsRequest,
    context: AuthorizationContext = Depends(require_permission("patient.read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    bind_rls_context(db, context, "patient.read")
    res = compare_two_products(db, body.product_id_a, body.product_id_b)
    if res is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="One or both products not found.")
    return {
        "product_id_a": body.product_id_a,
        "product_id_b": body.product_id_b,
        "outcome": res.outcome,
        "therapeutically_interchangeable": res.therapeutically_interchangeable,
        "differences": res.differences,
        "missing_attributes": res.missing_attributes,
    }


@router.get("/{product_id}")
def get_medication(
    product_id: str,
    context: AuthorizationContext = Depends(require_permission("patient.read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    bind_rls_context(db, context, "patient.read")
    detail = get_medication_detail(db, product_id)
    if detail is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Medication product not found.")
    return detail


@router.get("/{product_id}/ingredients")
def get_ingredients(
    product_id: str,
    context: AuthorizationContext = Depends(require_permission("patient.read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    bind_rls_context(db, context, "patient.read")
    data = get_medication_ingredients(db, product_id)
    if data is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Medication product not found.")
    return data


@router.get("/{product_id}/candidates")
def get_candidates(
    product_id: str,
    context: AuthorizationContext = Depends(require_permission("patient.read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    bind_rls_context(db, context, "patient.read")
    data = get_medication_candidates(db, product_id)
    if data is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Medication product not found.")
    return data


@router.get("/{product_id}/classifications")
def get_classifications(
    product_id: str,
    context: AuthorizationContext = Depends(require_permission("patient.read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    bind_rls_context(db, context, "patient.read")
    data = get_medication_classifications(db, product_id)
    if data is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Medication product not found.")
    return data
