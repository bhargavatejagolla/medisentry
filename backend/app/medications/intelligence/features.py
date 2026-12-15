from __future__ import annotations

from dataclasses import dataclass

from rapidfuzz import fuzz

from app.medications.entities import detect_identity_conflicts, extract_medication_entity
from app.medications.shared_contracts import MedicationIdentity

FEATURE_VERSION = "feat-9.2.0"

FEATURE_NAMES: tuple[str, ...] = (
    "fuzz_ratio",
    "token_sort_ratio",
    "exact_name_match",
    "ingredient_jaccard",
    "exact_ingredient_match",
    "strength_match",
    "strength_mismatch",
    "form_match",
    "form_mismatch",
    "route_match",
    "release_mismatch",
    "missing_attr_ratio",
)


@dataclass(frozen=True, slots=True)
class CandidateFeatureVector:
    values: tuple[float, ...]
    contradiction_flags: list[str]
    missing_attributes: list[str]


def extract_pair_features(
    query_identity: MedicationIdentity,
    query_raw: str,
    candidate_identity: MedicationIdentity,
    candidate_label: str,
) -> CandidateFeatureVector:
    """Extract reproducible structured ranking features without turning missing attributes into matches."""
    q_name = (query_identity.product_name or query_raw).strip().lower()
    c_name = (candidate_identity.product_name or candidate_label).strip().lower()

    fuzz_ratio = fuzz.ratio(q_name, c_name) / 100.0 if (q_name and c_name) else 0.0
    token_sort = fuzz.token_sort_ratio(q_name, c_name) / 100.0 if (q_name and c_name) else 0.0
    exact_name = 1.0 if (q_name and c_name and q_name == c_name) else 0.0

    ing_q = {i.normalized_name for i in query_identity.ingredients if not i.normalized_name.startswith("component_")}
    ing_c = {i.normalized_name for i in candidate_identity.ingredients if not i.normalized_name.startswith("component_")}
    if ing_q and ing_c:
        jaccard = len(ing_q & ing_c) / len(ing_q | ing_c)
        exact_ing = 1.0 if ing_q == ing_c else 0.0
    else:
        jaccard = 0.0
        exact_ing = 0.0

    qs = (query_identity.strength_text or "").lower()
    cs = (candidate_identity.strength_text or "").lower()
    strength_match = 1.0 if (qs and cs and qs == cs) else 0.0
    strength_mismatch = 1.0 if (qs and cs and qs != cs) else 0.0

    qf = (query_identity.dosage_form or "").lower()
    cf = (candidate_identity.dosage_form or "").lower()
    form_match = 1.0 if (qf and cf and qf == cf) else 0.0
    form_mismatch = 1.0 if (qf and cf and qf != cf) else 0.0

    qr = (query_identity.route or "").lower()
    cr = (candidate_identity.route or "").lower()
    route_match = 1.0 if (qr and cr and qr == cr) else 0.0

    qrel = (query_identity.release_characteristic or "").lower()
    crel = (candidate_identity.release_characteristic or "").lower()
    release_mismatch = 1.0 if (qrel and crel and qrel != crel) else 0.0

    conflicts = detect_identity_conflicts(query_identity, candidate_identity)
    contradiction_flags = [str(c.conflict_type) for c in conflicts if c.severity == "hard_contradiction"]

    missing: list[str] = []
    if not qs:
        missing.append("strength")
    if not qf:
        missing.append("dosage_form")
    if not qr:
        missing.append("route")
    if not ing_q:
        missing.append("active_ingredients")
    missing_ratio = len(missing) / 4.0

    vec = (
        round(fuzz_ratio, 4),
        round(token_sort, 4),
        exact_name,
        round(jaccard, 4),
        exact_ing,
        strength_match,
        strength_mismatch,
        form_match,
        form_mismatch,
        route_match,
        release_mismatch,
        round(missing_ratio, 4),
    )
    return CandidateFeatureVector(values=vec, contradiction_flags=contradiction_flags, missing_attributes=missing)


def extract_features_from_text(
    query_text: str,
    candidate_text: str,
    *,
    query_ingredients: list[str] | None = None,
    candidate_ingredients: list[str] | None = None,
) -> CandidateFeatureVector:
    q_id, _, _ = extract_medication_entity(query_text, known_ingredients=query_ingredients)
    c_id, _, _ = extract_medication_entity(candidate_text, known_ingredients=candidate_ingredients)
    return extract_pair_features(q_id, query_text, c_id, candidate_text)
