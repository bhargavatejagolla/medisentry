from __future__ import annotations

from app.medications.attributes import resolve_dosage_form, resolve_release_characteristic, resolve_route
from app.medications.resolver.contracts import ResolvedCandidate

from .input_builder import BuiltResolverQuery
from .schemas import (
    CandidateComparisonDimensions,
    ConfidenceBreakdownSchema,
    DimensionComparisonStatus,
    PrescriptionResolvedCandidate,
)


def _compare_single_attr(
    input_val: str | None,
    cand_val: str | None,
    *,
    attr_name: str,
    missing_attrs: list[str],
    differences: list[str],
) -> DimensionComparisonStatus:
    if not input_val:
        missing_attrs.append(f"input_{attr_name}")
        return "missing"
    if not cand_val or cand_val == "unknown":
        missing_attrs.append(f"catalogue_{attr_name}")
        return "missing"
    if input_val.strip().lower() == cand_val.strip().lower():
        return "exact"
    differences.append(f"{attr_name} mismatch: prescription={input_val} vs catalogue={cand_val}")
    return "mismatch"


def map_resolved_candidate(
    cand: ResolvedCandidate,
    built: BuiltResolverQuery,
    *,
    parsed_release: str | None,
) -> PrescriptionResolvedCandidate:
    missing_attrs: list[str] = []
    differences = list(cand.evidence.differences)

    # Strength comparison
    if not built.strength:
        strength_cmp: DimensionComparisonStatus = "missing"
        missing_attrs.append("input_strength")
    elif cand.evidence.strength_match == "exact":
        strength_cmp = "exact"
    elif cand.evidence.strength_match == "compatible":
        strength_cmp = "compatible"
    elif cand.evidence.strength_match == "mismatch":
        strength_cmp = "mismatch"
    else:
        strength_cmp = "missing"
        missing_attrs.append("catalogue_strength")

    # Dosage form comparison (normalize input form to catalogue code)
    input_form_code: str | None = None
    if built.dosage_form:
        df_res = resolve_dosage_form(built.dosage_form, inferred=True)
        input_form_code = None if df_res.code in ("unknown", "unsupported") else df_res.code
    form_cmp = _compare_single_attr(
        input_form_code,
        cand.dosage_form,
        attr_name="dosage_form",
        missing_attrs=missing_attrs,
        differences=differences,
    )

    # Route comparison (only when explicitly extracted from OCR)
    input_route_code: str | None = None
    if built.route:
        rt_res = resolve_route(built.route, inferred=True)
        input_route_code = None if rt_res.code in ("unknown", "unsupported") else rt_res.code
    route_cmp = _compare_single_attr(
        input_route_code,
        cand.route,
        attr_name="route",
        missing_attrs=missing_attrs,
        differences=differences,
    )

    # Release characteristic comparison
    input_rel_code: str | None = None
    if parsed_release and parsed_release != "unknown":
        rel_res = resolve_release_characteristic(parsed_release)
        input_rel_code = None if rel_res.code == "unknown" else rel_res.code
    release_cmp = _compare_single_attr(
        input_rel_code,
        cand.release_characteristic,
        attr_name="release_characteristic",
        missing_attrs=missing_attrs,
        differences=differences,
    )

    # Ingredient composition: Phase 4 resolver does not accept an independent OCR ingredient list
    # or ingredient quantities/proportions, so full composition is never verified here.
    ing_verified = False
    ing_cmp: DimensionComparisonStatus = "unsupported"
    if not cand.ingredients:
        ing_cmp = "missing"
        missing_attrs.append("catalogue_ingredients")
    elif built.generic_name:
        ing_lower = {i.strip().lower() for i in cand.ingredients}
        if built.generic_name.strip().lower() in ing_lower:
            ing_cmp = "partial_ingredient_match"
            if len(cand.ingredients) > 1:
                differences.append(
                    "Combination product contains multiple ingredients; single extracted generic cannot verify full composition."
                )
            else:
                missing_attrs.append("unverified_ingredient_quantities_and_proportions")
        else:
            ing_cmp = "mismatch"
            differences.append(
                f"Extracted generic {built.generic_name!r} not in catalogue ingredients {cand.ingredients}"
            )
    else:
        missing_attrs.append("unverified_ocr_ingredient_composition")

    # Phase 8.4 safety policy: OCR-driven identity candidate matching never establishes
    # therapeutic interchangeability.
    interchangeable = False

    dimensions = CandidateComparisonDimensions(
        name_alias_match=cand.evidence.match_method,
        brand_generic_identity=cand.target_type,
        ingredient_composition=ing_cmp,
        strength_comparison=strength_cmp,
        dosage_form_comparison=form_cmp,
        route_comparison=route_cmp,
        release_comparison=release_cmp,
        catalogue_evidence_status=cand.evidence.alias_verification_status or cand.evidence.source_name,
    )

    cb = cand.confidence
    conf_schema = ConfidenceBreakdownSchema(
        text_similarity=cb.text_similarity,
        ingredient_compatibility=cb.ingredient_compatibility,
        strength_compatibility=cb.strength_compatibility,
        formulation_compatibility=cb.formulation_compatibility,
        alias_verification_bonus=cb.alias_verification_bonus,
        top_margin=cb.top_margin,
        evidence_completeness=cb.evidence_completeness,
        has_contradictions=cb.has_contradictions,
        calibrated_confidence=cb.calibrated_confidence,
    )

    dedup_diffs = list(dict.fromkeys(differences))
    dedup_missing = list(dict.fromkeys(missing_attrs))
    expl = (
        f"Candidate {cand.canonical_name!r} ({cand.target_type}) matched via {cand.evidence.match_method} "
        f"[strength={strength_cmp}, form={form_cmp}, route={route_cmp}, release={release_cmp}]."
    )

    return PrescriptionResolvedCandidate(
        rank=cand.rank,
        target_type=cand.target_type,
        target_id=cand.target_id,
        canonical_name=cand.canonical_name,
        concept_id=cand.concept_id,
        product_id=cand.product_id,
        ingredients=cand.ingredients,
        ingredient_composition_verified=ing_verified,
        dosage_form=cand.dosage_form,
        route=cand.route,
        release_characteristic=cand.release_characteristic,
        catalogue_version_id=cand.catalogue_version_id,
        match_method=cand.evidence.match_method,
        matched_text=cand.evidence.matched_text,
        source_name=cand.evidence.source_name,
        alias_id=cand.evidence.alias_id,
        alias_verification_status=cand.evidence.alias_verification_status,
        text_similarity=cb.text_similarity,
        ranking_score=cand.ranking_score,
        confidence_breakdown=conf_schema,
        dimensions=dimensions,
        differences=dedup_diffs,
        missing_attributes=dedup_missing,
        therapeutically_interchangeable=interchangeable,
        explanation=expl,
    )
