from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from app.db.models import PrescriptionMedicationDraftRow


@dataclass(frozen=True, slots=True)
class BuiltResolverQuery:
    query_text: str | None
    medication_name: str | None
    strength: str | None
    dosage_form: str | None
    route: str | None
    generic_name: str | None
    included_fields: list[str] = field(default_factory=list)
    excluded_fields: dict[str, str] = field(default_factory=dict)
    has_usable_name: bool = False
    uncertainty_reasons: list[str] = field(default_factory=list)


def _load_field_map(draft: PrescriptionMedicationDraftRow) -> dict[str, dict[str, Any]]:
    if not draft.bbox_json:
        return {}
    try:
        payload = json.loads(draft.bbox_json)
    except ValueError:
        return {}
    fields = payload.get("fields")
    return fields if isinstance(fields, dict) else {}


def build_resolver_query(draft: PrescriptionMedicationDraftRow) -> BuiltResolverQuery:
    """Construct ResolverInput text strictly from confirmed/extracted Phase 8.3 fields.

    Never substitutes dose for strength, never infers route from dosage form,
    and never forwards uncertain/unreadable/conflicting medication names.
    """
    field_map = _load_field_map(draft)
    included: list[str] = []
    excluded: dict[str, str] = {}
    uncertainty_reasons: list[str] = []

    def _usable_value(key: str, fallback: str | None) -> str | None:
        if key in field_map and isinstance(field_map[key], dict):
            f_obj = field_map[key]
            st = str(f_obj.get("status", "missing"))
            val = f_obj.get("normalized_value")
            if st == "extracted" and isinstance(val, str) and val.strip():
                included.append(key)
                return val.strip()
            excluded[key] = st
            if st in {"uncertain", "unreadable", "conflicting"}:
                uncertainty_reasons.append(f"{key}_{st}")
            return None
        if fallback and fallback.strip():
            included.append(key)
            return fallback.strip()
        excluded[key] = "missing"
        return None

    med_name = _usable_value("medication_name", draft.medication_name)
    strength = _usable_value("strength", draft.strength)
    dosage_form = _usable_value("dosage_form", draft.dosage_form)
    route = _usable_value("route", draft.route)
    generic_name = _usable_value("generic_name", None)

    if not med_name:
        if "medication_name_missing" not in uncertainty_reasons and "medication_name" not in excluded:
            uncertainty_reasons.append("medication_name_missing")
        elif excluded.get("medication_name") == "missing":
            uncertainty_reasons.append("medication_name_missing")
        return BuiltResolverQuery(
            query_text=None,
            medication_name=None,
            strength=strength,
            dosage_form=dosage_form,
            route=route,
            generic_name=generic_name,
            included_fields=included,
            excluded_fields=excluded,
            has_usable_name=False,
            uncertainty_reasons=uncertainty_reasons,
        )

    if not strength:
        uncertainty_reasons.append(f"strength_{excluded.get('strength', 'missing')}")

    parts = [med_name]
    if strength:
        parts.append(strength)
    if dosage_form:
        parts.append(dosage_form)
    if route:
        parts.append(route)

    return BuiltResolverQuery(
        query_text=" ".join(parts),
        medication_name=med_name,
        strength=strength,
        dosage_form=dosage_form,
        route=route,
        generic_name=generic_name,
        included_fields=included,
        excluded_fields=excluded,
        has_usable_name=True,
        uncertainty_reasons=uncertainty_reasons,
    )
