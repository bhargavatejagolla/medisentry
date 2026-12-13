from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.medication import ProductAttributeEvidenceRow


@dataclass(frozen=True, slots=True)
class IngredientStrengthSpec:
    ingredient_key: str
    normalized_value: Decimal | None = None
    normalized_unit: str | None = None
    normalized_concentration_value: Decimal | None = None
    normalized_concentration_unit: str | None = None
    is_concentration: bool = False
    verification_status: str = "provisional"


@dataclass(frozen=True, slots=True)
class ProductSnapshot:
    product_id: str
    concept_id: str | None
    ingredients: tuple[IngredientStrengthSpec, ...]
    dosage_form_code: str | None = None
    route_code: str | None = None
    release_characteristic_code: str | None = None
    has_conflicts: bool = False


@dataclass(frozen=True, slots=True)
class ProductComparisonResult:
    outcome: str
    therapeutically_interchangeable: bool = False
    differences: list[str] = field(default_factory=list)
    missing_attributes: list[str] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class AttributeConflictReport:
    product_id: str
    attribute_name: str
    distinct_values: list[str]
    source_names: list[str]


def _strength_signature(spec: IngredientStrengthSpec) -> tuple[bool, Decimal | None, str | None, Decimal | None, str | None] | None:
    if spec.verification_status in ("missing", "unsupported"):
        return None
    if spec.is_concentration:
        if spec.normalized_concentration_value is None or spec.normalized_concentration_unit is None:
            return None
        return (True, None, None, spec.normalized_concentration_value, spec.normalized_concentration_unit)
    if spec.normalized_value is None or spec.normalized_unit is None:
        return None
    return (False, spec.normalized_value, spec.normalized_unit, None, None)


def compare_products(a: ProductSnapshot, b: ProductSnapshot) -> ProductComparisonResult:
    """Deterministic Phase 4.6 product differentiation engine."""
    if a.has_conflicts or b.has_conflicts:
        return ProductComparisonResult(
            outcome="conflicting_attributes",
            differences=["One or both products have unresolved conflicting attribute evidence."],
        )

    ing_a = {i.ingredient_key.strip().lower(): i for i in a.ingredients}
    ing_b = {i.ingredient_key.strip().lower(): i for i in b.ingredients}
    if not ing_a or not ing_b:
        return ProductComparisonResult(
            outcome="insufficient_information",
            missing_attributes=["active_ingredients"],
        )

    keys_a = set(ing_a.keys())
    keys_b = set(ing_b.keys())
    if keys_a != keys_b:
        if keys_a & keys_b:
            return ProductComparisonResult(
                outcome="partial_composition_match",
                differences=[f"Ingredient sets differ: {sorted(keys_a)} vs {sorted(keys_b)}"],
            )
        return ProductComparisonResult(
            outcome="not_equivalent",
            differences=[f"Distinct ingredients: {sorted(keys_a)} vs {sorted(keys_b)}"],
        )

    missing: list[str] = []
    # Check missing/unknown attributes before declaring exact match
    for k in sorted(keys_a):
        sig_a = _strength_signature(ing_a[k])
        sig_b = _strength_signature(ing_b[k])
        if sig_a is None or sig_b is None:
            missing.append(f"strength:{k}")
        elif sig_a != sig_b:
            return ProductComparisonResult(
                outcome="same_ingredients_different_strength",
                differences=[f"Strength/concentration differs for {k}: {sig_a} vs {sig_b}"],
            )

    if not a.route_code or a.route_code == "unknown" or not b.route_code or b.route_code == "unknown":
        missing.append("route")
    elif a.route_code != b.route_code:
        return ProductComparisonResult(
            outcome="same_ingredients_different_route",
            differences=[f"Route differs: {a.route_code} vs {b.route_code}"],
        )

    if not a.dosage_form_code or a.dosage_form_code == "unknown" or not b.dosage_form_code or b.dosage_form_code == "unknown":
        missing.append("dosage_form")
    elif a.dosage_form_code != b.dosage_form_code:
        return ProductComparisonResult(
            outcome="same_ingredients_different_form",
            differences=[f"Dosage form differs: {a.dosage_form_code} vs {b.dosage_form_code}"],
        )

    rel_a = a.release_characteristic_code or "unknown"
    rel_b = b.release_characteristic_code or "unknown"
    if rel_a == "unknown" or rel_b == "unknown":
        if rel_a != rel_b:
            missing.append("release_characteristic")
    elif rel_a != rel_b:
        return ProductComparisonResult(
            outcome="different_release_characteristic",
            differences=[f"Release mechanism differs: {rel_a} vs {rel_b}"],
        )

    if missing:
        return ProductComparisonResult(
            outcome="insufficient_information",
            missing_attributes=missing,
            differences=["Critical formulation attributes are unknown or missing."],
        )

    if a.product_id == b.product_id:
        return ProductComparisonResult(outcome="exact_product_match")

    if a.concept_id is not None and a.concept_id == b.concept_id:
        return ProductComparisonResult(outcome="same_concept")

    return ProductComparisonResult(outcome="same_concept")


def record_attribute_evidence(
    db: Session,
    *,
    product_id: str,
    attribute_name: str,
    raw_value: str | None,
    proposed_canonical_value: str | None,
    source_name: str,
    source_record_id: str | None = None,
    mapping_method: str = "source_asserted",
    verification_status: str = "provisional",
    reviewed_by: str | None = None,
    notes: str | None = None,
) -> ProductAttributeEvidenceRow:
    row = ProductAttributeEvidenceRow(
        id=str(uuid4()),
        product_id=product_id,
        attribute_name=attribute_name,
        raw_value=raw_value,
        proposed_canonical_value=proposed_canonical_value,
        source_name=source_name,
        source_record_id=source_record_id,
        mapping_method=mapping_method,
        verification_status=verification_status,
        reviewed_by=reviewed_by,
        reviewed_at=datetime.now(UTC) if reviewed_by else None,
        notes=notes,
    )
    db.add(row)
    db.flush()
    return row


def detect_attribute_conflicts(db: Session, product_id: str) -> list[AttributeConflictReport]:
    """Detect non-rejected evidence records that disagree on canonical values for a product."""
    rows = list(
        db.scalars(
            select(ProductAttributeEvidenceRow).where(
                ProductAttributeEvidenceRow.product_id == product_id,
                ProductAttributeEvidenceRow.verification_status.not_in(("rejected", "missing")),
            )
        ).all()
    )
    by_attr: dict[str, list[ProductAttributeEvidenceRow]] = {}
    for r in rows:
        if r.proposed_canonical_value:
            by_attr.setdefault(r.attribute_name, []).append(r)

    conflicts: list[AttributeConflictReport] = []
    for attr, items in sorted(by_attr.items()):
        distinct = sorted({i.proposed_canonical_value for i in items if i.proposed_canonical_value})
        if len(distinct) > 1:
            conflicts.append(
                AttributeConflictReport(
                    product_id=product_id,
                    attribute_name=attr,
                    distinct_values=distinct,
                    source_names=sorted({i.source_name for i in items}),
                )
            )
    return conflicts
