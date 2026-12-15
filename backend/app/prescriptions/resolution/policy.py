from __future__ import annotations

from .input_builder import BuiltResolverQuery
from .schemas import PrescriptionResolutionStatus, PrescriptionResolvedCandidate


def apply_prescription_safety_policy(
    *,
    resolver_outcome: str,
    built_query: BuiltResolverQuery,
    candidates: list[PrescriptionResolvedCandidate],
    catalogue_version_id: str | None,
) -> tuple[PrescriptionResolutionStatus, list[str]]:
    """Enforce mandatory Phase 8.4 safety boundaries on Phase 4 resolver outcomes.

    Never propagates 'confirmed_automatically' as a clinician-verified status.
    """
    reasons = list(built_query.uncertainty_reasons)

    if catalogue_version_id is None:
        reasons.append("no_active_published_catalogue_version")
        return "needs_review", list(dict.fromkeys(reasons))

    if not built_query.has_usable_name:
        return "needs_review", list(dict.fromkeys(reasons))

    if resolver_outcome == "rejected":
        reasons.append("matched_rejected_alias")
        return "rejected", list(dict.fromkeys(reasons))

    if resolver_outcome == "unmatched" or not candidates:
        reasons.append("no_defensible_catalogue_candidate")
        return "unmatched", list(dict.fromkeys(reasons))

    top = candidates[0]
    has_mismatch = any(
        d == "mismatch"
        for d in (
            top.dimensions.strength_comparison,
            top.dimensions.dosage_form_comparison,
            top.dimensions.route_comparison,
            top.dimensions.release_comparison,
        )
    )
    if has_mismatch:
        reasons.append("top_candidate_attribute_mismatch")
        return "needs_review", list(dict.fromkeys(reasons))

    if resolver_outcome == "ambiguous":
        reasons.append("multiple_credible_candidates")
        return "ambiguous", list(dict.fromkeys(reasons))

    if resolver_outcome == "confirmed_automatically":
        reasons.append("resolver_auto_confirm_requires_clinician_review")
        if has_mismatch or not built_query.strength:
            return "needs_review", list(dict.fromkeys(reasons))
        return "candidate", list(dict.fromkeys(reasons))

    if has_mismatch or not built_query.strength:
        return "needs_review", list(dict.fromkeys(reasons))

    reasons.append("clinician_identity_verification_required")
    return "candidate", list(dict.fromkeys(reasons))
