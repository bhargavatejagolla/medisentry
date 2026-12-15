from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from rapidfuzz import fuzz

from app.db.models import PrescriptionMedicationDraftRow

from .schemas import ReconciliationFinding

_RULE_VERSION = "8.5.0"


def detect_duplicate_drafts(
    drafts: list[PrescriptionMedicationDraftRow],
) -> list[ReconciliationFinding]:
    """Detect exact, canonical-identity, and near-duplicate entries within the same prescription.

    Never merges or deletes rows.
    """
    now_iso = datetime.now(UTC).isoformat()
    findings: list[ReconciliationFinding] = []

    for i in range(len(drafts)):
        a = drafts[i]
        a_raw = " ".join(a.raw_line_text.lower().split())
        a_name = (a.final_medication_name or a.medication_name or "").strip().lower()
        a_str = (a.final_strength or a.strength or "").strip().lower()

        for j in range(i + 1, len(drafts)):
            b = drafts[j]
            b_raw = " ".join(b.raw_line_text.lower().split())
            b_name = (b.final_medication_name or b.medication_name or "").strip().lower()
            b_str = (b.final_strength or b.strength or "").strip().lower()

            if a_raw and a_raw == b_raw:
                findings.append(
                    ReconciliationFinding(
                        finding_id=str(uuid4()),
                        finding_type="possible_exact_duplicate",
                        evidence_status="possible_discrepancy",
                        clinical_significance="moderate",
                        review_status="pending_review",
                        confidence=1.0,
                        confidence_meaning="Exact normalized text match between two prescription rows.",
                        prescription_draft_id=b.id,
                        supporting_record_ids=[a.id, b.id],
                        comparison_dimensions={"match_kind": "exact_text"},
                        rule_id="duplicate.exact_text.v1",
                        rule_version=_RULE_VERSION,
                        explanation=(
                            f"Rows {a.line_index + 1} and {b.line_index + 1} contain identical text "
                            f"({a.raw_line_text!r}); confirm whether both entries are intentional."
                        ),
                        created_at=now_iso,
                    )
                )
                continue

            if a.resolved_concept_id and b.resolved_concept_id and a.resolved_concept_id == b.resolved_concept_id:
                same_str = bool(a_str and b_str and a_str == b_str)
                findings.append(
                    ReconciliationFinding(
                        finding_id=str(uuid4()),
                        finding_type="possible_duplicate_identity" if same_str else "possible_same_ingredient_different_strength",
                        evidence_status="possible_discrepancy",
                        clinical_significance="high" if not same_str else "moderate",
                        review_status="pending_review",
                        confidence=None,
                        confidence_meaning="Both rows share a clinician-confirmed concept_id.",
                        prescription_draft_id=b.id,
                        supporting_record_ids=[a.id, b.id],
                        comparison_dimensions={
                            "concept_id": a.resolved_concept_id,
                            "strength_a": a_str or "missing",
                            "strength_b": b_str or "missing",
                        },
                        rule_id="duplicate.verified_identity.v1",
                        rule_version=_RULE_VERSION,
                        explanation=(
                            f"Rows {a.line_index + 1} and {b.line_index + 1} share canonical identity "
                            f"({a_name or a.resolved_concept_id}); verify whether intentional."
                        ),
                        created_at=now_iso,
                    )
                )
                continue

            if a_name and b_name and (a_name == b_name or fuzz.ratio(a_name, b_name) >= 88):
                findings.append(
                    ReconciliationFinding(
                        finding_id=str(uuid4()),
                        finding_type="possible_near_duplicate",
                        evidence_status="observed_difference",
                        clinical_significance="moderate",
                        review_status="pending_review",
                        confidence=round(fuzz.ratio(a_name, b_name) / 100.0, 4),
                        confidence_meaning="String similarity between extracted medication names.",
                        prescription_draft_id=b.id,
                        supporting_record_ids=[a.id, b.id],
                        comparison_dimensions={
                            "name_a": a_name,
                            "name_b": b_name,
                            "strength_a": a_str or "missing",
                            "strength_b": b_str or "missing",
                        },
                        rule_id="duplicate.name_similarity.v1",
                        rule_version=_RULE_VERSION,
                        explanation=(
                            f"Rows {a.line_index + 1} ({a_name}) and {b.line_index + 1} ({b_name}) "
                            "have similar medication names; verify whether duplicate or distinct therapies."
                        ),
                        created_at=now_iso,
                    )
                )

    return findings
