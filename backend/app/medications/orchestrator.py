from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from app.authorization.permissions import AuthorizationContext
from app.medications.burden import analyze_patient_medication_burden
from app.medications.entities import (
    ENTITY_EXTRACTOR_VERSION,
    detect_identity_conflicts,
    extract_medication_entity,
)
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
) -> MedicationIntelligenceResult:
    """Unified Phase 9.1-9.4 orchestrator assembling entity, ML ranking, graph, and burden outputs."""
    identity, _abbrs, missing_attrs = extract_medication_entity(
        raw_text, known_ingredients=known_ingredients
    )

    res = resolve_medication_against_catalogue(db, ResolverInput(raw_text=raw_text))
    cand_dicts: list[dict[str, Any]] = []
    for c in res.candidates:
        cand_dicts.append(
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
        )

    ranked, ambiguity_status, abstention_reason = rank_candidates_ml(
        raw_text,
        cand_dicts,
        query_ingredients=known_ingredients,
        catalogue_version=res.catalogue_version_id,
    )

    conflicts: list[IdentityConflict] = []
    if res.candidates:
        top = res.candidates[0]
        top_identity = MedicationIdentity(
            product_id=top.product_id,
            clinical_concept_id=top.concept_id,
            product_name=top.canonical_name,
            dosage_form=top.dosage_form,
            route=top.route,
            release_characteristic=top.release_characteristic,
            catalogue_version_id=top.catalogue_version_id,
            source_provenance="catalogue",
            verification_status="catalogue_verified",
        )
        conflicts = detect_identity_conflicts(identity, top_identity)

    store = graph_store or MedicationKnowledgeGraphStore()
    if store.get_active_snapshot() is None:
        store.build_from_catalogue(db, catalogue_version_id=res.catalogue_version_id)

    query_term = identity.product_name or identity.brand_name or raw_text
    graph_edges = store.query_by_term(query_term)

    burden_items: list[BurdenIndicator] = []
    if patient_id is not None:
        burden_res = analyze_patient_medication_burden(db, context, patient_id, graph_store=store)
        burden_items = [BurdenIndicator.model_validate(b) for b in burden_res["indicators"]]

    evidence_refs = [
        {
            "relationship_id": e.relationship_id,
            "source_name": e.source_name,
            "source_location": e.source_location,
            "source_version": e.source_version,
            "review_status": e.review_status,
        }
        for e in graph_edges
    ]

    ranker_ver = ranked[0].model_version if ranked else MODEL_ARTIFACT_VERSION
    return MedicationIntelligenceResult(
        raw_input=raw_text,
        medication_identity=identity,
        candidate_rankings=ranked,
        ambiguity_status=ambiguity_status,
        abstention_reason=abstention_reason,
        missing_attributes=missing_attrs,
        identity_conflicts=conflicts,
        graph_relationships=graph_edges,
        burden_indicators=burden_items,
        evidence_references=evidence_refs,
        catalogue_version=res.catalogue_version_id,
        entity_model_version=ENTITY_EXTRACTOR_VERSION,
        ranking_model_version=ranker_ver,
        graph_version=store.active_version,
        generated_at=datetime.now(UTC).isoformat(),
    )
