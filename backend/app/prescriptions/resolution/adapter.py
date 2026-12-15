from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.db.models import PrescriptionMedicationDraftRow
from app.medications.resolver.contracts import ResolverInput
from app.medications.resolver.service import resolve_medication_against_catalogue

from .candidate_mapper import map_resolved_candidate
from .input_builder import build_resolver_query
from .policy import apply_prescription_safety_policy
from .schemas import PrescriptionResolutionSnapshot


def resolve_prescription_draft(
    db: Session,
    draft: PrescriptionMedicationDraftRow,
    *,
    catalogue_version_id: str | None = None,
    max_candidates: int = 5,
) -> PrescriptionResolutionSnapshot:
    """Resolve a single Phase 8.3 medication draft through the Phase 4 catalogue resolver."""
    built = build_resolver_query(draft)
    now_iso = datetime.now(UTC).isoformat()

    if not built.has_usable_name or not built.query_text:
        status, reasons = apply_prescription_safety_policy(
            resolver_outcome="unmatched",
            built_query=built,
            candidates=[],
            catalogue_version_id=catalogue_version_id or "unchecked",
        )
        return PrescriptionResolutionSnapshot(
            draft_id=draft.id,
            extraction_id=draft.extraction_id,
            catalogue_version_id=catalogue_version_id,
            resolver_input_text=None,
            included_fields=built.included_fields,
            excluded_fields=built.excluded_fields,
            resolver_outcome="not_invoked_uncertain_name",
            prescription_resolution_status=status,
            requires_clinician_review=True,
            review_reasons=reasons,
            top_confidence=None,
            candidates=[],
            resolved_at=now_iso,
            explanation="Medication name is missing, unreadable, or uncertain; identity resolution skipped pending clinician review.",
        )

    res = resolve_medication_against_catalogue(
        db,
        ResolverInput(
            raw_text=built.query_text,
            catalogue_version_id=catalogue_version_id,
            max_candidates=max_candidates,
            include_unverified_aliases=False,
        ),
    )

    mapped = [
        map_resolved_candidate(c, built, parsed_release=res.parsed_release)
        for c in res.candidates
    ]
    rx_status, reasons = apply_prescription_safety_policy(
        resolver_outcome=res.outcome,
        built_query=built,
        candidates=mapped,
        catalogue_version_id=res.catalogue_version_id,
    )
    top_conf = mapped[0].confidence_breakdown.calibrated_confidence if mapped else None

    return PrescriptionResolutionSnapshot(
        draft_id=draft.id,
        extraction_id=draft.extraction_id,
        catalogue_version_id=res.catalogue_version_id,
        resolver_input_text=built.query_text,
        included_fields=built.included_fields,
        excluded_fields=built.excluded_fields,
        resolver_outcome=res.outcome,
        prescription_resolution_status=rx_status,
        requires_clinician_review=True,
        review_reasons=reasons,
        top_confidence=top_conf,
        candidates=mapped,
        resolved_at=now_iso,
        explanation=res.explanation,
    )
