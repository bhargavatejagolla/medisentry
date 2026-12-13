from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from ..authorization.permissions import AuthorizationContext, bind_rls_context, require_permission
from ..db.session import get_db
from ..domain.schemas import PatientMedicationInput
from ..engine.normalizer import parse_medication_input
from ..engine.resolver import MedicationResolver
from ..medications.aliases import search_aliases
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
    include_catalogue_aliases: bool = True


class CompareProductsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product_id_a: str = Field(min_length=1, max_length=64)
    product_id_b: str = Field(min_length=1, max_length=64)


@router.get("/search")
def search_medications(
    q: str = Query(min_length=1, max_length=200),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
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
    resolved = MedicationResolver(get_reference()).resolve(
        PatientMedicationInput(original_name=body.medication_name),
        input_index=0,
    )
    alias_hits = (
        search_aliases(db, body.medication_name, include_unverified=False)
        if body.include_catalogue_aliases
        else None
    )
    return {
        "raw_input": body.medication_name,
        "parsed": {
            "normalized_name": parsed.normalized_name,
            "strength_text": parsed.strength_text,
            "dosage_form_tokens": list(parsed.dosage_form_tokens),
            "release_tokens": list(parsed.release_tokens),
        },
        "engine_resolution": resolved.model_dump(),
        "verified_catalogue_aliases": {
            "is_ambiguous": alias_hits.is_ambiguous if alias_hits else False,
            "candidates": [
                {
                    "alias_id": c.alias_id,
                    "alias_text": c.alias_text,
                    "target_type": c.target_type,
                    "target_id": c.target_id,
                    "source_name": c.source_name,
                }
                for c in (alias_hits.candidates if alias_hits else [])
            ],
        },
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
