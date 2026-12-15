from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

PrescriptionResolutionStatus = Literal[
    "candidate",
    "ambiguous",
    "unmatched",
    "rejected",
    "needs_review",
]

DimensionComparisonStatus = Literal[
    "exact",
    "exact_composition",
    "partial_ingredient_match",
    "compatible",
    "mismatch",
    "missing",
    "unsupported",
    "conflicting",
]


class CandidateComparisonDimensions(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name_alias_match: str
    brand_generic_identity: str
    ingredient_composition: DimensionComparisonStatus
    strength_comparison: DimensionComparisonStatus
    dosage_form_comparison: DimensionComparisonStatus
    route_comparison: DimensionComparisonStatus
    release_comparison: DimensionComparisonStatus
    catalogue_evidence_status: str


class ConfidenceBreakdownSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text_similarity: float
    ingredient_compatibility: float
    strength_compatibility: float
    formulation_compatibility: float
    alias_verification_bonus: float
    top_margin: float
    evidence_completeness: float
    has_contradictions: bool
    calibrated_confidence: float


class PrescriptionResolvedCandidate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rank: int = Field(ge=1)
    target_type: str
    target_id: str
    canonical_name: str
    concept_id: str | None = None
    product_id: str | None = None
    ingredients: list[str] = Field(default_factory=list)
    ingredient_composition_verified: bool = False
    dosage_form: str | None = None
    route: str | None = None
    release_characteristic: str | None = None
    catalogue_version_id: str | None = None
    match_method: str
    matched_text: str
    source_name: str
    alias_id: str | None = None
    alias_verification_status: str | None = None
    text_similarity: float
    ranking_score: float
    confidence_breakdown: ConfidenceBreakdownSchema
    dimensions: CandidateComparisonDimensions
    differences: list[str] = Field(default_factory=list)
    missing_attributes: list[str] = Field(default_factory=list)
    therapeutically_interchangeable: bool = False
    explanation: str


class PrescriptionResolutionSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: str = "8.4.0"
    resolver_version: str = "phase4_v1"
    draft_id: str
    extraction_id: str
    catalogue_version_id: str | None = None
    resolver_input_text: str | None = None
    included_fields: list[str] = Field(default_factory=list)
    excluded_fields: dict[str, str] = Field(default_factory=dict)
    resolver_outcome: str
    prescription_resolution_status: PrescriptionResolutionStatus
    requires_clinician_review: bool = True
    review_reasons: list[str] = Field(default_factory=list)
    top_confidence: float | None = None
    candidates: list[PrescriptionResolvedCandidate] = Field(default_factory=list)
    resolved_at: str
    explanation: str
