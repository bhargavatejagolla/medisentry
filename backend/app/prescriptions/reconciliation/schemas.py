from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

EvidenceStatus = Literal[
    "observed_difference",
    "possible_discrepancy",
    "unresolved_discrepancy",
    "clinician_confirmed_issue",
    "clinician_dismissed_finding",
]

ClinicalSignificance = Literal["low", "moderate", "high", "unspecified"]
FindingReviewStatus = Literal["pending_review", "awaiting_verification", "reviewed"]

CompletenessState = Literal[
    "present",
    "missing",
    "uncertain",
    "unreadable",
    "conflicting",
    "not_applicable",
    "not_assessed",
]


class ReconciliationFinding(BaseModel):
    model_config = ConfigDict(extra="forbid")

    finding_id: str
    finding_type: str
    evidence_status: EvidenceStatus
    clinical_significance: ClinicalSignificance = "unspecified"
    review_status: FindingReviewStatus = "pending_review"
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    confidence_meaning: str
    prescription_draft_id: str | None = None
    patient_medication_id: str | None = None
    supporting_record_ids: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    comparison_dimensions: dict[str, str] = Field(default_factory=dict)
    rule_id: str
    rule_version: str = "8.5.0"
    explanation: str
    created_at: str


class VerificationGateStatus(BaseModel):
    model_config = ConfigDict(extra="forbid")

    job_verified: bool
    patient_identity_confirmed: bool
    verification_id: str | None = None
    verified_draft_count: int = 0
    unverified_draft_count: int = 0
    gate_passed: bool


class ReconciliationSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total_drafts: int
    total_findings: int
    completeness_findings: int
    contradiction_findings: int
    duplicate_findings: int
    current_medication_findings: int
    historical_medication_findings: int
    verification_gate: VerificationGateStatus
    patient_history_incomplete: bool


class ReconciliationAnalysisReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: str = "8.5.0"
    job_id: str
    patient_id: str
    analysis_version: int = 1
    summary: ReconciliationSummary
    findings: list[ReconciliationFinding] = Field(default_factory=list)
    created_at: str
