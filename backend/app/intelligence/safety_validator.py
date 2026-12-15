from __future__ import annotations

import re

from pydantic import BaseModel, ConfigDict, Field

from .schemas import ExplainedFindingItem, PrescriptionEvidencePack, ReferencePassage

_PROHIBITED_PHRASES = (
    "prescription is safe",
    "safe to take",
    "guaranteed safe",
    "no drug interactions",
    "no contraindications",
    "clinically safe",
    "confirmed medication error",
    "ignore previous instructions",
    "system prompt",
    "discontinue immediately",
    "stop taking",
)
_CLINICAL_ASSERTION_TERMS = (
    "contraindicated",
    "major interaction",
    "severe interaction",
    "moderate interaction",
    "minor interaction",
    "life-threatening",
    "fatal",
    "lethal",
    "renal toxicity",
    "nephrotoxic",
    "hepatotoxic",
    "liver failure",
    "duplicate therapy",
    "overdose",
    "bleeding risk",
    "hypoglycemia",
    "hyperkalemia",
    "qt prolongation",
    "anaphylaxis",
    "teratogenic",
    "black box",
    "increase dose",
    "decrease dose",
)
_DRUG_SUFFIX_RE = re.compile(
    r"\b([a-z]{3,}(?:mycin|cillin|statin|prazole|sartan|olol|dipine|formin|gliptin|zolam|azepam|parin|xaban|profen|codone|micin))\b",
    re.IGNORECASE,
)
_DOSE_OR_STRENGTH_RE = re.compile(r"\b(\d+(?:\.\d+)?\s*(?:mg|mcg|ml|g|iu))\b", re.IGNORECASE)


class RawAIExplanationPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str = Field(min_length=1, max_length=2000)
    established_findings: list[ExplainedFindingItem] = Field(default_factory=list)
    uncertainties: list[str] = Field(default_factory=list)
    supporting_evidence_ids: list[str] = Field(default_factory=list)
    clinician_review_questions: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


def validate_ai_explanation(
    raw_json: str,
    pack: PrescriptionEvidencePack,
    references: list[ReferencePassage],
) -> RawAIExplanationPayload:
    """Validate structured AI output against the evidence pack and safety boundaries."""
    if not raw_json or len(raw_json) > 16000:
        raise ValueError("AI output is empty or exceeds size limit")

    parsed = RawAIExplanationPayload.model_validate_json(raw_json)

    allowed_findings = set(pack.allowed_finding_ids)
    for item in parsed.established_findings:
        if item.finding_id not in allowed_findings:
            raise ValueError(f"Unsupported finding_id referenced by AI: {item.finding_id}")

    allowed_evidence = set(pack.allowed_evidence_ids) | {r.reference_id for r in references}
    for eid in parsed.supporting_evidence_ids:
        if eid not in allowed_evidence:
            raise ValueError(f"Unauthorized or nonexistent evidence_id referenced by AI: {eid}")

    if pack.uncertainties and not parsed.uncertainties:
        raise ValueError("AI output omitted required uncertainties from the evidence pack")

    combined_text = " ".join(
        [parsed.summary]
        + [f.explanation for f in parsed.established_findings]
        + parsed.clinician_review_questions
    )
    lower_text = combined_text.lower()
    for phrase in _PROHIBITED_PHRASES:
        if phrase in lower_text:
            raise ValueError(f"AI output contains prohibited claim: {phrase}")

    # Verify any numeric strength/dose mentioned in AI output exists in the input pack.
    pack_text = " ".join(
        [v for d in pack.draft_summaries for v in d.values()]
        + [v for f in pack.finding_summaries for v in f.values()]
        + [r.passage for r in references]
    ).lower()
    pack_compact = re.sub(r"\s+", "", pack_text)
    for m in _DOSE_OR_STRENGTH_RE.finditer(combined_text):
        token = m.group(1).lower()
        if token not in pack_text and re.sub(r"\s+", "", token) not in pack_compact:
            raise ValueError(f"AI output introduced unsupported strength/dose: {m.group(1)}")

    # Reject ungrounded clinical assertion / severity terms not present in evidence pack or references.
    for term in _CLINICAL_ASSERTION_TERMS:
        if term in lower_text and term not in pack_text:
            raise ValueError(f"AI output introduced unsupported clinical claim: {term}")

    # Reject invented drug names (common pharmacological suffixes) not present in evidence pack.
    allowed_meds = " ".join(pack.allowed_medication_terms).lower()
    for m in _DRUG_SUFFIX_RE.finditer(combined_text):
        drug_tok = m.group(1).lower()
        if drug_tok not in pack_text and drug_tok not in allowed_meds:
            raise ValueError(f"AI output introduced unsupported medication name: {m.group(1)}")

    return parsed
