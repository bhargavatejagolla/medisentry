from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class EvidenceItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidence_id: str
    kind: Literal["draft", "finding", "verification", "reference"]
    label: str
    details: dict[str, str] = Field(default_factory=dict)


class PrescriptionEvidencePack(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidence_pack_version: str = "8.7.0"
    job_id: str
    job_status: str
    draft_summaries: list[dict[str, str]] = Field(default_factory=list)
    finding_summaries: list[dict[str, str]] = Field(default_factory=list)
    uncertainties: list[str] = Field(default_factory=list)
    allowed_evidence_ids: list[str] = Field(default_factory=list)
    allowed_finding_ids: list[str] = Field(default_factory=list)
    allowed_medication_terms: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class ExplainedFindingItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    finding_id: str
    explanation: str


class ReferencePassage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reference_id: str
    source_name: str
    source_location: str
    version: str
    publication_date: str
    licensing: str
    clinical_applicability: str
    review_date: str
    expiry_date: str
    section: str
    passage: str
    review_status: Literal["approved", "draft", "expired"] = "approved"


class PrescriptionExplanationOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str
    established_findings: list[ExplainedFindingItem] = Field(default_factory=list)
    uncertainties: list[str] = Field(default_factory=list)
    supporting_evidence_ids: list[str] = Field(default_factory=list)
    clinician_review_questions: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    references_used: list[ReferencePassage] = Field(default_factory=list)
    generated_at: str
    model_id: str
    prompt_version: str
    evidence_pack_version: str = "8.7.0"
    generation_mode: Literal["groq_ai", "deterministic_fallback"]
    validation_passed: bool
    fallback_reason: str | None = None
    disclaimer: str = (
        "AI-generated draft explanation for clinician review only. "
        "Does not confirm medication safety, identity, or clinical decisions."
    )
