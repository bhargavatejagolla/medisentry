from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

ResolutionOutcome = Literal[
    "confirmed_automatically",
    "candidate",
    "ambiguous",
    "unmatched",
    "rejected",
]

MatchMethod = Literal[
    "exact_product",
    "exact_concept",
    "exact_ingredient",
    "verified_alias",
    "fuzzy_candidate",
    "phonetic_candidate",
    "unresolved",
]


@dataclass(frozen=True, slots=True)
class ResolverInput:
    raw_text: str
    catalogue_version_id: str | None = None
    max_candidates: int = 5
    include_unverified_aliases: bool = False


@dataclass(frozen=True, slots=True)
class ConfidenceBreakdown:
    text_similarity: float
    ingredient_compatibility: float
    strength_compatibility: float
    formulation_compatibility: float
    alias_verification_bonus: float
    top_margin: float
    evidence_completeness: float
    has_contradictions: bool
    calibrated_confidence: float


@dataclass(frozen=True, slots=True)
class CandidateEvidence:
    match_method: MatchMethod
    matched_text: str
    source_name: str
    alias_id: str | None = None
    alias_verification_status: str | None = None
    strength_match: str = "unspecified"  # exact | compatible | mismatch | unspecified
    formulation_match: str = "unspecified"  # exact | compatible | mismatch | unspecified
    differences: list[str] = field(default_factory=list)
    provenance_notes: str | None = None


@dataclass(frozen=True, slots=True)
class ResolvedCandidate:
    target_type: str  # product | concept | ingredient
    target_id: str
    canonical_name: str
    concept_id: str | None
    product_id: str | None
    ingredients: list[str]
    dosage_form: str | None
    route: str | None
    release_characteristic: str | None
    catalogue_version_id: str | None
    rank: int
    ranking_score: float
    confidence: ConfidenceBreakdown
    evidence: CandidateEvidence


@dataclass(frozen=True, slots=True)
class AdvancedResolutionResult:
    raw_input: str
    normalized_name: str
    parsed_strength: str | None
    parsed_dosage_form: str | None
    parsed_release: str | None
    catalogue_version_id: str | None
    outcome: ResolutionOutcome
    requires_clinician_review: bool
    selected_candidate: ResolvedCandidate | None
    candidates: list[ResolvedCandidate]
    explanation: str
    disclaimer: str = (
        "Automated identity resolution supports clinician review; verify ambiguous or unconfirmed matches before clinical decisions."
    )
