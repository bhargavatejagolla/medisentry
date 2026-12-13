"""Phase 5.3 — Advanced Duplicate Therapy Intelligence Engine."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.db.models.medication import (
    MedicationProductRow,
    MedicationSupplementaryProfileRow,
    PatientMedicationRow,
    ProductIngredientStrengthRow,
)
from app.domain.reference import ReferenceData, load_reference
from pathlib import Path
from functools import lru_cache

from .contracts import DuplicateTherapyFinding, ExpandedMedication

_RULE_VERSION = "5.3.0"

_STRENGTH_MG_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(mg|mcg|g)\b", re.IGNORECASE)
_FREQ_MULTIPLIER: dict[str, float] = {
    "od": 1.0,
    "once daily": 1.0,
    "qd": 1.0,
    "hs": 1.0,
    "bd": 2.0,
    "bid": 2.0,
    "twice daily": 2.0,
    "tds": 3.0,
    "tid": 3.0,
    "thrice daily": 3.0,
    "qid": 4.0,
    "four times daily": 4.0,
}

# Conservative adult max daily dose thresholds (mg/day) for deterministic review candidates
_DAILY_CEILING_MG: dict[str, tuple[float, str]] = {
    "paracetamol": (4000.0, "Standard adult maximum paracetamol/acetaminophen ceiling is 4,000 mg/day (lower in hepatic impairment or chronic alcohol use)."),
    "acetaminophen": (4000.0, "Standard adult maximum acetaminophen/paracetamol ceiling is 4,000 mg/day (lower in hepatic impairment or chronic alcohol use)."),
    "ibuprofen": (2400.0, "Prescription adult maximum ibuprofen ceiling is 2,400–3,200 mg/day; OTC limit is 1,200 mg/day."),
    "metformin": (2550.0, "Maximum adult metformin ceiling is 2,550 mg/day (2,000 mg/day for XR), subject to eGFR."),
}

# Known intentional multi-agent combinations within the same therapeutic/broad class
_INTENTIONAL_CLASS_PAIRS: dict[frozenset[str], str] = {
    frozenset(("aspirin", "clopidogrel")): "Dual antiplatelet therapy (DAPT) may be clinically intended after ACS or coronary stenting; confirm indication and planned duration.",
    frozenset(("aspirin", "ticagrelor")): "Dual antiplatelet therapy (DAPT) may be clinically intended after ACS; confirm indication and bleeding risk.",
    frozenset(("aspirin", "prasugrel")): "Dual antiplatelet therapy (DAPT) may be clinically intended after PCI; confirm indication and bleeding risk.",
    frozenset(("furosemide", "spironolactone")): "Loop + potassium-sparing diuretic combination is commonly intentional in heart failure or ascites; monitor electrolytes and renal function.",
}

# Fallback ingredient -> therapeutic class map when product catalogue / CSV lacks class metadata
_INGREDIENT_CLASS_FALLBACK: dict[str, str] = {
    "ibuprofen": "nsaid",
    "diclofenac": "nsaid",
    "naproxen": "nsaid",
    "aceclofenac": "nsaid",
    "ketorolac": "nsaid",
    "atorvastatin": "statin",
    "simvastatin": "statin",
    "rosuvastatin": "statin",
    "enalapril": "ace_inhibitor",
    "ramipril": "ace_inhibitor",
    "lisinopril": "ace_inhibitor",
    "losartan": "arb",
    "telmisartan": "arb",
    "valsartan": "arb",
    "aspirin": "antiplatelet",
    "clopidogrel": "antiplatelet",
    "ticagrelor": "antiplatelet",
    "prasugrel": "antiplatelet",
    "furosemide": "diuretic",
    "spironolactone": "diuretic",
    "hydrochlorothiazide": "diuretic",
    "omeprazole": "ppi",
    "pantoprazole": "ppi",
    "rabeprazole": "ppi",
    "esomeprazole": "ppi",
    "amlodipine": "calcium_channel_blocker",
    "nifedipine": "calcium_channel_blocker",
    "metformin": "biguanide",
    "glimepiride": "sulfonylurea",
    "gliclazide": "sulfonylurea",
    "amoxicillin": "penicillin_antibiotic",
}


@lru_cache
def _get_reference() -> ReferenceData:
    data_dir = Path(__file__).resolve().parents[2] / "data" / "reference"
    return load_reference(data_dir)


def _norm(value: str) -> str:
    return " ".join(value.strip().lower().split())


def _extract_strength_text_and_mg(text: str | None) -> tuple[str | None, float | None]:
    if not text:
        return None, None
    m = _STRENGTH_MG_RE.search(text)
    if not m:
        return None, None
    val = float(m.group(1))
    unit = m.group(2).lower()
    if unit == "g":
        mg = val * 1000.0
    elif unit == "mcg":
        mg = val / 1000.0
    else:
        mg = val
    return f"{m.group(1)} {unit}", mg


def _parse_freq_multiplier(freq: str | None) -> float | None:
    if not freq:
        return None
    f = _norm(freq)
    if f in _FREQ_MULTIPLIER:
        return _FREQ_MULTIPLIER[f]
    m = re.search(r"(\d+)\s*(?:times|x)\s*(?:a\s*)?day", f)
    if m:
        return float(m.group(1))
    return None


@dataclass(frozen=True)
class _MedContext:
    expanded: ExpandedMedication
    strength_text: str | None
    single_dose_mg: float | None
    freq_per_day: float | None
    therapeutic_classes: tuple[str, ...]
    prescriber: str | None
    source: str | None


def _build_med_contexts(
    db: Session,
    expanded_meds: list[ExpandedMedication],
    med_rows: list[PatientMedicationRow] | None,
) -> list[_MedContext]:
    rows_by_id: dict[str, PatientMedicationRow] = {}
    if med_rows:
        for r in med_rows:
            if r.id:
                rows_by_id[str(r.id)] = r

    product_ids = [e.product_id for e in expanded_meds if e.product_id]
    products_by_id: dict[str, MedicationProductRow] = {}
    supp_by_product: dict[str, MedicationSupplementaryProfileRow] = {}
    if product_ids:
        for p in db.scalars(
            select(MedicationProductRow)
            .options(
                joinedload(MedicationProductRow.ingredient_strengths).joinedload(
                    ProductIngredientStrengthRow.ingredient
                )
            )
            .where(MedicationProductRow.id.in_(product_ids))
        ).unique().all():
            products_by_id[str(p.id)] = p
        for sp in db.scalars(
            select(MedicationSupplementaryProfileRow).where(
                MedicationSupplementaryProfileRow.matched_product_id.in_(product_ids)
            )
        ).all():
            if sp.matched_product_id:
                supp_by_product[str(sp.matched_product_id)] = sp

    ref = _get_reference()
    ref_class_by_generic = {
        _norm(m.generic_name): _norm(m.drug_class)
        for m in ref.medications.values()
        if m.generic_name and m.drug_class
    }

    contexts: list[_MedContext] = []
    for exp in expanded_meds:
        if exp.status in ("discontinued", "historical"):
            continue
        row = rows_by_id.get(exp.patient_medication_id or "")
        strength_text: str | None = None
        single_dose_mg: float | None = None
        freq_per_day: float | None = None
        prescriber: str | None = None
        source: str | None = None

        if row is not None:
            prescriber = row.prescribed_by
            source = row.source
            freq_per_day = _parse_freq_multiplier(row.frequency)
            strength_text, single_dose_mg = _extract_strength_text_and_mg(row.dose or row.strength)

        if strength_text is None and exp.product_id and exp.product_id in products_by_id:
            prod = products_by_id[exp.product_id]
            if len(prod.ingredient_strengths) == 1:
                st = prod.ingredient_strengths[0]
                if st.raw_strength_value is not None and st.raw_strength_unit:
                    strength_text, single_dose_mg = _extract_strength_text_and_mg(
                        f"{st.raw_strength_value} {st.raw_strength_unit}"
                    )

        if strength_text is None:
            strength_text, single_dose_mg = _extract_strength_text_and_mg(exp.original_name)

        classes: list[str] = []
        if exp.product_id and exp.product_id in supp_by_product:
            tc = supp_by_product[exp.product_id].therapeutic_class
            if tc and tc.strip():
                classes.append(_norm(tc))
        for ing in exp.ingredients:
            if ing in ref_class_by_generic:
                classes.append(ref_class_by_generic[ing])
            elif ing in _INGREDIENT_CLASS_FALLBACK:
                classes.append(_INGREDIENT_CLASS_FALLBACK[ing])

        contexts.append(
            _MedContext(
                expanded=exp,
                strength_text=strength_text,
                single_dose_mg=single_dose_mg,
                freq_per_day=freq_per_day,
                therapeutic_classes=tuple(dict.fromkeys(classes)),
                prescriber=prescriber,
                source=source,
            )
        )
    return contexts


def evaluate_duplicate_therapies(
    db: Session,
    expanded_meds: list[ExpandedMedication],
    *,
    med_rows: list[PatientMedicationRow] | None = None,
) -> list[DuplicateTherapyFinding]:
    """Detect ingredient, combination-overlap, strength-variant, class, and daily-dose duplicates."""
    contexts = _build_med_contexts(db, expanded_meds, med_rows)
    if len(contexts) < 2:
        return []

    findings: list[DuplicateTherapyFinding] = []
    ingredient_dup_pairs: set[frozenset[int]] = set()

    # 1. Ingredient-based, Brand/Generic, Combination-overlap, Strength comparison & Total Daily Dose
    by_ing: dict[str, list[_MedContext]] = {}
    for ctx in contexts:
        for ing in ctx.expanded.ingredients:
            by_ing.setdefault(ing, []).append(ctx)

    for ing in sorted(by_ing.keys()):
        group = by_ing[ing]
        # Distinct medication entries only (a single combo product never duplicates itself)
        unique_entries: dict[int, _MedContext] = {c.expanded.entry_index: c for c in group}
        if len(unique_entries) < 2:
            continue

        ordered = [unique_entries[k] for k in sorted(unique_entries.keys())]
        for i in range(len(ordered)):
            for j in range(i + 1, len(ordered)):
                ingredient_dup_pairs.add(
                    frozenset((ordered[i].expanded.entry_index, ordered[j].expanded.entry_index))
                )

        has_combo = any(len(c.expanded.ingredients) > 1 for c in ordered)
        strengths = tuple(dict.fromkeys(c.strength_text for c in ordered if c.strength_text))
        distinct_strengths = len(strengths) >= 2

        if has_combo:
            category = "combo_overlap"
            rule_code = "DUP-COMBO-OVERLAP"
            severity = "high"
        elif distinct_strengths:
            category = "same_ingredient_different_strength"
            rule_code = "DUP-ING-STRENGTH-DIFF"
            severity = "high"
        else:
            category = "same_ingredient"
            rule_code = "DUP-ING-EXACT"
            severity = "high"

        med_names = tuple(c.expanded.original_name for c in ordered)
        med_ids = tuple(c.expanded.patient_medication_id or f"entry-{c.expanded.entry_index}" for c in ordered)
        prescribers = tuple(dict.fromkeys(c.prescriber for c in ordered if c.prescriber))
        sources = tuple(dict.fromkeys(c.source for c in ordered if c.source))
        min_conf = min(c.expanded.identity_confidence for c in ordered)
        uncertainty = any(
            c.expanded.is_ambiguous
            or c.expanded.identity_confidence < 0.88
            or c.expanded.resolution_method == "user_supplied_unverified"
            for c in ordered
        )

        # Total daily dose review candidate (only when every entry has dose + frequency)
        est_daily_mg: float | None = None
        daily_limit_mg: float | None = None
        if ing in _DAILY_CEILING_MG and not has_combo:
            if all(c.single_dose_mg is not None and c.freq_per_day is not None for c in ordered):
                est_daily_mg = round(
                    sum((c.single_dose_mg or 0.0) * (c.freq_per_day or 0.0) for c in ordered),
                    2,
                )
                daily_limit_mg = _DAILY_CEILING_MG[ing][0]

        multi_source_note = ""
        if len(prescribers) > 1 or len(sources) > 1:
            multi_source_note = f" Prescribed/recorded across multiple sources ({', '.join(prescribers or sources)})."

        strength_note = f" Detected strengths: {', '.join(strengths)}." if strengths else ""
        explanation = (
            f"Active ingredient '{ing}' appears in {len(ordered)} distinct active entries "
            f"({', '.join(med_names)}).{strength_note}{multi_source_note}"
        )

        findings.append(
            DuplicateTherapyFinding(
                finding_id=f"{rule_code}:{ing}:{'+'.join(str(c.expanded.entry_index) for c in ordered)}",
                duplicate_category=category,
                severity=severity,
                rule_code=rule_code,
                rule_version=_RULE_VERSION,
                shared_ingredient=ing,
                shared_class=ordered[0].therapeutic_classes[0] if ordered[0].therapeutic_classes else None,
                involved_medication_names=med_names,
                involved_medication_ids=med_ids,
                prescribers=prescribers,
                sources=sources,
                strengths_detected=strengths,
                is_intentional_combination_candidate=False,
                intentional_rationale=None,
                estimated_total_daily_mg=est_daily_mg,
                daily_limit_mg=daily_limit_mg,
                identity_confidence=round(min_conf, 4),
                uncertainty=uncertainty,
                suggested_action=(
                    f"Reconcile duplicate '{ing}' therapy across entries; confirm whether one product should be "
                    "discontinued or if a split-dose titration is intended."
                ),
                limitations="Brand/generic and combination expansion depends on resolved medication identity; verify patient adherence and actual schedule.",
                explanation=explanation,
            )
        )

        if est_daily_mg is not None and daily_limit_mg is not None and est_daily_mg > daily_limit_mg:
            findings.append(
                DuplicateTherapyFinding(
                    finding_id=f"DUP-DAILY-DOSE:{ing}:{'+'.join(str(c.expanded.entry_index) for c in ordered)}",
                    duplicate_category="total_daily_dose_review",
                    severity="high",
                    rule_code="DUP-DAILY-DOSE-CEILING",
                    rule_version=_RULE_VERSION,
                    shared_ingredient=ing,
                    shared_class=None,
                    involved_medication_names=med_names,
                    involved_medication_ids=med_ids,
                    prescribers=prescribers,
                    sources=sources,
                    strengths_detected=strengths,
                    is_intentional_combination_candidate=False,
                    intentional_rationale=None,
                    estimated_total_daily_mg=est_daily_mg,
                    daily_limit_mg=daily_limit_mg,
                    identity_confidence=round(min_conf, 4),
                    uncertainty=uncertainty,
                    suggested_action=(
                        f"Estimated cumulative {ing} dose is {est_daily_mg:g} mg/day (exceeds {daily_limit_mg:g} mg/day ceiling). "
                        "Review and consolidate orders immediately."
                    ),
                    limitations=_DAILY_CEILING_MG[ing][1],
                    explanation=(
                        f"Combined active entries for '{ing}' sum to an estimated {est_daily_mg:g} mg/day "
                        f"against a conservative ceiling of {daily_limit_mg:g} mg/day."
                    ),
                )
            )

    # 2. Therapeutic class duplication candidates (distinct ingredients in same class)
    by_class: dict[str, list[_MedContext]] = {}
    for ctx in contexts:
        for cls in ctx.therapeutic_classes:
            by_class.setdefault(cls, []).append(ctx)

    for cls in sorted(by_class.keys()):
        unique_entries = {c.expanded.entry_index: c for c in by_class[cls]}
        if len(unique_entries) < 2:
            continue
        ordered = [unique_entries[k] for k in sorted(unique_entries.keys())]

        # Check pairs that do NOT already share an exact ingredient
        candidate_pairs: list[tuple[_MedContext, _MedContext]] = []
        for i in range(len(ordered)):
            for j in range(i + 1, len(ordered)):
                pair_idx = frozenset((ordered[i].expanded.entry_index, ordered[j].expanded.entry_index))
                if pair_idx not in ingredient_dup_pairs:
                    candidate_pairs.append((ordered[i], ordered[j]))
        if not candidate_pairs:
            continue

        involved_map: dict[int, _MedContext] = {}
        for a, b in candidate_pairs:
            involved_map[a.expanded.entry_index] = a
            involved_map[b.expanded.entry_index] = b
        involved = [involved_map[k] for k in sorted(involved_map.keys())]

        all_ings = frozenset(ing for c in involved for ing in c.expanded.ingredients)
        intentional_rationale: str | None = None
        for pair_ings, rationale in _INTENTIONAL_CLASS_PAIRS.items():
            if pair_ings.issubset(all_ings):
                intentional_rationale = rationale
                break

        is_intentional = intentional_rationale is not None
        med_names = tuple(c.expanded.original_name for c in involved)
        med_ids = tuple(c.expanded.patient_medication_id or f"entry-{c.expanded.entry_index}" for c in involved)
        prescribers = tuple(dict.fromkeys(c.prescriber for c in involved if c.prescriber))
        sources = tuple(dict.fromkeys(c.source for c in involved if c.source))
        strengths = tuple(dict.fromkeys(c.strength_text for c in involved if c.strength_text))
        min_conf = min(c.expanded.identity_confidence for c in involved)
        uncertainty = any(
            c.expanded.is_ambiguous
            or c.expanded.identity_confidence < 0.88
            or c.expanded.resolution_method == "user_supplied_unverified"
            for c in involved
        )

        findings.append(
            DuplicateTherapyFinding(
                finding_id=f"DUP-CLASS:{cls}:{'+'.join(str(c.expanded.entry_index) for c in involved)}",
                duplicate_category="therapeutic_class_candidate",
                severity="low" if is_intentional else "moderate",
                rule_code="DUP-THERAPEUTIC-CLASS",
                rule_version=_RULE_VERSION,
                shared_ingredient=None,
                shared_class=cls,
                involved_medication_names=med_names,
                involved_medication_ids=med_ids,
                prescribers=prescribers,
                sources=sources,
                strengths_detected=strengths,
                is_intentional_combination_candidate=is_intentional,
                intentional_rationale=intentional_rationale,
                estimated_total_daily_mg=None,
                daily_limit_mg=None,
                identity_confidence=round(min_conf, 4),
                uncertainty=uncertainty,
                suggested_action=(
                    intentional_rationale
                    if intentional_rationale
                    else f"Review concurrent '{cls}' agents ({', '.join(med_names)}) to confirm whether dual therapy is intentional or redundant."
                ),
                limitations="Same-class combinations can be clinically intentional in specific indications; clinician review is required.",
                explanation=(
                    f"Multiple active medications ({', '.join(med_names)}) belong to therapeutic class '{cls}'."
                    + (f" {intentional_rationale}" if intentional_rationale else "")
                ),
            )
        )

    return findings
