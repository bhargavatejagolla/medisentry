from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.db.models.medication import (
    MedicationConceptIngredientRow,
    MedicationProductRow,
    PatientMedicationRow,
    ProductIngredientStrengthRow,
)
from app.db.models.safety import (
    ClinicalEvidenceRegistryRow,
    ClinicalRuleEvidenceRow,
    ClinicalSourceRow,
    DrugInteractionRuleRow,
)
from app.domain.reference import ReferenceData, load_reference
from app.medications.resolver import ResolverInput, resolve_medication_against_catalogue

from .contracts import ClinicalEvidenceSpec, ExpandedMedication, InteractionFinding


@lru_cache
def _get_reference() -> ReferenceData:
    data_dir = Path(__file__).resolve().parents[2] / "data" / "reference"
    return load_reference(data_dir)


def _norm_ing(name: str) -> str:
    return " ".join(name.strip().lower().split())


def _is_uuid(value: str | None) -> bool:
    if not value:
        return False
    try:
        UUID(str(value))
        return True
    except (ValueError, TypeError):
        return False


def expand_patient_medications(
    db: Session,
    med_rows: list[PatientMedicationRow],
    *,
    catalogue_version_id: str | None = None,
) -> list[ExpandedMedication]:
    """Expand active patient medications into canonical ingredient compositions."""
    expanded: list[ExpandedMedication] = []

    for idx, m in enumerate(med_rows):
        if m.status in ("discontinued", "historical"):
            continue

        ingredients: list[str] = []
        concept_id = m.concept_id
        product_id: str | None = None
        conf = m.resolution_confidence if m.resolution_confidence is not None else 0.0
        method = m.resolution_method or "unresolved"
        is_ambig = bool(m.resolution_ambiguity)

        # 1. Prefer confirmed/linked MedicationConceptIngredientRow
        if concept_id is not None:
            ci_rows = list(
                db.scalars(
                    select(MedicationConceptIngredientRow)
                    .options(joinedload(MedicationConceptIngredientRow.ingredient))
                    .where(
                        MedicationConceptIngredientRow.concept_id == concept_id,
                        MedicationConceptIngredientRow.is_active_ingredient.is_(True),
                    )
                    .order_by(MedicationConceptIngredientRow.sort_order)
                ).all()
            )
            ingredients = [
                _norm_ing(ci.ingredient.canonical_name)
                for ci in ci_rows
                if ci.ingredient is not None
            ]

        # 2. Try ProductIngredientStrengthRow if resolved_med_id is a MedicationProductRow UUID
        if not ingredients and _is_uuid(m.resolved_med_id):
            prod = db.scalar(
                select(MedicationProductRow)
                .options(
                    joinedload(MedicationProductRow.ingredient_strengths).joinedload(
                        ProductIngredientStrengthRow.ingredient
                    )
                )
                .where(MedicationProductRow.id == m.resolved_med_id)
            )
            if prod is not None:
                product_id = prod.id
                concept_id = concept_id or prod.concept_id
                ingredients = [
                    _norm_ing(s.ingredient.canonical_name)
                    for s in sorted(prod.ingredient_strengths, key=lambda x: x.sort_order)
                    if s.ingredient is not None
                ]

        # 3. Fallback to Phase 4.8-4.9 catalogue resolver (keeps ambiguity/uncertainty explicit)
        if not ingredients:
            res = resolve_medication_against_catalogue(
                db,
                ResolverInput(raw_text=m.original_name, catalogue_version_id=catalogue_version_id),
            )
            if res.candidates:
                top = res.candidates[0]
                ingredients = [_norm_ing(i) for i in top.ingredients if i.strip()]
                concept_id = concept_id or top.concept_id
                product_id = product_id or top.product_id
                conf = top.confidence.calibrated_confidence
                method = top.evidence.match_method
                is_ambig = res.outcome in ("ambiguous", "candidate")
            elif m.resolved_med_id:
                ref_entry = _get_reference().medications.get(m.resolved_med_id)
                if ref_entry is not None and ref_entry.generic_name:
                    ingredients = [_norm_ing(ref_entry.generic_name)]
                    conf = m.resolution_confidence if m.resolution_confidence is not None else 0.9
                    method = m.resolution_method or "reference_by_id"
                    is_ambig = False
            elif m.normalized_name:
                ingredients = [_norm_ing(m.normalized_name)]
                conf = m.resolution_confidence if m.resolution_confidence is not None else 0.85
                method = m.resolution_method or "normalized_name_fallback"
                is_ambig = False

        expanded.append(
            ExpandedMedication(
                entry_index=idx,
                patient_medication_id=m.id,
                original_name=m.original_name,
                status=m.status,
                concept_id=concept_id,
                product_id=product_id,
                ingredients=tuple(dict.fromkeys(ingredients)),
                identity_confidence=round(conf, 4),
                is_unresolved=len(ingredients) == 0,
                is_ambiguous=is_ambig,
                resolution_method=method,
            )
        )

    return expanded


def _load_approved_rule_evidence(db: Session, rule_ids: list[str]) -> dict[str, list[ClinicalEvidenceSpec]]:
    if not rule_ids:
        return {}
    stmt = (
        select(ClinicalRuleEvidenceRow.rule_id, ClinicalEvidenceRegistryRow)
        .join(ClinicalEvidenceRegistryRow, ClinicalRuleEvidenceRow.evidence_id == ClinicalEvidenceRegistryRow.id)
        .join(ClinicalSourceRow, ClinicalEvidenceRegistryRow.source_id == ClinicalSourceRow.id)
        .options(joinedload(ClinicalEvidenceRegistryRow.source))
        .where(
            ClinicalRuleEvidenceRow.rule_id.in_(rule_ids),
            ClinicalEvidenceRegistryRow.review_status == "approved",
            ClinicalSourceRow.review_status == "approved",
        )
    )
    out: dict[str, list[ClinicalEvidenceSpec]] = {}
    for rid, ev in db.execute(stmt).all():
        out.setdefault(rid, []).append(
            ClinicalEvidenceSpec(
                evidence_id=ev.id,
                evidence_code=ev.evidence_code,
                source_id=ev.source_id,
                source_name=ev.source.source_name if ev.source else ev.source_id,
                locator=ev.locator,
                summary_text=ev.summary_text,
                evidence_quality=ev.evidence_quality,
                applicable_concepts=json.loads(ev.applicable_concepts_json or "[]"),
                limitations=ev.limitations,
                effective_date=ev.effective_date,
                review_status=ev.review_status,
                source_version=ev.source.publication_version if ev.source else None,
            )
        )
    return out


def evaluate_ingredient_interactions(
    db: Session,
    expanded_meds: list[ExpandedMedication],
) -> list[InteractionFinding]:
    """Evaluate ingredient-level interactions across DISTINCT active medication entries."""
    # Map each active ingredient to the entries containing it (combination components stay together in 1 entry)
    entries_by_ing: dict[str, list[ExpandedMedication]] = {}
    for med in expanded_meds:
        for ing in med.ingredients:
            entries_by_ing.setdefault(ing, []).append(med)

    active_ings = sorted(entries_by_ing.keys())
    if len(active_ings) < 2:
        return []

    rules = list(
        db.scalars(
            select(DrugInteractionRuleRow)
            .options(joinedload(DrugInteractionRuleRow.rule))
            .where(
                DrugInteractionRuleRow.evidence_status.in_(("approved", "conflicting")),
                DrugInteractionRuleRow.ingredient_a_key.in_(active_ings),
                DrugInteractionRuleRow.ingredient_b_key.in_(active_ings),
            )
        ).all()
    )
    if not rules:
        return []

    evidence_by_rule = _load_approved_rule_evidence(db, [r.rule_id for r in rules])
    dedup: dict[tuple[str, frozenset[str]], InteractionFinding] = {}

    for ddi in rules:
        if ddi.rule is None or ddi.rule.status != "approved":
            continue
        extra_ings = tuple(_norm_ing(x) for x in json.loads(ddi.additional_ingredients_json or "[]") if x)
        rule_ings = {ddi.ingredient_a_key, ddi.ingredient_b_key, *extra_ings}
        raw_ev_list = evidence_by_rule.get(ddi.rule_id, [])
        ev_list = [
            ev
            for ev in raw_ev_list
            if ev.applicable_concepts and any(_norm_ing(c) in rule_ings for c in ev.applicable_concepts)
        ]
        # Completion gate: rules without approved, applicable evidence cannot produce authoritative findings
        if not ev_list:
            continue

        if any(x not in entries_by_ing for x in extra_ings):
            continue

        # Ensure ingredient_a and ingredient_b appear in at least two DISTINCT medication entries
        entries_a = entries_by_ing[ddi.ingredient_a_key]
        entries_b = entries_by_ing[ddi.ingredient_b_key]
        distinct_pairs = [
            (ea, eb)
            for ea in entries_a
            for eb in entries_b
            if ea.entry_index != eb.entry_index
        ]
        if not distinct_pairs:
            # Same combination product containing both ingredients -> not a cross-entry interaction
            continue

        involved_entries: dict[int, ExpandedMedication] = {}
        for ea, eb in distinct_pairs:
            involved_entries[ea.entry_index] = ea
            involved_entries[eb.entry_index] = eb
        for x in extra_ings:
            for ex in entries_by_ing[x]:
                involved_entries[ex.entry_index] = ex

        involved_list = [involved_entries[k] for k in sorted(involved_entries.keys())]
        med_names = tuple(m.original_name for m in involved_list)
        med_ids = tuple(m.patient_medication_id or f"entry-{m.entry_index}" for m in involved_list)
        min_conf = min(m.identity_confidence for m in involved_list)
        uncertainty = any(
            m.is_ambiguous
            or m.identity_confidence < 0.88
            or m.resolution_method == "user_supplied_unverified"
            for m in involved_list
        )
        best_quality = ev_list[0].evidence_quality

        ing_set = frozenset([ddi.ingredient_a_key, ddi.ingredient_b_key, *extra_ings])
        key = (ddi.rule.rule_code, ing_set)
        if key in dedup:
            continue

        explanation = (
            f"Ingredient interaction detected between {ddi.ingredient_a_key} and {ddi.ingredient_b_key} "
            f"(from {', '.join(med_names)}). "
            f"{ddi.mechanism or 'Supported by governed clinical evidence.'}"
        )
        limitations = (
            f"{ddi.limitations} "
            f"Identity confidence: {min_conf:.2f}. Medication list may be incomplete; clinician decides."
        ).strip()

        dedup[key] = InteractionFinding(
            rule_id=ddi.rule.id,
            rule_code=ddi.rule.rule_code,
            rule_version=ddi.rule.version,
            ingredient_a=ddi.ingredient_a_key,
            ingredient_b=ddi.ingredient_b_key,
            additional_ingredients=extra_ings,
            involved_medication_names=med_names,
            involved_medication_ids=med_ids,
            severity=ddi.severity,
            clinical_significance=ddi.clinical_significance,
            mechanism=ddi.mechanism,
            evidence_quality=best_quality,
            identity_confidence=min_conf,
            uncertainty=uncertainty,
            has_conflicting_evidence=ddi.evidence_status == "conflicting",
            suggested_action=ddi.suggested_action,
            limitations=limitations,
            explanation=explanation,
            evidence_records=ev_list,
        )

    return list(dedup.values())
