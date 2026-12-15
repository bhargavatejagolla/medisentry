from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from app.db.models import PrescriptionMedicationDraftRow

from .schemas import ReconciliationFinding

_RULE_VERSION = "8.5.0"


def detect_prescription_contradictions(
    drafts: list[PrescriptionMedicationDraftRow],
) -> list[ReconciliationFinding]:
    """Detect internal row contradictions and cross-row instruction conflicts.

    A missing field is never treated as a contradiction.
    """
    now_iso = datetime.now(UTC).isoformat()
    findings: list[ReconciliationFinding] = []

    for draft in drafts:
        if not draft.bbox_json:
            continue
        try:
            payload = json.loads(draft.bbox_json)
        except (ValueError, TypeError):
            continue
        if not isinstance(payload, dict):
            continue

        if payload.get("association_ambiguous"):
            findings.append(
                ReconciliationFinding(
                    finding_id=str(uuid4()),
                    finding_type="ambiguous_instruction_association",
                    evidence_status="unresolved_discrepancy",
                    clinical_significance="moderate",
                    review_status="pending_review",
                    confidence=draft.extraction_confidence,
                    confidence_meaning="Layout association confidence; competing instruction lines detected.",
                    prescription_draft_id=draft.id,
                    supporting_record_ids=[draft.id],
                    comparison_dimensions={"association_ambiguous": "true"},
                    rule_id="contradiction.ambiguous_association.v1",
                    rule_version=_RULE_VERSION,
                    explanation=(
                        f"Instructions near row {draft.line_index + 1} ({draft.raw_line_text!r}) "
                        "could belong to adjacent rows; verify instruction assignment."
                    ),
                    created_at=now_iso,
                )
            )

        fields = payload.get("fields")
        if not isinstance(fields, dict):
            continue
        for fname, fobj in fields.items():
            if not isinstance(fobj, dict):
                continue
            if fobj.get("status") == "conflicting":
                candidates: list[Any] = fobj.get("conflicting_candidates") or []
                findings.append(
                    ReconciliationFinding(
                        finding_id=str(uuid4()),
                        finding_type=f"conflicting_{fname}",
                        evidence_status="possible_discrepancy",
                        clinical_significance="high" if fname in ("strength", "dose", "frequency") else "moderate",
                        review_status="pending_review",
                        confidence=None,
                        confidence_meaning="Deterministic conflict detection between multiple extracted values.",
                        prescription_draft_id=draft.id,
                        supporting_record_ids=[draft.id],
                        comparison_dimensions={
                            fname: "conflicting",
                            "candidates": "; ".join(str(c) for c in candidates),
                        },
                        rule_id="contradiction.conflicting_field_values.v1",
                        rule_version=_RULE_VERSION,
                        explanation=(
                            f"Multiple conflicting '{fname}' values detected on row {draft.line_index + 1}: "
                            f"{', '.join(str(c) for c in candidates)}."
                        ),
                        created_at=now_iso,
                    )
                )

    # Cross-row contradiction check: same medication name with differing non-missing frequency or strength
    by_name: dict[str, list[PrescriptionMedicationDraftRow]] = {}
    for d in drafts:
        name = (d.final_medication_name or d.medication_name or "").strip().lower()
        if name:
            by_name.setdefault(name, []).append(d)

    for med_name, group in by_name.items():
        if len(group) < 2:
            continue
        freqs = {
            (d.final_frequency or d.frequency or "").strip().lower()
            for d in group
            if (d.final_frequency or d.frequency)
        }
        if len(freqs) > 1:
            findings.append(
                ReconciliationFinding(
                    finding_id=str(uuid4()),
                    finding_type="cross_row_conflicting_frequency",
                    evidence_status="possible_discrepancy",
                    clinical_significance="high",
                    review_status="pending_review",
                    confidence=None,
                    confidence_meaning="Deterministic cross-row instruction comparison.",
                    prescription_draft_id=group[0].id,
                    supporting_record_ids=[d.id for d in group],
                    comparison_dimensions={
                        "medication_name": med_name,
                        "frequencies": "; ".join(sorted(freqs)),
                    },
                    rule_id="contradiction.cross_row_frequency.v1",
                    rule_version=_RULE_VERSION,
                    explanation=(
                        f"Medication '{med_name}' appears multiple times with conflicting frequencies "
                        f"({', '.join(sorted(freqs))}); clinician clarification required."
                    ),
                    created_at=now_iso,
                )
            )

    return findings
