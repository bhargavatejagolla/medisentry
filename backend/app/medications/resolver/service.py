from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

import jellyfish
from rapidfuzz import fuzz
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload

from app.db.models.medication import (
    DosageFormTermRow,
    MedicationAliasRow,
    MedicationCatalogueVersionRow,
    MedicationConceptRow,
    MedicationIngredientRow,
    MedicationProductRow,
    ProductIngredientStrengthRow,
    ReleaseCharacteristicTermRow,
    RouteTermRow,
)
from app.engine.normalizer import parse_medication_input
from app.medications.aliases import search_aliases
from app.medications.attributes import (
    NormalizedStrength,
    detect_attribute_conflicts,
    normalize_strength,
    parse_strength_expression,
    resolve_dosage_form,
    resolve_release_characteristic,
    resolve_route,
)

from .confidence import classify_resolution_outcome, compute_confidence_breakdown
from .contracts import (
    AdvancedResolutionResult,
    CandidateEvidence,
    MatchMethod,
    ResolutionOutcome,
    ResolvedCandidate,
    ResolverInput,
)


@dataclass
class _RawCandidate:
    target_type: str
    target_id: str
    canonical_name: str
    concept_id: str | None
    product_id: str | None
    ingredients: list[str]
    dosage_form: str | None
    route: str | None
    release_characteristic: str | None
    catalogue_version_id: str | None
    match_method: MatchMethod
    matched_text: str
    source_name: str
    text_similarity: float
    strength_match: str
    strength_score: float
    formulation_match: str
    formulation_score: float
    has_contradictions: bool
    differences: list[str]
    alias_id: str | None = None
    alias_verification_status: str | None = None


def _resolve_active_version_id(db: Session, requested_version_id: str | None) -> tuple[str | None, str | None]:
    """Fail-closed catalogue version resolution."""
    if requested_version_id is not None:
        try:
            UUID(requested_version_id)
        except ValueError:
            return None, f"Catalogue version not found: {requested_version_id}"
        ver = db.get(MedicationCatalogueVersionRow, requested_version_id)
        if ver is None:
            return None, f"Catalogue version not found: {requested_version_id}"
        return ver.id, None

    active = db.scalar(
        select(MedicationCatalogueVersionRow).where(
            MedicationCatalogueVersionRow.is_active.is_(True),
            MedicationCatalogueVersionRow.status == "published",
        )
    )
    if active is None:
        return None, "No active published catalogue version available; specify a catalogue_version_id or publish a version."
    return active.id, None


def _compare_strength(
    parsed_strengths: list[NormalizedStrength],
    strengths: list[ProductIngredientStrengthRow],
) -> tuple[str, float, list[str]]:
    valid_inputs = [s for s in parsed_strengths if s.normalized_value is not None]
    if not valid_inputs:
        return "unspecified", 0.65, []
    if not strengths:
        return "unspecified", 0.55, ["Catalogue product strength is unspecified."]

    matched = 0
    for inp in valid_inputs:
        hit = False
        for s in strengths:
            if inp.parsed.is_concentration and s.is_concentration:
                if (
                    s.normalized_concentration_value == inp.normalized_concentration_value
                    and s.normalized_concentration_unit == inp.normalized_concentration_unit
                ):
                    hit = True
                    break
            elif not inp.parsed.is_concentration and not s.is_concentration:
                if (
                    s.normalized_strength_value == inp.normalized_value
                    and s.normalized_strength_unit == inp.normalized_unit
                ):
                    hit = True
                    break
        if hit:
            matched += 1

    if matched == len(valid_inputs):
        return "exact", 1.0, []
    if matched > 0:
        return "compatible", 0.65, ["Partial strength match for combination ingredients."]
    return (
        "mismatch",
        0.15,
        [f"Input strength {[i.parsed.raw_text for i in valid_inputs]} differs from product strength."],
    )


def _compare_formulation(
    parsed_form: str | None,
    parsed_route: str | None,
    parsed_release: str | None,
    prod_form: str | None,
    prod_route: str | None,
    prod_release: str | None,
) -> tuple[str, float, list[str]]:
    diffs: list[str] = []
    score = 0.70

    if parsed_form and parsed_form != "unknown":
        if not prod_form or prod_form == "unknown":
            diffs.append("Product dosage form is unspecified.")
            score = min(score, 0.60)
        elif parsed_form != prod_form:
            diffs.append(f"Dosage form mismatch: input={parsed_form} vs product={prod_form}.")
            return "mismatch", 0.15, diffs
        else:
            score = 0.95

    if parsed_route and parsed_route != "unknown":
        if not prod_route or prod_route == "unknown":
            diffs.append("Product route is unspecified.")
            score = min(score, 0.60)
        elif parsed_route != prod_route:
            diffs.append(f"Route mismatch: input={parsed_route} vs product={prod_route}.")
            return "mismatch", 0.15, diffs
        else:
            score = max(score, 0.95)

    if parsed_release and parsed_release != "unknown":
        if not prod_release or prod_release == "unknown":
            diffs.append("Product release characteristic is unspecified.")
            score = min(score, 0.60)
        elif parsed_release != prod_release:
            diffs.append(f"Release mismatch: input={parsed_release} vs product={prod_release}.")
            return "mismatch", 0.15, diffs
        else:
            score = 1.0

    if not diffs and (parsed_form or parsed_route or parsed_release):
        return "exact", score, []
    return "unspecified", score, diffs


def resolve_medication_against_catalogue(
    db: Session,
    req: ResolverInput,
) -> AdvancedResolutionResult:
    """Unified Phase 4.8 + 4.9 catalogue-backed medication resolver."""
    parsed = parse_medication_input(req.raw_text)
    norm_query = parsed.normalized_name or req.raw_text.strip().lower()
    version_id, version_err = _resolve_active_version_id(db, req.catalogue_version_id)

    parsed_strengths_norm: list[NormalizedStrength] = []
    if parsed.strength_text:
        for part in parsed.strength_text.split("+"):
            p_str = parse_strength_expression(part.strip())
            if p_str.raw_value is not None:
                parsed_strengths_norm.append(normalize_strength(p_str))

    parsed_form_code: str | None = None
    if parsed.dosage_form_tokens:
        df_res = resolve_dosage_form(parsed.dosage_form_tokens[0], inferred=True)
        if df_res.code not in ("unknown", "unsupported"):
            parsed_form_code = df_res.code

    parsed_route_code: str | None = None
    if parsed.route_tokens:
        rt_res = resolve_route(parsed.route_tokens[0], inferred=True)
        if rt_res.code not in ("unknown", "unsupported"):
            parsed_route_code = rt_res.code

    parsed_rel_code: str | None = None
    if parsed.release_tokens:
        rel_res = resolve_release_characteristic(parsed.release_tokens[0])
        if rel_res.code != "unknown":
            parsed_rel_code = rel_res.code

    if version_err is not None or not norm_query:
        return AdvancedResolutionResult(
            raw_input=req.raw_text,
            normalized_name=norm_query,
            parsed_strength=parsed.strength_text,
            parsed_dosage_form=parsed_form_code,
            parsed_release=parsed_rel_code,
            catalogue_version_id=version_id,
            outcome="unmatched",
            requires_clinician_review=True,
            selected_candidate=None,
            candidates=[],
            explanation=version_err or "Medication input was empty after normalization.",
        )

    # Check if this exact normalized input was explicitly rejected in alias review
    rejected_hit = db.scalar(
        select(MedicationAliasRow).where(
            MedicationAliasRow.normalized_alias == norm_query,
            MedicationAliasRow.verification_status == "rejected",
        )
    )

    forms_map = {r.id: r.code for r in db.scalars(select(DosageFormTermRow)).all()}
    routes_map = {r.id: r.code for r in db.scalars(select(RouteTermRow)).all()}
    rel_map = {r.id: r.code for r in db.scalars(select(ReleaseCharacteristicTermRow)).all()}

    raw_candidates: dict[tuple[str, str], _RawCandidate] = {}

    def _register(cand: _RawCandidate) -> None:
        key = (cand.target_type, cand.target_id)
        existing = raw_candidates.get(key)
        if existing is None or cand.text_similarity > existing.text_similarity:
            raw_candidates[key] = cand

    # 1. Verified (or optional unverified) aliases
    alias_res = search_aliases(
        db,
        req.raw_text,
        catalogue_version_id=version_id,
        include_unverified=req.include_unverified_aliases,
    )
    alias_prod_ids = [c.target_id for c in alias_res.candidates if c.target_type == "product"]
    alias_by_prod = {c.target_id: c for c in alias_res.candidates if c.target_type == "product"}

    # 2. Bounded, indexed product candidate retrieval (no full-table scan)
    tokens = [t for t in norm_query.split() if len(t) >= 2]
    prod_filters = [
        MedicationProductRow.normalized_product_name == norm_query,
        MedicationProductRow.normalized_product_name.like(f"%{norm_query[:4]}%"),
    ]
    for tok in tokens[:3]:
        prod_filters.append(MedicationProductRow.normalized_product_name.like(f"{tok[:2]}%"))
        prod_filters.append(MedicationProductRow.normalized_product_name.like(f"%{tok[:3]}%"))
    if alias_prod_ids:
        prod_filters.append(MedicationProductRow.id.in_(alias_prod_ids))

    prod_stmt = (
        select(MedicationProductRow)
        .options(
            joinedload(MedicationProductRow.concept),
            joinedload(MedicationProductRow.ingredient_strengths).joinedload(
                ProductIngredientStrengthRow.ingredient
            ),
        )
        .where(
            MedicationProductRow.catalogue_version_id == version_id,
            or_(*prod_filters),
        )
        .limit(150)
    )

    products = list(db.scalars(prod_stmt).unique().all())
    q_meta = jellyfish.metaphone(norm_query)

    for prod in products:
        prod_norm = prod.normalized_product_name or prod.product_name.strip().lower()
        # Strip trailing strength/form from product_name too for fair comparison
        prod_parsed_name = parse_medication_input(prod.product_name).normalized_name or prod_norm

        alias_hit = alias_by_prod.get(prod.id)
        if alias_hit is not None:
            method: MatchMethod = "verified_alias"
            sim = 1.0
            matched_text = alias_hit.alias_text
            src_name = alias_hit.source_name
            alias_id = alias_hit.alias_id
            alias_status = alias_hit.verification_status
        elif prod_norm == norm_query or prod_parsed_name == norm_query:
            method = "exact_product"
            sim = 1.0
            matched_text = prod.product_name
            src_name = "catalogue_product"
            alias_id = None
            alias_status = None
        else:
            ratio = max(
                fuzz.ratio(norm_query, prod_parsed_name),
                fuzz.ratio(norm_query, prod_norm),
            )
            p_meta = jellyfish.metaphone(prod_parsed_name)
            phonetic_hit = bool(q_meta and p_meta and q_meta == p_meta)
            if ratio < 70 and not phonetic_hit:
                continue
            method = "fuzzy_candidate" if ratio >= 70 else "phonetic_candidate"
            sim = max(ratio / 100.0, 0.72 if phonetic_hit else 0.0)
            matched_text = prod.product_name
            src_name = "catalogue_product"
            alias_id = None
            alias_status = None

        prod_form = forms_map.get(prod.dosage_form_id or "") or (prod.concept.dosage_form if prod.concept else None)
        prod_route = routes_map.get(prod.route_id or "") or (prod.concept.route if prod.concept else None)
        prod_rel = rel_map.get(prod.release_characteristic_id or "") or (
            prod.concept.release_characteristic if prod.concept else None
        )

        str_match, str_score, str_diffs = _compare_strength(parsed_strengths_norm, prod.ingredient_strengths)
        form_match, form_score, form_diffs = _compare_formulation(
            parsed_form_code, parsed_route_code, parsed_rel_code, prod_form, prod_route, prod_rel
        )
        conflicts = detect_attribute_conflicts(db, prod.id)
        ing_names = [
            s.ingredient.canonical_name if s.ingredient else s.ingredient_id
            for s in sorted(prod.ingredient_strengths, key=lambda x: x.sort_order)
        ]

        _register(
            _RawCandidate(
                target_type="product",
                target_id=prod.id,
                canonical_name=prod.product_name,
                concept_id=prod.concept_id,
                product_id=prod.id,
                ingredients=ing_names,
                dosage_form=prod_form,
                route=prod_route,
                release_characteristic=prod_rel,
                catalogue_version_id=prod.catalogue_version_id,
                match_method=method,
                matched_text=matched_text,
                source_name=src_name,
                text_similarity=sim,
                strength_match=str_match,
                strength_score=str_score,
                formulation_match=form_match,
                formulation_score=form_score,
                has_contradictions=len(conflicts) > 0,
                differences=str_diffs + form_diffs,
                alias_id=alias_id,
                alias_verification_status=alias_status,
            )
        )

    # 3. Bounded ingredient lookup
    ing_filters = [
        MedicationIngredientRow.normalized_name == norm_query,
        MedicationIngredientRow.normalized_name.like(f"{norm_query[:3]}%"),
    ]
    for ing in db.scalars(select(MedicationIngredientRow).where(or_(*ing_filters)).limit(50)).all():
        ing_norm = ing.normalized_name or ing.canonical_name.strip().lower()
        if ing_norm == norm_query:
            method_i: MatchMethod = "exact_ingredient"
            sim_i = 1.0
        else:
            r_i = fuzz.ratio(norm_query, ing_norm)
            if r_i < 78:
                continue
            method_i = "fuzzy_candidate"
            sim_i = r_i / 100.0
        _register(
            _RawCandidate(
                target_type="ingredient",
                target_id=ing.id,
                canonical_name=ing.canonical_name,
                concept_id=None,
                product_id=None,
                ingredients=[ing.canonical_name],
                dosage_form=None,
                route=None,
                release_characteristic=None,
                catalogue_version_id=version_id,
                match_method=method_i,
                matched_text=ing.canonical_name,
                source_name="catalogue_ingredient",
                text_similarity=sim_i,
                strength_match="unspecified",
                strength_score=0.60,
                formulation_match="unspecified",
                formulation_score=0.60,
                has_contradictions=False,
                differences=[],
            )
        )

    if not raw_candidates:
        empty_outcome: ResolutionOutcome = "rejected" if rejected_hit is not None else "unmatched"
        expl = (
            "Input matches a previously rejected alias and was not promoted."
            if rejected_hit is not None
            else f"No defensible match found for {req.raw_text!r} in catalogue version {version_id or 'any'}."
        )
        return AdvancedResolutionResult(
            raw_input=req.raw_text,
            normalized_name=norm_query,
            parsed_strength=parsed.strength_text,
            parsed_dosage_form=parsed_form_code,
            parsed_release=parsed_rel_code,
            catalogue_version_id=version_id,
            outcome=empty_outcome,
            requires_clinician_review=True,
            selected_candidate=None,
            candidates=[],
            explanation=expl,
        )

    # Score & sort deterministically
    preliminary: list[tuple[float, _RawCandidate]] = []
    for rc in raw_candidates.values():
        prelim_score = (
            0.45 * rc.text_similarity
            + 0.25 * rc.strength_score
            + 0.15 * rc.formulation_score
            + (0.15 if rc.match_method in ("exact_product", "verified_alias", "exact_ingredient") else 0.0)
        )
        preliminary.append((prelim_score, rc))

    preliminary.sort(key=lambda x: (-x[0], x[1].canonical_name, x[1].target_id))
    top_prelim = preliminary[: req.max_candidates]

    # Compute calibrated confidence with margin
    top1_score = top_prelim[0][0]
    top2_score = top_prelim[1][0] if len(top_prelim) > 1 else 0.0

    final_candidates: list[ResolvedCandidate] = []
    for idx, (pscore, rc) in enumerate(top_prelim, start=1):
        margin = (pscore - top2_score) if idx == 1 and len(top_prelim) > 1 else (1.0 if len(top_prelim) == 1 else 0.0)
        completeness = 1.0 if (rc.ingredients and rc.dosage_form) else 0.65
        conf = compute_confidence_breakdown(
            text_similarity=rc.text_similarity,
            ingredient_compatibility=1.0 if rc.ingredients else 0.5,
            strength_compatibility=rc.strength_score,
            formulation_compatibility=rc.formulation_score,
            match_method=rc.match_method,
            top_margin=margin,
            evidence_completeness=completeness,
            has_contradictions=rc.has_contradictions,
        )
        final_candidates.append(
            ResolvedCandidate(
                target_type=rc.target_type,
                target_id=rc.target_id,
                canonical_name=rc.canonical_name,
                concept_id=rc.concept_id,
                product_id=rc.product_id,
                ingredients=rc.ingredients,
                dosage_form=rc.dosage_form,
                route=rc.route,
                release_characteristic=rc.release_characteristic,
                catalogue_version_id=rc.catalogue_version_id,
                rank=idx,
                ranking_score=round(pscore, 4),
                confidence=conf,
                evidence=CandidateEvidence(
                    match_method=rc.match_method,
                    matched_text=rc.matched_text,
                    source_name=rc.source_name,
                    alias_id=rc.alias_id,
                    alias_verification_status=rc.alias_verification_status,
                    strength_match=rc.strength_match,
                    formulation_match=rc.formulation_match,
                    differences=rc.differences,
                ),
            )
        )

    top_cand = final_candidates[0]
    second_cand = final_candidates[1] if len(final_candidates) > 1 else None
    outcome = classify_resolution_outcome(
        top_method=top_cand.evidence.match_method,
        top_confidence=top_cand.confidence,
        second_confidence=second_cand.confidence if second_cand else None,
        strength_match=top_cand.evidence.strength_match,
        formulation_match=top_cand.evidence.formulation_match,
    )

    requires_review = outcome != "confirmed_automatically"
    selected = top_cand if outcome == "confirmed_automatically" else None
    expl = (
        f"Outcome={outcome}: matched {top_cand.canonical_name!r} via {top_cand.evidence.match_method} "
        f"(calibrated_confidence={top_cand.confidence.calibrated_confidence:.2f})."
    )
    return AdvancedResolutionResult(
        raw_input=req.raw_text,
        normalized_name=norm_query,
        parsed_strength=parsed.strength_text,
        parsed_dosage_form=parsed_form_code,
        parsed_release=parsed_rel_code,
        catalogue_version_id=version_id,
        outcome=outcome,
        requires_clinician_review=requires_review,
        selected_candidate=selected,
        candidates=final_candidates,
        explanation=expl,
    )
