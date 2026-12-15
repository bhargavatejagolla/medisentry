from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class IngredientComponent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    normalized_name: str
    amount: float | None = None
    unit: str | None = None
    denominator_amount: float | None = None
    denominator_unit: str | None = None
    salt_form: str | None = None
    provenance: str = "extracted"


class MedicationIdentity(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: str | None = None
    clinical_concept_id: str | None = None
    ingredient_ids: list[str] = Field(default_factory=list)
    brand_name: str | None = None
    product_name: str | None = None
    ingredients: list[IngredientComponent] = Field(default_factory=list)
    strength_text: str | None = None
    concentration_text: str | None = None
    dosage_form: str | None = None
    route: str | None = None
    release_characteristic: str | None = None
    manufacturer: str | None = None
    catalogue_version_id: str | None = None
    source_provenance: str = "prescription_text"
    verification_status: Literal[
        "extracted",
        "normalized",
        "catalogue_verified",
        "clinician_confirmed",
        "uncertain",
    ] = "extracted"


class IdentityConflict(BaseModel):
    model_config = ConfigDict(extra="forbid")

    conflict_type: Literal[
        "ingredient_conflict",
        "strength_conflict",
        "dosage_form_conflict",
        "route_conflict",
        "release_conflict",
        "brand_product_mismatch",
        "incomplete_composition",
        "source_conflict",
    ]
    detail: str
    severity: Literal["hard_contradiction", "warning"] = "hard_contradiction"


class RankedCandidateResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidate_id: str
    target_type: str
    canonical_name: str
    concept_id: str | None = None
    product_id: str | None = None
    rank: int = Field(ge=1)
    raw_model_score: float
    calibrated_probability: float | None = Field(default=None, ge=0.0, le=1.0)
    top_candidate_margin: float = 0.0
    contradiction_flags: list[str] = Field(default_factory=list)
    missing_attributes: list[str] = Field(default_factory=list)
    abstention_reason: str | None = None
    model_version: str = "heuristic-v1"
    catalogue_version: str | None = None


class GraphEdgeSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    relationship_id: str
    edge_type: str
    source_node_id: str
    target_node_id: str
    target_label: str
    source_name: str
    source_location: str
    source_version: str
    review_status: Literal["approved", "draft", "expired"]
    evidence_type: str
    limitations: str | None = None


class BurdenIndicator(BaseModel):
    model_config = ConfigDict(extra="forbid")

    indicator_id: str
    category: Literal[
        "polypharmacy_count",
        "duplicate_ingredient",
        "therapeutic_class_duplication",
        "multiple_formulations",
        "complexity",
        "pim_screening",
        "missing_history",
    ]
    title: str
    involved_medications: list[str] = Field(default_factory=list)
    reason: str
    source_records: list[str] = Field(default_factory=list)
    patient_context_used: list[str] = Field(default_factory=list)
    missing_context: list[str] = Field(default_factory=list)
    criteria_version: str
    review_status: Literal["needs_clinician_review", "informational"] = "needs_clinician_review"


class MedicationIntelligenceResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: str | None = None
    trace_id: str | None = None
    raw_input: str
    medication_identity: MedicationIdentity
    candidate_rankings: list[RankedCandidateResult] = Field(default_factory=list)
    ambiguity_status: Literal[
        "strong_candidate",
        "multiple_plausible",
        "insufficient_evidence",
        "hard_contradiction",
        "no_candidate",
    ]
    abstention_reason: str | None = None
    missing_attributes: list[str] = Field(default_factory=list)
    identity_conflicts: list[IdentityConflict] = Field(default_factory=list)
    graph_relationships: list[GraphEdgeSummary] = Field(default_factory=list)
    catalogue_provenance: list[dict[str, str]] = Field(default_factory=list)
    burden_indicators: list[BurdenIndicator] = Field(default_factory=list)
    evidence_references: list[dict[str, str]] = Field(default_factory=list)
    resolver_ml_disagreement: bool = False
    component_status: dict[str, str] = Field(default_factory=dict)
    fallback_reasons: list[str] = Field(default_factory=list)
    review_required: bool = True
    processing_duration_ms: float = 0.0
    catalogue_version: str | None = None
    entity_model_version: str = "entity-9.1.0"
    ranking_model_version: str = "ranker-9.2.0"
    graph_version: str | None = None
    evidence_version: str | None = None
    generated_at: str
