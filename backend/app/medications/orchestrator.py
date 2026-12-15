from __future__ import annotations

import time
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from sqlalchemy.orm import Session

from app.authorization.permissions import AuthorizationContext
from app.intelligence.evidence import EvidenceRegistry
from app.medications.burden import analyze_patient_medication_burden
from app.medications.entities import (
    ENTITY_EXTRACTOR_VERSION,
    detect_identity_conflicts,
    extract_medication_entity,
)
from app.medications.governance_registry import ModelGovernanceRegistry
from app.medications.graph import MedicationKnowledgeGraphStore
from app.medications.intelligence import MODEL_ARTIFACT_VERSION, rank_candidates_ml
from app.medications.resolver import ResolverInput, resolve_medication_against_catalogue
from app.medications.shared_contracts import (
    BurdenIndicator,
    IdentityConflict,
    MedicationIdentity,
    MedicationIntelligenceResult,
)


def analyze_medication_intelligence(
    db: Session,
    context: AuthorizationContext,
    raw_text: str,
    *,
    patient_id: str | None = None,
    known_ingredients: list[str] | None = None,
    graph_store: MedicationKnowledgeGraphStore | None = None,
    evidence_registry: EvidenceRegistry | None = None,
    jurisdiction: str = "India",
    applicable_population: str = "general",
    request_id: str | None = None,
    trace_id: str | None = None,
) -> MedicationIntelligenceResult:
    """Unified Phase 9.1-9.7 orchestrator separating catalogue provenance from approved clinical evidence."""
    t0 = time.perf_counter()
    req_id = request_id or str(uuid4())
    tr_id = trace_id or str(uuid4())
    comp_status: dict[str, str] = {}
    fallback_reasons: list[str] = []

    # 1. 9.1 Entity Intelligence
    identity, _abbrs, missing_attrs = extract_medication_entity(
        raw_text, known_ingredients=known_ingredients
    )
    comp_status["entity"] = "ok"

    # 2. Candidate retrieval + 9.2 ML Ranking
    res = resolve_medication_against_catalogue(db, ResolverInput(raw_text=raw_text))
    cand_dicts: list[dict[str, Any]] = [
        {
            "target_id": c.target_id,
            "target_type": c.target_type,
            "canonical_name": c.canonical_name,
            "concept_id": c.concept_id,
            "product_id": c.product_id,
            "ingredients": c.ingredients,
            "dosage_form": c.dosage_form,
            "route": c.route,
            "release_characteristic": c.release_characteristic,
        }
        for c in res.candidates
    ]

    try:
        deployed_model = ModelGovernanceRegistry(db=db).resolve_active_deployed_model()
        ranked, ambiguity_status, abstention_reason = rank_candidates_ml(
            raw_text,
            cand_dicts,
            query_ingredients=known_ingredients,
            catalogue_version=res.catalogue_version_id,
            deployed_model=deployed_model,
        )
        ranker_ver = ranked[0].model_version if ranked else MODEL_ARTIFACT_VERSION
        if "heuristic-fallback" in ranker_ver:
            comp_status["ranker"] = "fallback"
            fallback_reasons.append("ranker_artifact_unavailable_or_stale")
        else:
            comp_status["ranker"] = "ok"
    except Exception as exc:
        ranked = []
        ambiguity_status = "insufficient_evidence"
        abstention_reason = "Ranker unavailable; clinician review required."
        ranker_ver = f"{MODEL_ARTIFACT_VERSION}-fallback"
        comp_status["ranker"] = "fallback"
        fallback_reasons.append(f"ranker_error:{type(exc).__name__}")

    # Compare extracted identity against the ML-selected top candidate (not blindly res.candidates[0])
    disagreement = False
    conflicts: list[IdentityConflict] = []
    if ranked and res.candidates:
        top_ranked_id = ranked[0].candidate_id
        if res.candidates[0].target_id != top_ranked_id:
            disagreement = True
        selected_cand = next((c for c in res.candidates if c.target_id == top_ranked_id), res.candidates[0])
        top_identity = MedicationIdentity(
            product_id=selected_cand.product_id,
            clinical_concept_id=selected_cand.concept_id,
            product_name=selected_cand.canonical_name,
            dosage_form=selected_cand.dosage_form,
            route=selected_cand.route,
            release_characteristic=selected_cand.release_characteristic,
            catalogue_version_id=selected_cand.catalogue_version_id,
            source_provenance="catalogue",
            verification_status="catalogue_verified",
        )
        conflicts = detect_identity_conflicts(identity, top_identity)

    # 3. 9.4 Knowledge Graph (strictly catalogue provenance, never clinical evidence)
    store = graph_store or MedicationKnowledgeGraphStore()
    if store.get_active_snapshot() is None:
        store.build_from_catalogue(db, catalogue_version_id=res.catalogue_version_id)
    active_snap = store.get_active_snapshot()
    query_term = identity.product_name or identity.brand_name or raw_text
    graph_edges = store.query_by_term(query_term)
    if active_snap is None or len(active_snap.edges) == 0:
        comp_status["graph"] = "unavailable"
        fallback_reasons.append("graph_catalogue_empty")
    else:
        comp_status["graph"] = "ok"

    catalogue_provenance = [
        {
            "relationship_id": e.relationship_id,
            "edge_type": e.edge_type,
            "source_name": e.source_name,
            "source_location": e.source_location,
            "source_version": e.source_version,
            "review_status": e.review_status,
        }
        for e in graph_edges
    ]

    # 4. 9.5 Approved Clinical Evidence Retrieval (always wired; never conflated with graph edges)
    ev_service = evidence_registry or EvidenceRegistry(db=db)
    chunks = ev_service.retrieve(
        query_term,
        jurisdiction=jurisdiction,
        population=applicable_population,
    )
    evidence_refs: list[dict[str, str]] = []
    evidence_ver: str | None = None
    if chunks:
        comp_status["evidence"] = "ok"
        evidence_ver = chunks[0].source_version
        for ch in chunks:
            evidence_refs.append(
                {
                    "chunk_id": ch.chunk_id,
                    "source_id": ch.source_id,
                    "source_name": ch.source_name,
                    "source_location": ch.source_location,
                    "source_version": ch.source_version,
                    "jurisdiction": ch.jurisdiction,
                    "applicable_population": ch.applicable_population,
                    "review_status": ch.review_status,
                    "passage": ch.passage,
                }
            )
    else:
        comp_status["evidence"] = "unavailable"
        fallback_reasons.append("no_approved_evidence_passage_found")

    # 5. 9.3 Medication Burden
    burden_items: list[BurdenIndicator] = []
    if patient_id is not None:
        burden_res = analyze_patient_medication_burden(db, context, patient_id, graph_store=store)
        burden_items = [BurdenIndicator.model_validate(b) for b in burden_res["indicators"]]
        comp_status["burden"] = "ok"
    else:
        comp_status["burden"] = "skipped_no_patient_context"

    duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    return MedicationIntelligenceResult(
        request_id=req_id,
        trace_id=tr_id,
        raw_input=raw_text,
        medication_identity=identity,
        candidate_rankings=ranked,
        ambiguity_status=ambiguity_status,
        abstention_reason=abstention_reason,
        missing_attributes=missing_attrs,
        identity_conflicts=conflicts,
        graph_relationships=graph_edges,
        catalogue_provenance=catalogue_provenance,
        burden_indicators=burden_items,
        evidence_references=evidence_refs,
        resolver_ml_disagreement=disagreement,
        component_status=comp_status,
        fallback_reasons=fallback_reasons,
        review_required=True,
        processing_duration_ms=duration_ms,
        catalogue_version=res.catalogue_version_id,
        entity_model_version=ENTITY_EXTRACTOR_VERSION,
        ranking_model_version=ranker_ver,
        graph_version=store.active_version,
        evidence_version=evidence_ver,
        generated_at=datetime.now(UTC).isoformat(),
    )
