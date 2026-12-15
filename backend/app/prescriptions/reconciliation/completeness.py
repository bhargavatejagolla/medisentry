from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from app.db.models import PrescriptionMedicationDraftRow

from .schemas import CompletenessState, ReconciliationFinding

_RULE_VERSION = "8.5.0"
_REQUIRED_CORE_FIELDS = ("medication_name", "strength", "dose", "frequency")
_OPTIONAL_FIELDS = ("route", "duration", "quantity", "instructions")


def _extract_field_states(draft: PrescriptionMedicationDraftRow) -> dict[str, CompletenessState]:
    states: dict[str, CompletenessState] = {}
    parsed_fields: dict[str, Any] = {}
    if draft.bbox_json:
        try:
            payload = json.loads(draft.bbox_json)
            if isinstance(payload, dict) and isinstance(payload.get("fields"), dict):
                parsed_fields = payload["fields"]
        except (ValueError, TypeError):
            parsed_fields = {}

    for fk in _REQUIRED_CORE_FIELDS + _OPTIONAL_FIELDS:
        final_val = getattr(draft, f"final_{fk}", None) if hasattr(draft, f"final_{fk}") else None
        if isinstance(final_val, str) and final_val.strip():
            states[fk] = "present"
            continue
        if fk in parsed_fields and isinstance(parsed_fields[fk], dict):
            st = str(parsed_fields[fk].get("status", "missing"))
            if st == "extracted":
                states[fk] = "present"
            elif st in ("missing", "uncertain", "unreadable", "conflicting", "not_applicable"):
                states[fk] = st  # type: ignore[assignment]
            else:
                states[fk] = "not_assessed"
        else:
            scalar = getattr(draft, fk, None) if hasattr(draft, fk) else None
            states[fk] = "present" if (isinstance(scalar, str) and scalar.strip()) else "missing"
    return states


def evaluate_draft_completeness(draft: PrescriptionMedicationDraftRow) -> list[ReconciliationFinding]:
    """Check required and optional prescription fields without guessing missing values."""
    now_iso = datetime.now(UTC).isoformat()
    states = _extract_field_states(draft)
    findings: list[ReconciliationFinding] = []

    missing_required = [f for f in _REQUIRED_CORE_FIELDS if states[f] == "missing"]
    uncertain_or_unreadable = [
        (f, states[f]) for f in _REQUIRED_CORE_FIELDS + _OPTIONAL_FIELDS if states[f] in ("uncertain", "unreadable")
    ]

    if missing_required:
        findings.append(
            ReconciliationFinding(
                finding_id=str(uuid4()),
                finding_type="incomplete_prescription_fields",
                evidence_status="unresolved_discrepancy",
                clinical_significance="moderate" if "medication_name" in missing_required or "strength" in missing_required else "low",
                review_status="pending_review",
                confidence=None,
                confidence_meaning="Deterministic rule check; no probabilistic confidence.",
                prescription_draft_id=draft.id,
                supporting_record_ids=[draft.id],
                missing_information=missing_required,
                comparison_dimensions={f: states[f] for f in _REQUIRED_CORE_FIELDS},
                rule_id="completeness.required_fields.v1",
                rule_version=_RULE_VERSION,
                explanation=(
                    f"Prescription row {draft.line_index + 1} is missing required fields: "
                    f"{', '.join(missing_required)}. Values were not inferred."
                ),
                created_at=now_iso,
            )
        )

    for field_name, st in uncertain_or_unreadable:
        findings.append(
            ReconciliationFinding(
                finding_id=str(uuid4()),
                finding_type=f"{st}_dosage_information" if field_name in ("strength", "dose", "frequency") else f"{st}_field",
                evidence_status="unresolved_discrepancy",
                clinical_significance="moderate",
                review_status="pending_review",
                confidence=draft.ocr_confidence,
                confidence_meaning="Source OCR confidence for this row; field remains unverified.",
                prescription_draft_id=draft.id,
                supporting_record_ids=[draft.id],
                missing_information=[field_name],
                comparison_dimensions={field_name: st},
                rule_id="completeness.uncertain_or_unreadable.v1",
                rule_version=_RULE_VERSION,
                explanation=(
                    f"Field '{field_name}' on prescription row {draft.line_index + 1} is {st} "
                    f"in source text ({draft.raw_line_text!r}); clinician confirmation is required."
                ),
                created_at=now_iso,
            )
        )

    return findings
