from __future__ import annotations

from .contracts import ConfidenceBreakdown, MatchMethod, ResolutionOutcome

_AUTO_CONFIRM_METHODS: frozenset[MatchMethod] = frozenset(
    {"exact_product", "exact_concept", "exact_ingredient", "verified_alias"}
)


def compute_confidence_breakdown(
    *,
    text_similarity: float,
    ingredient_compatibility: float,
    strength_compatibility: float,
    formulation_compatibility: float,
    match_method: MatchMethod,
    top_margin: float,
    evidence_completeness: float,
    has_contradictions: bool,
) -> ConfidenceBreakdown:
    """Compute explainable confidence components separate from raw RapidFuzz similarity."""
    alias_bonus = (
        1.0
        if match_method in _AUTO_CONFIRM_METHODS
        else (0.4 if match_method == "fuzzy_candidate" else 0.25)
    )

    # Weighted deterministic calibration score (never exceeding 0.84 for fuzzy/phonetic)
    raw_combined = (
        0.38 * text_similarity
        + 0.20 * ingredient_compatibility
        + 0.16 * strength_compatibility
        + 0.12 * formulation_compatibility
        + 0.14 * alias_bonus
    )
    if has_contradictions:
        raw_combined *= 0.65
    if match_method not in _AUTO_CONFIRM_METHODS:
        raw_combined = min(raw_combined, 0.84)

    calibrated = round(max(0.0, min(1.0, raw_combined)), 4)
    return ConfidenceBreakdown(
        text_similarity=round(text_similarity, 4),
        ingredient_compatibility=round(ingredient_compatibility, 4),
        strength_compatibility=round(strength_compatibility, 4),
        formulation_compatibility=round(formulation_compatibility, 4),
        alias_verification_bonus=round(alias_bonus, 4),
        top_margin=round(max(0.0, top_margin), 4),
        evidence_completeness=round(evidence_completeness, 4),
        has_contradictions=has_contradictions,
        calibrated_confidence=calibrated,
    )


def classify_resolution_outcome(
    *,
    top_method: MatchMethod,
    top_confidence: ConfidenceBreakdown,
    second_confidence: ConfidenceBreakdown | None,
    strength_match: str,
    formulation_match: str,
    rejected_only: bool = False,
) -> ResolutionOutcome:
    """Classify into one of the five Phase 4.9 outcomes."""
    if rejected_only:
        return "rejected"
    if top_method == "unresolved" or top_confidence.calibrated_confidence < 0.55:
        return "unmatched"

    # Ambiguity check: multiple credible candidates with small margin
    if second_confidence is not None:
        margin = top_confidence.calibrated_confidence - second_confidence.calibrated_confidence
        if second_confidence.calibrated_confidence >= 0.70 and margin < 0.08:
            return "ambiguous"

    # Auto-confirmation requires exact/verified evidence + no mismatches/contradictions + clear margin
    if (
        top_method in _AUTO_CONFIRM_METHODS
        and top_confidence.calibrated_confidence >= 0.88
        and not top_confidence.has_contradictions
        and strength_match != "mismatch"
        and formulation_match != "mismatch"
    ):
        return "confirmed_automatically"

    return "candidate"
