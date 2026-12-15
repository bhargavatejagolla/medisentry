from __future__ import annotations

from datetime import UTC, datetime

from .prompt_registry import PROMPT_VERSION
from .schemas import (
    ExplainedFindingItem,
    PrescriptionEvidencePack,
    PrescriptionExplanationOutput,
    ReferencePassage,
)


def build_deterministic_explanation(
    pack: PrescriptionEvidencePack,
    references: list[ReferencePassage],
    *,
    fallback_reason: str | None = None,
) -> PrescriptionExplanationOutput:
    """Produce a safe, deterministic explanation directly from the verified evidence pack."""
    draft_count = len(pack.draft_summaries)
    finding_count = len(pack.finding_summaries)
    summary = (
        f"Prescription job ({pack.job_status}) contains {draft_count} medication row(s) "
        f"and {finding_count} deterministic finding(s)."
    )
    if pack.uncertainties:
        summary += f" {len(pack.uncertainties)} uncertainty item(s) require clinician review."

    explained = [
        ExplainedFindingItem(
            finding_id=f["finding_id"],
            explanation=f["explanation"],
        )
        for f in pack.finding_summaries
    ]
    questions = [
        f"Please clarify or verify: {u}"
        for u in pack.uncertainties[:5]
    ]
    evidence_ids = list(dict.fromkeys(pack.allowed_evidence_ids + [r.reference_id for r in references]))

    return PrescriptionExplanationOutput(
        summary=summary,
        established_findings=explained,
        uncertainties=pack.uncertainties,
        supporting_evidence_ids=evidence_ids,
        clinician_review_questions=questions,
        limitations=pack.limitations,
        references_used=references,
        generated_at=datetime.now(UTC).isoformat(),
        model_id="deterministic_template",
        prompt_version=PROMPT_VERSION,
        evidence_pack_version=pack.evidence_pack_version,
        generation_mode="deterministic_fallback",
        validation_passed=True,
        fallback_reason=fallback_reason,
    )
