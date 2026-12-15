from __future__ import annotations

import re
from typing import Any

from app.medications.shared_contracts import (
    IdentityConflict,
    IngredientComponent,
    MedicationIdentity,
)

from .abbreviations import AbbreviationResolution, resolve_abbreviation

ENTITY_EXTRACTOR_VERSION = "entity-9.1.0"

_COMBO_SLASH_STRENGTH_RE = re.compile(
    r"(\d+(?:\.\d+)?)\s*(mg|mcg|g|iu|ml)?\s*/\s*(\d+(?:\.\d+)?)\s*(mg|mcg|g|iu|ml)",
    re.IGNORECASE,
)
_SINGLE_STRENGTH_RE = re.compile(
    r"(\d+(?:\.\d+)?)\s*(mg|mcg|g|iu|ml|%)(?:\s*/\s*(\d+(?:\.\d+)?)\s*(ml|l))?",
    re.IGNORECASE,
)
_SALT_RE = re.compile(
    r"\b(hydrochloride|hcl|sodium|potassium|calcium|maleate|tartrate|succinate|fumarate|besylate|monohydrate|dihydrate)\b",
    re.IGNORECASE,
)


def extract_medication_entity(
    raw_text: str,
    *,
    known_ingredients: list[str] | None = None,
    catalogue_version_id: str | None = None,
    source_provenance: str = "prescription_text",
) -> tuple[MedicationIdentity, list[AbbreviationResolution], list[str]]:
    """Extract structured MedicationIdentity from raw text without inferring missing route."""
    cleaned = " ".join(raw_text.strip().split())
    abbreviations: list[AbbreviationResolution] = []
    dosage_form: str | None = None
    route: str | None = None
    release_characteristic: str | None = None

    # Strip leading numbering like "1. "
    body = re.sub(r"^\d+[\.)]\s*", "", cleaned)

    tokens = body.split()
    name_tokens: list[str] = []
    for tok in tokens:
        abbr = resolve_abbreviation(tok, context_text=body)
        if abbr is not None:
            abbreviations.append(abbr)
            if abbr.category == "dosage_form" and dosage_form is None:
                dosage_form = abbr.normalized_value
                continue
            if abbr.category == "route" and route is None:
                route = abbr.normalized_value
                continue
            if abbr.category == "release" and release_characteristic is None:
                release_characteristic = abbr.normalized_value
                continue
        name_tokens.append(tok)

    salt_match = _SALT_RE.search(body)
    salt_form = salt_match.group(1).lower() if salt_match else None

    # Strength / concentration extraction (supporting combo slash e.g. 500 mg/125 mg)
    strength_text: str | None = None
    concentration_text: str | None = None
    ingredients: list[IngredientComponent] = []

    combo_m = _COMBO_SLASH_STRENGTH_RE.search(body)
    if combo_m:
        amt1 = float(combo_m.group(1))
        unit1 = (combo_m.group(2) or combo_m.group(4)).lower()
        amt2 = float(combo_m.group(3))
        unit2 = combo_m.group(4).lower()
        if unit2 in ("ml", "l") and unit1 not in ("ml", "l"):
            concentration_text = f"{amt1:g} {unit1}/{amt2:g} {unit2}"
        else:
            strength_text = f"{amt1:g}/{amt2:g} {unit2}" if unit1 == unit2 else f"{amt1:g} {unit1}/{amt2:g} {unit2}"
            if known_ingredients and len(known_ingredients) >= 2:
                ingredients = [
                    IngredientComponent(
                        name=known_ingredients[0],
                        normalized_name=known_ingredients[0].lower(),
                        amount=amt1,
                        unit=unit1,
                        salt_form=salt_form,
                        provenance="extracted",
                    ),
                    IngredientComponent(
                        name=known_ingredients[1],
                        normalized_name=known_ingredients[1].lower(),
                        amount=amt2,
                        unit=unit2,
                        provenance="extracted",
                    ),
                ]
            else:
                ingredients = [
                    IngredientComponent(name="component_1", normalized_name="component_1", amount=amt1, unit=unit1, provenance="extracted"),
                    IngredientComponent(name="component_2", normalized_name="component_2", amount=amt2, unit=unit2, provenance="extracted"),
                ]
    else:
        single_m = _SINGLE_STRENGTH_RE.search(body)
        if single_m:
            amt = float(single_m.group(1))
            unit = single_m.group(2).lower()
            if single_m.group(3) and single_m.group(4):
                concentration_text = f"{amt:g} {unit}/{float(single_m.group(3)):g} {single_m.group(4).lower()}"
            else:
                strength_text = f"{amt:g} {unit}"
            if known_ingredients:
                ingredients = [
                    IngredientComponent(
                        name=ing,
                        normalized_name=ing.lower(),
                        amount=amt if len(known_ingredients) == 1 else None,
                        unit=unit if len(known_ingredients) == 1 else None,
                        salt_form=salt_form,
                        provenance="extracted",
                    )
                    for ing in known_ingredients
                ]

    # Derive product/brand name text before numeric strength or dash
    name_head = re.split(r"\s-\s|\d", " ".join(name_tokens), maxsplit=1)[0].strip(" -.,:")
    if not ingredients and name_head:
        if "+" in name_head:
            parts = [p.strip() for p in name_head.split("+") if p.strip()]
            ingredients = [
                IngredientComponent(name=p, normalized_name=p.lower(), salt_form=salt_form, provenance="extracted")
                for p in parts
            ]
        elif known_ingredients:
            ingredients = [
                IngredientComponent(name=ing, normalized_name=ing.lower(), salt_form=salt_form, provenance="extracted")
                for ing in known_ingredients
            ]

    missing: list[str] = []
    if not name_head:
        missing.append("product_or_ingredient_name")
    if not strength_text and not concentration_text:
        missing.append("strength_or_concentration")
    if not dosage_form:
        missing.append("dosage_form")
    if not route:
        missing.append("route")
    if not ingredients:
        missing.append("active_ingredients")

    identity = MedicationIdentity(
        brand_name=name_head or None,
        product_name=name_head or None,
        ingredients=ingredients,
        strength_text=strength_text,
        concentration_text=concentration_text,
        dosage_form=dosage_form,
        route=route,
        release_characteristic=release_characteristic,
        catalogue_version_id=catalogue_version_id,
        source_provenance=source_provenance,
        verification_status="normalized" if name_head else "uncertain",
    )
    return identity, abbreviations, missing


def detect_identity_conflicts(a: MedicationIdentity, b: MedicationIdentity) -> list[IdentityConflict]:
    """Detect hard identity conflicts between two MedicationIdentity objects (never auto-merged)."""
    conflicts: list[IdentityConflict] = []

    ing_a = {i.normalized_name for i in a.ingredients if not i.normalized_name.startswith("component_")}
    ing_b = {i.normalized_name for i in b.ingredients if not i.normalized_name.startswith("component_")}
    if ing_a and ing_b and ing_a != ing_b:
        conflicts.append(
            IdentityConflict(
                conflict_type="ingredient_conflict",
                detail=f"Ingredient composition differs: {sorted(ing_a)} vs {sorted(ing_b)}",
                severity="hard_contradiction",
            )
        )
    elif not ing_a or not ing_b:
        conflicts.append(
            IdentityConflict(
                conflict_type="incomplete_composition",
                detail="One or both medication identities lack verified active ingredient composition.",
                severity="warning",
            )
        )

    if a.strength_text and b.strength_text and a.strength_text.lower() != b.strength_text.lower():
        conflicts.append(
            IdentityConflict(
                conflict_type="strength_conflict",
                detail=f"Strength mismatch: {a.strength_text} vs {b.strength_text}",
                severity="hard_contradiction",
            )
        )
    if a.dosage_form and b.dosage_form and a.dosage_form.lower() != b.dosage_form.lower():
        conflicts.append(
            IdentityConflict(
                conflict_type="dosage_form_conflict",
                detail=f"Dosage form mismatch: {a.dosage_form} vs {b.dosage_form}",
                severity="hard_contradiction",
            )
        )
    if a.route and b.route and a.route.lower() != b.route.lower():
        conflicts.append(
            IdentityConflict(
                conflict_type="route_conflict",
                detail=f"Route mismatch: {a.route} vs {b.route}",
                severity="hard_contradiction",
            )
        )
    if (
        a.release_characteristic
        and b.release_characteristic
        and a.release_characteristic.lower() != b.release_characteristic.lower()
    ):
        conflicts.append(
            IdentityConflict(
                conflict_type="release_conflict",
                detail=f"Release characteristic mismatch: {a.release_characteristic} vs {b.release_characteristic}",
                severity="hard_contradiction",
            )
        )
    return conflicts
