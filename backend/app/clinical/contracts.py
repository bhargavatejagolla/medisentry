from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any


@dataclass(frozen=True, slots=True)
class ClinicalSourceSpec:
    source_id: str
    source_code: str
    organization: str
    source_name: str
    source_type: str
    source_url: str | None
    publication_version: str | None
    license_name: str | None
    review_status: str


@dataclass(frozen=True, slots=True)
class ClinicalEvidenceSpec:
    evidence_id: str
    evidence_code: str
    source_id: str
    source_name: str
    locator: str | None
    summary_text: str
    evidence_quality: str
    applicable_concepts: list[str]
    limitations: str
    effective_date: date | None
    review_status: str
    source_version: str | None = None
    expires_at: date | None = None
    freshness_status: str = "current"


@dataclass(frozen=True, slots=True)
class ClinicalRuleSpec:
    rule_id: str
    rule_code: str
    version: str
    rule_type: str
    title: str
    severity: str
    clinical_significance: str
    suggested_action: str
    status: str


@dataclass(frozen=True, slots=True)
class ExpandedMedication:
    entry_index: int
    patient_medication_id: str | None
    original_name: str
    status: str
    concept_id: str | None
    product_id: str | None
    ingredients: tuple[str, ...]
    identity_confidence: float
    is_unresolved: bool
    is_ambiguous: bool
    resolution_method: str


@dataclass(frozen=True, slots=True)
class RuleExecutionContext:
    patient_id: str | None
    age: int | None
    weight_kg: float | None
    egfr: float | None
    pregnant: bool
    diagnoses: tuple[str, ...] = ()
    catalogue_version_id: str | None = None
    executed_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class InteractionFinding:
    rule_id: str
    rule_code: str
    rule_version: str
    ingredient_a: str
    ingredient_b: str
    additional_ingredients: tuple[str, ...]
    involved_medication_names: tuple[str, ...]
    involved_medication_ids: tuple[str, ...]
    severity: str
    clinical_significance: str
    mechanism: str | None
    evidence_quality: str
    identity_confidence: float
    uncertainty: bool
    has_conflicting_evidence: bool
    suggested_action: str
    limitations: str
    explanation: str
    evidence_records: list[ClinicalEvidenceSpec] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class DuplicateTherapyFinding:
    finding_id: str
    duplicate_category: str
    severity: str
    rule_code: str
    rule_version: str
    shared_ingredient: str | None
    shared_class: str | None
    involved_medication_names: tuple[str, ...]
    involved_medication_ids: tuple[str, ...]
    prescribers: tuple[str, ...]
    sources: tuple[str, ...]
    strengths_detected: tuple[str, ...]
    is_intentional_combination_candidate: bool
    intentional_rationale: str | None
    estimated_total_daily_mg: float | None
    daily_limit_mg: float | None
    identity_confidence: float
    uncertainty: bool
    suggested_action: str
    limitations: str
    explanation: str
    evidence_records: list[ClinicalEvidenceSpec] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class RenalDoseFinding:
    finding_id: str
    renal_category: str
    severity: str
    rule_code: str
    rule_version: str
    ingredient: str
    medication_name: str
    medication_id: str
    patient_egfr: float | None
    egfr_threshold: float | None
    egfr_is_stale: bool
    estimated_daily_mg: float | None
    recommended_max_daily_mg: float | None
    identity_confidence: float
    uncertainty: bool
    suggested_action: str
    limitations: str
    explanation: str
    evidence_records: list[ClinicalEvidenceSpec] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class ClinicalFinding:
    finding_id: str
    issue_type: str
    severity: str
    rule_code: str
    rule_version: str
    title: str
    summary: str
    suggested_action: str
    limitations: str
    evidence_records: list[ClinicalEvidenceSpec] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class PriorityDimensions:
    """Six independent explainable prioritization dimensions (Phase 5.8)."""

    clinical_severity: str  # high | moderate | low
    evidence_quality: str  # high | moderate | low | expert_consensus | contextual
    patient_applicability: str  # direct | conditional | context_missing
    identity_confidence: float
    context_completeness: str  # complete | partial | stale_or_conflicting
    urgency: str  # immediate | prompt | routine | verify_context
    priority_tier: str  # P1_critical | P2_high_review | P3_moderate | P4_advisory
    priority_score: float
    policy_rationale: str


@dataclass(frozen=True, slots=True)
class UnifiedClinicalFinding:
    """Common finding contract across all MediSentry clinical evaluators (Phase 5.9)."""

    finding_id: str
    domain: str  # interaction | duplicate | renal | allergy | pregnancy | age_weight | condition | polypharmacy
    issue_type: str  # interaction | duplicate | renal | contraindication | allergy | pregnancy | polypharmacy
    severity: str
    rule_code: str
    rule_version: str
    title: str
    explanation: str
    suggested_action: str
    limitations: str
    involved_medication_names: tuple[str, ...]
    involved_medication_ids: tuple[str, ...]
    identity_confidence: float
    uncertainty: bool
    dimensions: PriorityDimensions | None = None
    evidence_records: list[ClinicalEvidenceSpec] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class RuleExecutionTrace:
    rule_code: str
    rule_version: str
    catalogue_version_id: str | None
    evidence_ids: tuple[str, ...]
    triggered: bool
    executed_at: datetime
    domain: str = "clinical"
    outcome: str = "triggered"  # triggered | not_triggered | skipped | failed
    required_inputs: tuple[str, ...] = ()
    duration_ms: float = 0.0
    skipped_reason: str | None = None
    error_message: str | None = None
