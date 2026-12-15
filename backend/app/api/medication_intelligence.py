from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from ..authorization.permissions import AuthorizationContext, require_permission
from ..db.session import get_db
from ..intelligence.evidence import EvidenceRegistry
from ..medications.burden import analyze_patient_medication_burden
from ..medications.entities import detect_identity_conflicts, extract_medication_entity
from ..medications.feedback import FeedbackIntelligenceStore
from ..medications.governance_registry import ModelGovernanceRegistry
from ..medications.graph import MedicationKnowledgeGraphStore
from ..medications.orchestrator import analyze_medication_intelligence

router = APIRouter(tags=["medication intelligence phase 9"])
_evidence_registry = EvidenceRegistry()
_feedback_store = FeedbackIntelligenceStore()
_model_registry = ModelGovernanceRegistry()


class EntityExtractRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    raw_text: str = Field(min_length=1, max_length=500)
    known_ingredients: list[str] | None = None


class EntityCompareRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    left_text: str = Field(min_length=1, max_length=500)
    right_text: str = Field(min_length=1, max_length=500)
    left_ingredients: list[str] | None = None
    right_ingredients: list[str] | None = None


class IntelligenceAnalyzeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    raw_text: str = Field(min_length=1, max_length=500)
    patient_id: str | None = None
    known_ingredients: list[str] | None = None


@router.post("/medications/intelligence/entities/extract")
def post_extract_entity(
    payload: EntityExtractRequest,
    _context: AuthorizationContext = Depends(require_permission("patient.read")),
) -> dict[str, Any]:
    identity, abbrs, missing = extract_medication_entity(
        payload.raw_text, known_ingredients=payload.known_ingredients
    )
    return {
        "identity": identity.model_dump(),
        "abbreviations": [
            {
                "original_value": a.original_value,
                "normalized_value": a.normalized_value,
                "category": a.category,
                "rule_version": a.rule_version,
                "ambiguous": a.ambiguous,
                "confidence": a.confidence,
                "note": a.note,
            }
            for a in abbrs
        ],
        "missing_attributes": missing,
    }


@router.post("/medications/intelligence/entities/compare")
def post_compare_entities(
    payload: EntityCompareRequest,
    _context: AuthorizationContext = Depends(require_permission("patient.read")),
) -> dict[str, Any]:
    left, _, _ = extract_medication_entity(payload.left_text, known_ingredients=payload.left_ingredients)
    right, _, _ = extract_medication_entity(payload.right_text, known_ingredients=payload.right_ingredients)
    conflicts = detect_identity_conflicts(left, right)
    return {
        "left": left.model_dump(),
        "right": right.model_dump(),
        "conflicts": [c.model_dump() for c in conflicts],
    }


@router.get("/medications/intelligence/graph/query")
def get_graph_query(
    q: str = Query(min_length=1, max_length=120),
    _context: AuthorizationContext = Depends(require_permission("patient.read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    store = MedicationKnowledgeGraphStore()
    snap = store.build_from_catalogue(db)
    edges = store.query_by_term(q)
    return {
        "graph_version": snap.graph_version,
        "node_count": len(snap.nodes),
        "edge_count": len(snap.edges),
        "matches": [e.model_dump() for e in edges],
    }


@router.post("/medications/intelligence/analyze")
def post_analyze_intelligence(
    payload: IntelligenceAnalyzeRequest,
    context: AuthorizationContext = Depends(require_permission("patient.read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return analyze_medication_intelligence(
        db,
        context,
        payload.raw_text,
        patient_id=payload.patient_id,
        known_ingredients=payload.known_ingredients,
    ).model_dump()


@router.get("/patients/{patient_id}/burden")
def get_patient_medication_burden(
    patient_id: str,
    context: AuthorizationContext = Depends(require_permission("patient.read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    store = MedicationKnowledgeGraphStore()
    store.build_from_catalogue(db)
    return analyze_patient_medication_burden(db, context, patient_id, graph_store=store)


@router.get("/medications/intelligence/evidence/search")
def get_evidence_search(
    q: str = Query(min_length=1, max_length=120),
    jurisdiction: str | None = Query(default=None),
    _context: AuthorizationContext = Depends(require_permission("patient.read")),
) -> dict[str, Any]:
    chunks = _evidence_registry.retrieve(q, jurisdiction=jurisdiction)
    return {"query": q, "count": len(chunks), "passages": [c.model_dump() for c in chunks]}


@router.get("/medications/intelligence/feedback")
def get_feedback_events(
    _context: AuthorizationContext = Depends(require_permission("audit.read")),
) -> list[dict[str, Any]]:
    return [e.model_dump() for e in _feedback_store.list_events()]


@router.get("/medications/intelligence/models")
def get_model_governance_summary(
    _context: AuthorizationContext = Depends(require_permission("audit.read")),
) -> dict[str, Any]:
    return _model_registry.get_monitoring_summary()
