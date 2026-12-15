from __future__ import annotations

import json
from typing import Any

from app.db.models import (
    PrescriptionMedicationDraftRow,
    PrescriptionProcessingJobRow,
    PrescriptionReconciliationAnalysisRow,
)

from .schemas import PrescriptionEvidencePack


def build_prescription_evidence_pack(
    job: PrescriptionProcessingJobRow,
    drafts: list[PrescriptionMedicationDraftRow],
    analysis: PrescriptionReconciliationAnalysisRow | None,
) -> PrescriptionEvidencePack:
    """Build a de-identified, minimized evidence pack for AI explanation.

    Excludes patient names, identifiers, phone numbers, addresses, raw images,
    and raw unredacted OCR text.
    """
    draft_summaries: list[dict[str, str]] = []
    allowed_evidence_ids: list[str] = []
    allowed_terms: set[str] = set()
    uncertainties: list[str] = []

    for d in drafts:
        allowed_evidence_ids.append(d.id)
        med = (d.final_medication_name or d.medication_name or "").strip()
        strength = (d.final_strength or d.strength or "").strip()
        freq = (d.final_frequency or d.frequency or "").strip()
        dose = (d.final_dose or d.dose or "").strip()
        if med:
            allowed_terms.add(med.lower())
        if strength:
            allowed_terms.add(strength.lower())
        if freq:
            allowed_terms.add(freq.lower())

        draft_summaries.append(
            {
                "draft_id": d.id,
                "medication": med or "unspecified",
                "strength": strength or "missing_or_unverified",
                "dose": dose or "missing_or_unverified",
                "frequency": freq or "missing_or_unverified",
                "review_status": d.review_status,
                "resolution_outcome": d.resolution_outcome or "unmatched",
            }
        )
        if not strength:
            uncertainties.append(f"Row {d.line_index + 1}: strength is missing or unverified.")
        if not freq:
            uncertainties.append(f"Row {d.line_index + 1}: frequency is missing or unreadable.")

    finding_summaries: list[dict[str, str]] = []
    allowed_finding_ids: list[str] = []
    if analysis is not None:
        try:
            raw_findings: list[dict[str, Any]] = json.loads(analysis.findings_json)
        except (ValueError, TypeError):
            raw_findings = []
        for f in raw_findings:
            fid = str(f.get("finding_id", ""))
            if not fid:
                continue
            allowed_finding_ids.append(fid)
            allowed_evidence_ids.append(fid)
            for sid in f.get("supporting_record_ids", []):
                allowed_evidence_ids.append(str(sid))
            finding_summaries.append(
                {
                    "finding_id": fid,
                    "finding_type": str(f.get("finding_type", "")),
                    "evidence_status": str(f.get("evidence_status", "")),
                    "rule_id": str(f.get("rule_id", "")),
                    "explanation": str(f.get("explanation", "")),
                }
            )
            for m in f.get("missing_information", []):
                uncertainties.append(f"Missing information ({f.get('finding_type')}): {m}")

    limitations = [
        "This explanation summarizes structured prescription drafts and deterministic findings only.",
        "AI explanations do not establish medication safety, drug interactions, or clinical equivalence.",
    ]

    return PrescriptionEvidencePack(
        job_id=job.id,
        job_status=job.status,
        draft_summaries=draft_summaries,
        finding_summaries=finding_summaries,
        uncertainties=list(dict.fromkeys(uncertainties)),
        allowed_evidence_ids=list(dict.fromkeys(allowed_evidence_ids)),
        allowed_finding_ids=list(dict.fromkeys(allowed_finding_ids)),
        allowed_medication_terms=sorted(allowed_terms),
        limitations=limitations,
    )
