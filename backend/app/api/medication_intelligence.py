from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from ..authorization.permissions import (
    AuthorizationContext,
    bind_rls_context,
    require_any_permission,
    require_permission,
)
from ..db.session import get_db
from ..intelligence.evidence import EvidenceRegistry, SourceStatus
from ..medications.burden import analyze_patient_medication_burden
from ..medications.entities import detect_identity_conflicts, extract_medication_entity
from ..medications.feedback import (
    FeedbackDecision,
    FeedbackIntelligenceStore,
    FeedbackTaskType,
)
from ..medications.governance_registry import ModelGovernanceRegistry
from ..medications.graph import MedicationKnowledgeGraphStore
from ..medications.orchestrator import analyze_medication_intelligence

router = APIRouter(tags=["medication intelligence phase 9"])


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
    jurisdiction: str | None = None
    applicable_population: str | None = None


class EvidenceRegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_id: str = Field(min_length=1, max_length=128)
    source_name: str = Field(min_length=1, max_length=255)
    publisher: str = Field(min_length=1, max_length=255)
    source_type: str = Field(min_length=1, max_length=64)
    version: str = Field(min_length=1, max_length=64)
    raw_text: str = Field(min_length=1, max_length=20000)
    licence: str = Field(default="Public Reference", min_length=1, max_length=128)
    jurisdiction: str = Field(default="India", min_length=2, max_length=64)
    applicable_population: str = Field(default="general", min_length=2, max_length=64)
    publication_date: str | None = None
    effective_from: str | None = None
    effective_until: str | None = None
    redistribution_allowed: bool = False
    training_allowed: bool = False
    medication_terms: list[str] = Field(default_factory=list)


class EvidenceReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: str | None = None
    status: SourceStatus
    reason: str = Field(default="", max_length=1000)
    superseded_by: str | None = None


class FeedbackSubmitRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    review_event_id: str = Field(min_length=1, max_length=128)
    prediction_id: str = Field(min_length=1, max_length=128)
    candidate_id: str | None = None
    decision: FeedbackDecision
    query_text: str = Field(min_length=1, max_length=500)
    candidate_text: str | None = Field(default=None, max_length=500)
    corrected_identity: str | None = Field(default=None, max_length=500)
    reason_code: str = Field(min_length=1, max_length=128)
    evidence_refs: list[str] = Field(default_factory=list)
    model_version: str = Field(min_length=1, max_length=64)
    catalogue_version: str = Field(min_length=1, max_length=64)


class FeedbackDecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str = Field(default="Governance review", max_length=1000)


class ModelRegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    model_id: str = Field(min_length=1, max_length=128)
    version: str = Field(min_length=1, max_length=64)
    algorithm: str = Field(min_length=1, max_length=64)
    dataset_version: str = Field(min_length=1, max_length=64)
    feature_version: str = Field(min_length=1, max_length=64)
    training_code_revision: str = Field(min_length=1, max_length=64)
    calibration_method: str = Field(min_length=1, max_length=64)
    artifact_filename: str = Field(min_length=1, max_length=255)
    catalogue_version: str | None = None
    limitations: list[str] = Field(default_factory=list)
    expected_signature: str | None = None


class ModelEvaluateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    metrics: dict[str, Any] = Field(default_factory=dict)
    passed_red_team: bool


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
    context: AuthorizationContext = Depends(require_permission("patient.read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    bind_rls_context(db, context, "patient.read")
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
    bind_rls_context(db, context, "patient.read")
    return analyze_medication_intelligence(
        db,
        context,
        payload.raw_text,
        patient_id=payload.patient_id,
        known_ingredients=payload.known_ingredients,
        jurisdiction=payload.jurisdiction or "India",
        applicable_population=payload.applicable_population or "general",
    ).model_dump()


@router.get("/patients/{patient_id}/burden")
def get_patient_medication_burden(
    patient_id: str,
    context: AuthorizationContext = Depends(require_permission("patient.read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    bind_rls_context(db, context, "patient.read")
    store = MedicationKnowledgeGraphStore()
    store.build_from_catalogue(db)
    return analyze_patient_medication_burden(db, context, patient_id, graph_store=store)


@router.get("/medications/intelligence/evidence/search")
def get_evidence_search(
    q: str = Query(min_length=1, max_length=120),
    jurisdiction: str | None = Query(default=None),
    population: str | None = Query(default=None),
    context: AuthorizationContext = Depends(require_permission("patient.read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    bind_rls_context(db, context, "patient.read")
    reg = EvidenceRegistry(db=db)
    chunks = reg.retrieve(q, jurisdiction=jurisdiction, population=population)
    return {"query": q, "count": len(chunks), "passages": [c.model_dump() for c in chunks]}


@router.get("/medications/intelligence/evidence/sources")
def list_evidence_sources(
    source_status: str | None = Query(default=None),
    context: AuthorizationContext = Depends(require_permission("patient.read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    bind_rls_context(db, context, "patient.read")
    reg = EvidenceRegistry(db=db)
    sources = reg.list_sources()
    if source_status:
        sources = [s for s in sources if s.status == source_status]
    return [s.model_dump() for s in sources]


@router.get("/medications/intelligence/evidence/sources/{source_id}/history")
def get_evidence_source_history(
    source_id: str,
    context: AuthorizationContext = Depends(require_permission("patient.read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    bind_rls_context(db, context, "patient.read")
    reg = EvidenceRegistry(db=db)
    return [s.model_dump() for s in reg.get_source_history(source_id)]


@router.post("/medications/intelligence/evidence/sources", status_code=status.HTTP_201_CREATED)
def post_register_evidence_source(
    payload: EvidenceRegisterRequest,
    context: AuthorizationContext = Depends(require_permission("governance.manage")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    bind_rls_context(db, context, "governance.manage")
    reg = EvidenceRegistry(db=db)
    try:
        src, chunks = reg.register_and_ingest(
            source_id=payload.source_id,
            source_name=payload.source_name,
            publisher=payload.publisher,
            source_type=payload.source_type,
            version=payload.version,
            raw_text=payload.raw_text,
            licence=payload.licence,
            jurisdiction=payload.jurisdiction,
            applicable_population=payload.applicable_population,
            publication_date=payload.publication_date,
            effective_from=payload.effective_from,
            effective_until=payload.effective_until,
            redistribution_allowed=payload.redistribution_allowed,
            training_allowed=payload.training_allowed,
            medication_terms=payload.medication_terms,
        )
        db.commit()
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return {"source": src.model_dump(), "chunk_count": len(chunks)}


@router.post("/medications/intelligence/evidence/sources/{source_id}/review")
def post_review_evidence_source(
    source_id: str,
    payload: EvidenceReviewRequest,
    context: AuthorizationContext = Depends(require_permission("governance.manage")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    bind_rls_context(db, context, "governance.manage")
    reg = EvidenceRegistry(db=db)
    try:
        updated = reg.set_source_status(
            source_id,
            version=payload.version,
            status=payload.status,
            reviewer_id=str(context.user_id),
            reason=payload.reason or f"Set status to {payload.status}",
            superseded_by=payload.superseded_by,
        )
        db.commit()
    except KeyError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return updated.model_dump()


@router.get("/medications/intelligence/feedback")
def get_feedback_events(
    context: AuthorizationContext = Depends(require_permission("audit.read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    bind_rls_context(db, context, "audit.read")
    store = FeedbackIntelligenceStore(db=db, organization_id=str(context.organization_id))
    return [e.model_dump() for e in store.list_events()]


@router.post("/medications/intelligence/feedback", status_code=status.HTTP_201_CREATED)
def post_submit_feedback(
    payload: FeedbackSubmitRequest,
    context: AuthorizationContext = Depends(
        require_any_permission("medication.identity.resolve", "prescription.review")
    ),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    effective_perm = (
        "medication.identity.resolve"
        if "medication.identity.resolve" in context.permissions
        else "prescription.review"
    )
    bind_rls_context(db, context, effective_perm)
    store = FeedbackIntelligenceStore(db=db, organization_id=str(context.organization_id))
    try:
        saved = store.record_feedback(
            review_event_id=payload.review_event_id,
            prediction_id=payload.prediction_id,
            candidate_id=payload.candidate_id,
            reviewer_id=str(context.user_id),
            decision=payload.decision,
            query_text=payload.query_text,
            candidate_text=payload.candidate_text,
            corrected_identity=payload.corrected_identity,
            reason_code=payload.reason_code,
            evidence_refs=payload.evidence_refs,
            model_version=payload.model_version,
            catalogue_version=payload.catalogue_version,
        )
        db.commit()
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return saved.model_dump()


@router.post("/medications/intelligence/feedback/{feedback_id}/approve")
def post_approve_feedback(
    feedback_id: str,
    payload: FeedbackDecisionRequest,
    context: AuthorizationContext = Depends(require_permission("governance.manage")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    bind_rls_context(db, context, "governance.manage")
    store = FeedbackIntelligenceStore(db=db, organization_id=str(context.organization_id))
    try:
        updated = store.review_feedback_approval(
            feedback_id,
            approval_status="approved",
            reviewer_id=str(context.user_id),
            reason=payload.reason,
        )
        db.commit()
    except KeyError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return updated.model_dump()


@router.post("/medications/intelligence/feedback/{feedback_id}/dispute")
def post_dispute_feedback(
    feedback_id: str,
    payload: FeedbackDecisionRequest,
    context: AuthorizationContext = Depends(require_permission("governance.manage")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    bind_rls_context(db, context, "governance.manage")
    store = FeedbackIntelligenceStore(db=db, organization_id=str(context.organization_id))
    try:
        updated = store.review_feedback_approval(
            feedback_id,
            approval_status="disputed",
            reviewer_id=str(context.user_id),
            reason=payload.reason,
        )
        db.commit()
    except KeyError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return updated.model_dump()


@router.get("/medications/intelligence/feedback/export")
def get_export_feedback_dataset(
    dataset_version: str = Query(default="fb-export-v1", min_length=1, max_length=64),
    task_type: FeedbackTaskType = Query(default="candidate_ranking"),
    context: AuthorizationContext = Depends(require_permission("governance.manage")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    bind_rls_context(db, context, "governance.manage")
    store = FeedbackIntelligenceStore(db=db, organization_id=str(context.organization_id))
    ds = store.export_governed_dataset(dataset_version=dataset_version, task_type=task_type)
    return ds.model_dump()


@router.get("/medications/intelligence/models")
def get_model_governance_summary(
    context: AuthorizationContext = Depends(require_permission("audit.read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    bind_rls_context(db, context, "audit.read")
    reg = ModelGovernanceRegistry(db=db)
    summary = reg.get_monitoring_summary()
    summary["models"] = [m.model_dump() for m in reg.list_models()]
    return summary


@router.get("/medications/intelligence/models/{model_id}/{version}/audits")
def get_model_audits(
    model_id: str,
    version: str,
    context: AuthorizationContext = Depends(require_permission("audit.read")),
    db: Session = Depends(get_db),
) -> list[dict[str, str]]:
    bind_rls_context(db, context, "audit.read")
    reg = ModelGovernanceRegistry(db=db)
    return reg.get_audit_history(model_id, version)


@router.post("/medications/intelligence/models/register", status_code=status.HTTP_201_CREATED)
def post_register_model(
    payload: ModelRegisterRequest,
    context: AuthorizationContext = Depends(require_permission("governance.manage")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    bind_rls_context(db, context, "governance.manage")
    reg = ModelGovernanceRegistry(db=db)
    try:
        entry = reg.register_trained_model(
            model_id=payload.model_id,
            version=payload.version,
            algorithm=payload.algorithm,
            dataset_version=payload.dataset_version,
            feature_version=payload.feature_version,
            training_code_revision=payload.training_code_revision,
            calibration_method=payload.calibration_method,
            artifact_filename=payload.artifact_filename,
            catalogue_version=payload.catalogue_version,
            limitations=payload.limitations,
            expected_signature=payload.expected_signature,
            actor_id=str(context.user_id),
        )
        db.commit()
    except FileNotFoundError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return entry.model_dump()


@router.post("/medications/intelligence/models/{model_id}/{version}/evaluate")
def post_evaluate_model(
    model_id: str,
    version: str,
    payload: ModelEvaluateRequest,
    context: AuthorizationContext = Depends(require_permission("governance.manage")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    bind_rls_context(db, context, "governance.manage")
    reg = ModelGovernanceRegistry(db=db)
    try:
        entry = reg.record_evaluation(
            model_id,
            version,
            metrics=payload.metrics,
            passed_red_team=payload.passed_red_team,
            actor_id=str(context.user_id),
        )
        db.commit()
    except KeyError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return entry.model_dump()


@router.post("/medications/intelligence/models/{model_id}/{version}/submit")
def post_submit_model(
    model_id: str,
    version: str,
    context: AuthorizationContext = Depends(require_permission("governance.manage")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    bind_rls_context(db, context, "governance.manage")
    reg = ModelGovernanceRegistry(db=db)
    try:
        entry = reg.submit_for_approval(model_id, version, actor_id=str(context.user_id))
        db.commit()
    except KeyError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return entry.model_dump()


@router.post("/medications/intelligence/models/{model_id}/{version}/approve")
def post_approve_model(
    model_id: str,
    version: str,
    context: AuthorizationContext = Depends(require_permission("governance.manage")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    bind_rls_context(db, context, "governance.manage")
    reg = ModelGovernanceRegistry(db=db)
    try:
        entry = reg.approve_model(model_id, version, approver_id=str(context.user_id))
        db.commit()
    except KeyError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return entry.model_dump()


@router.post("/medications/intelligence/models/{model_id}/{version}/deploy")
def post_deploy_model(
    model_id: str,
    version: str,
    context: AuthorizationContext = Depends(require_permission("governance.manage")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    bind_rls_context(db, context, "governance.manage")
    reg = ModelGovernanceRegistry(db=db)
    try:
        entry = reg.deploy_model(model_id, version, actor_id=str(context.user_id))
        db.commit()
    except KeyError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return entry.model_dump()


@router.post("/medications/intelligence/models/rollback")
def post_rollback_model(
    context: AuthorizationContext = Depends(require_permission("governance.manage")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    bind_rls_context(db, context, "governance.manage")
    reg = ModelGovernanceRegistry(db=db)
    try:
        entry = reg.rollback_deployed_model(actor_id=str(context.user_id))
        db.commit()
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return entry.model_dump()
