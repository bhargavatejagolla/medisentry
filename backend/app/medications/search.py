from __future__ import annotations

import json
from typing import Any

from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.db.models.medication import (
    DosageFormTermRow,
    MedicationAliasRow,
    MedicationConceptIngredientRow,
    MedicationConceptRow,
    MedicationIngredientRow,
    MedicationProductRow,
    MedicationSupplementaryProfileRow,
    ProductIngredientStrengthRow,
    ReleaseCharacteristicTermRow,
    RouteTermRow,
)
from app.engine.normalizer import parse_medication_input
from app.medications.aliases import search_aliases
from app.medications.attributes import (
    IngredientStrengthSpec,
    ProductComparisonResult,
    ProductSnapshot,
    compare_products,
    detect_attribute_conflicts,
)
from app.medications.ingestion.adapters.drugsetu_live import DrugSetuLiveAdapter


def _load_term_maps(
    db: Session,
) -> tuple[dict[str, str], dict[str, str], dict[str, str]]:
    forms = {r.id: r.code for r in db.scalars(select(DosageFormTermRow)).all()}
    routes = {r.id: r.code for r in db.scalars(select(RouteTermRow)).all()}
    releases = {r.id: r.code for r in db.scalars(select(ReleaseCharacteristicTermRow)).all()}
    return forms, routes, releases


def _serialize_strength(s: ProductIngredientStrengthRow, ing_name: str) -> dict[str, Any]:
    return {
        "ingredient_id": s.ingredient_id,
        "ingredient_name": ing_name,
        "raw_strength_text": s.raw_strength_text,
        "raw_strength_value": str(s.raw_strength_value) if s.raw_strength_value is not None else None,
        "raw_strength_unit": s.raw_strength_unit,
        "normalized_strength_value": str(s.normalized_strength_value)
        if s.normalized_strength_value is not None
        else None,
        "normalized_strength_unit": s.normalized_strength_unit,
        "denominator_value": str(s.denominator_value) if s.denominator_value is not None else None,
        "denominator_unit": s.denominator_unit,
        "normalized_concentration_value": str(s.normalized_concentration_value)
        if s.normalized_concentration_value is not None
        else None,
        "normalized_concentration_unit": s.normalized_concentration_unit,
        "strength_basis": s.strength_basis,
        "is_concentration": s.is_concentration,
        "verification_status": s.verification_status,
    }


def search_medication_catalogue(
    db: Session,
    query: str,
    *,
    limit: int = 20,
    offset: int = 0,
    catalogue_version_id: str | None = None,
    include_live_lookup: bool = False,
) -> dict[str, Any]:
    """Two-stage indexed search across canonical products, concepts, ingredients, verified aliases, and supplementary 248K profiles."""
    parsed = parse_medication_input(query)
    norm = parsed.normalized_name or query.strip().lower()
    if not norm:
        return {
            "query": query,
            "normalized_query": "",
            "catalogue_version_id": catalogue_version_id,
            "total": 0,
            "items": [],
            "concepts": [],
            "ingredients": [],
            "supplementary_matches": [],
            "live_lookup": None,
        }

    like_prefix = f"{norm}%"
    like_contains = f"%{norm}%"

    # Stage 1a: Exact & verified alias product IDs
    alias_hits = search_aliases(
        db,
        query,
        catalogue_version_id=catalogue_version_id,
        include_unverified=False,
    )
    alias_product_ids = [c.target_id for c in alias_hits.candidates if c.target_type == "product"]

    # Stage 1b: Indexed product search (exact -> prefix -> substring)
    rank_expr = case(
        (MedicationProductRow.normalized_product_name == norm, 0),
        (MedicationProductRow.normalized_product_name.like(like_prefix), 1),
        else_=2,
    )
    filters = [
        MedicationProductRow.normalized_product_name.like(like_contains),
        func.lower(MedicationProductRow.product_name).like(f"%{query.strip().lower()}%"),
    ]
    if alias_product_ids:
        filters.append(MedicationProductRow.id.in_(alias_product_ids))

    prod_stmt = (
        select(MedicationProductRow)
        .options(
            joinedload(MedicationProductRow.concept),
            joinedload(MedicationProductRow.ingredient_strengths).joinedload(
                ProductIngredientStrengthRow.ingredient
            ),
        )
        .where(or_(*filters))
    )
    if catalogue_version_id is not None:
        prod_stmt = prod_stmt.where(MedicationProductRow.catalogue_version_id == catalogue_version_id)

    products = list(
        db.scalars(
            prod_stmt.order_by(rank_expr, MedicationProductRow.product_name)
            .offset(offset)
            .limit(limit)
        )
        .unique()
        .all()
    )

    forms, routes, releases = _load_term_maps(db)
    items: list[dict[str, Any]] = []
    for prod in products:
        items.append(
            {
                "product_id": prod.id,
                "concept_id": prod.concept_id,
                "product_name": prod.product_name,
                "manufacturer": prod.manufacturer,
                "product_status": prod.product_status,
                "is_brand": prod.is_brand,
                "dosage_form": forms.get(prod.dosage_form_id or "") or (prod.concept.dosage_form if prod.concept else None),
                "route": routes.get(prod.route_id or "") or (prod.concept.route if prod.concept else None),
                "release_characteristic": releases.get(prod.release_characteristic_id or "") or "unknown",
                "attribute_completeness_status": prod.attribute_completeness_status,
                "ingredients": [
                    _serialize_strength(s, s.ingredient.canonical_name if s.ingredient else s.ingredient_id)
                    for s in sorted(prod.ingredient_strengths, key=lambda x: x.sort_order)
                ],
                "matched_via": "verified_alias" if prod.id in alias_product_ids else "catalogue_index",
            }
        )

    # Stage 1c: Supplementary 248K matches (for unmatched/additional candidate discovery)
    supp_rows = list(
        db.scalars(
            select(MedicationSupplementaryProfileRow)
            .where(
                or_(
                    MedicationSupplementaryProfileRow.normalized_name.like(like_contains),
                    func.lower(MedicationSupplementaryProfileRow.raw_name).like(f"%{query.strip().lower()}%"),
                )
            )
            .limit(min(limit, 10))
        ).all()
    )
    supp_items = [
        {
            "supplementary_id": s.id,
            "raw_name": s.raw_name,
            "matched_product_id": s.matched_product_id,
            "match_status": s.match_status,
            "therapeutic_class": s.therapeutic_class,
            "chemical_class": s.chemical_class,
            "uses": json.loads(s.uses_json or "[]"),
            "disclaimer": s.disclaimer,
        }
        for s in supp_rows
    ]

    live_lookup_payload: dict[str, Any] | None = None
    if include_live_lookup and not items:
        live = DrugSetuLiveAdapter().search(query, limit=min(limit, 10))
        live_lookup_payload = {
            "source_name": live.source_name,
            "available": live.available,
            "error_message": live.error_message,
            "disclaimer": live.disclaimer,
            "items": [
                {
                    "source_record_id": i.source_record_id,
                    "brand_name": i.brand_name,
                    "generic_name": i.generic_name,
                    "salt_composition": i.salt_composition,
                    "manufacturer_name": i.manufacturer_name,
                    "pack_size": i.pack_size,
                    "price_inr": i.price_inr,
                }
                for i in live.items
            ],
        }

    # Stage 1b-2: Unified concept & ingredient matches
    concept_stmt = select(MedicationConceptRow).where(
        or_(
            MedicationConceptRow.normalized_name.like(like_contains),
            func.lower(MedicationConceptRow.concept_name).like(f"%{query.strip().lower()}%"),
        )
    )
    if catalogue_version_id is not None:
        concept_stmt = concept_stmt.where(MedicationConceptRow.catalogue_version_id == catalogue_version_id)
    concepts = [
        {
            "concept_id": c.id,
            "concept_name": c.concept_name,
            "strength_text": c.strength_text,
            "dosage_form": c.dosage_form,
            "route": c.route,
            "catalogue_version_id": c.catalogue_version_id,
        }
        for c in db.scalars(concept_stmt.limit(min(limit, 10))).all()
    ]

    ingredients = [
        {
            "ingredient_id": ing.id,
            "canonical_name": ing.canonical_name,
            "drug_class": ing.drug_class,
            "renal_adjustment_flag": ing.renal_adjustment_flag,
            "pregnancy_category": ing.pregnancy_category,
        }
        for ing in db.scalars(
            select(MedicationIngredientRow)
            .where(
                or_(
                    MedicationIngredientRow.normalized_name.like(like_contains),
                    func.lower(MedicationIngredientRow.canonical_name).like(f"%{query.strip().lower()}%"),
                )
            )
            .limit(min(limit, 10))
        ).all()
    ]

    return {
        "query": query,
        "normalized_query": norm,
        "catalogue_version_id": catalogue_version_id,
        "parsed_attributes": {
            "strength_text": parsed.strength_text,
            "dosage_form_tokens": list(parsed.dosage_form_tokens),
            "route_tokens": list(parsed.route_tokens),
            "release_tokens": list(parsed.release_tokens),
        },
        "total": len(items),
        "items": items,
        "concepts": concepts,
        "ingredients": ingredients,
        "supplementary_matches": supp_items,
        "live_lookup": live_lookup_payload,
    }


def get_medication_detail(db: Session, product_id: str) -> dict[str, Any] | None:
    prod = db.scalar(
        select(MedicationProductRow)
        .options(
            joinedload(MedicationProductRow.concept),
            joinedload(MedicationProductRow.ingredient_strengths).joinedload(
                ProductIngredientStrengthRow.ingredient
            ),
        )
        .where(MedicationProductRow.id == product_id)
    )
    if prod is None:
        return None
    forms, routes, releases = _load_term_maps(db)
    aliases = list(
        db.scalars(
            select(MedicationAliasRow).where(
                MedicationAliasRow.product_id == product_id,
                MedicationAliasRow.verification_status.in_(("verified", "provisional")),
            )
        ).all()
    )
    conflicts = detect_attribute_conflicts(db, product_id)
    return {
        "product_id": prod.id,
        "concept_id": prod.concept_id,
        "product_name": prod.product_name,
        "manufacturer": prod.manufacturer,
        "packaging_description": prod.packaging_description,
        "product_status": prod.product_status,
        "is_brand": prod.is_brand,
        "catalogue_version_id": prod.catalogue_version_id,
        "dosage_form": forms.get(prod.dosage_form_id or "") or (prod.concept.dosage_form if prod.concept else None),
        "route": routes.get(prod.route_id or "") or (prod.concept.route if prod.concept else None),
        "release_characteristic": releases.get(prod.release_characteristic_id or "") or "unknown",
        "attribute_completeness_status": prod.attribute_completeness_status,
        "has_attribute_conflicts": len(conflicts) > 0,
        "ingredients": [
            _serialize_strength(s, s.ingredient.canonical_name if s.ingredient else s.ingredient_id)
            for s in sorted(prod.ingredient_strengths, key=lambda x: x.sort_order)
        ],
        "aliases": [
            {
                "alias_id": a.id,
                "alias_text": a.alias_text,
                "alias_type": a.alias_type,
                "verification_status": a.verification_status,
                "source_name": a.source_name,
            }
            for a in aliases
        ],
    }


def get_medication_ingredients(db: Session, product_id: str) -> dict[str, Any] | None:
    prod = db.scalar(
        select(MedicationProductRow)
        .options(
            joinedload(MedicationProductRow.ingredient_strengths).joinedload(
                ProductIngredientStrengthRow.ingredient
            )
        )
        .where(MedicationProductRow.id == product_id)
    )
    if prod is None:
        return None
    strengths = [
        _serialize_strength(s, s.ingredient.canonical_name if s.ingredient else s.ingredient_id)
        for s in sorted(prod.ingredient_strengths, key=lambda x: x.sort_order)
    ]
    if not strengths and prod.concept_id:
        concept_ings = list(
            db.scalars(
                select(MedicationConceptIngredientRow)
                .options(joinedload(MedicationConceptIngredientRow.ingredient))
                .where(MedicationConceptIngredientRow.concept_id == prod.concept_id)
                .order_by(MedicationConceptIngredientRow.sort_order)
            ).all()
        )
        strengths = [
            {
                "ingredient_id": ci.ingredient_id,
                "ingredient_name": ci.ingredient.canonical_name if ci.ingredient else ci.ingredient_id,
                "raw_strength_text": ci.amount_text,
                "verification_status": "provisional",
            }
            for ci in concept_ings
        ]
    return {"product_id": prod.id, "product_name": prod.product_name, "ingredients": strengths}


def get_medication_candidates(db: Session, product_id: str) -> dict[str, Any] | None:
    prod = db.get(MedicationProductRow, product_id)
    if prod is None:
        return None
    supps = list(
        db.scalars(
            select(MedicationSupplementaryProfileRow).where(
                MedicationSupplementaryProfileRow.matched_product_id == product_id
            )
        ).all()
    )
    candidates: list[str] = []
    for s in supps:
        for name in json.loads(s.substitutes_json or "[]"):
            if name not in candidates:
                candidates.append(name)
    return {
        "product_id": prod.id,
        "product_name": prod.product_name,
        "substitute_name_candidates": candidates,
        "clinically_approved_substitution": False,
        "disclaimer": "Substitute names are unverified 248K dataset candidates for investigation only; they do not establish therapeutic equivalence.",
    }


def get_medication_classifications(db: Session, product_id: str) -> dict[str, Any] | None:
    prod = db.get(MedicationProductRow, product_id)
    if prod is None:
        return None
    supps = list(
        db.scalars(
            select(MedicationSupplementaryProfileRow).where(
                MedicationSupplementaryProfileRow.matched_product_id == product_id
            )
        ).all()
    )
    return {
        "product_id": prod.id,
        "product_name": prod.product_name,
        "classifications": [
            {
                "source_name": s.source_name,
                "source_record_id": s.source_record_id,
                "chemical_class": s.chemical_class,
                "therapeutic_class": s.therapeutic_class,
                "action_class": s.action_class,
                "habit_forming": s.habit_forming,
                "uses": json.loads(s.uses_json or "[]"),
                "side_effects": json.loads(s.side_effects_json or "[]"),
                "disclaimer": s.disclaimer,
            }
            for s in supps
        ],
    }


def build_product_snapshot(db: Session, product_id: str) -> ProductSnapshot | None:
    prod = db.scalar(
        select(MedicationProductRow)
        .options(
            joinedload(MedicationProductRow.ingredient_strengths).joinedload(
                ProductIngredientStrengthRow.ingredient
            )
        )
        .where(MedicationProductRow.id == product_id)
    )
    if prod is None:
        return None
    forms, routes, releases = _load_term_maps(db)
    conflicts = detect_attribute_conflicts(db, product_id)
    specs = tuple(
        IngredientStrengthSpec(
            ingredient_key=(s.ingredient.canonical_name if s.ingredient else s.ingredient_id),
            normalized_value=s.normalized_strength_value,
            normalized_unit=s.normalized_strength_unit,
            normalized_concentration_value=s.normalized_concentration_value,
            normalized_concentration_unit=s.normalized_concentration_unit,
            is_concentration=s.is_concentration,
            verification_status=s.verification_status,
        )
        for s in prod.ingredient_strengths
    )
    return ProductSnapshot(
        product_id=prod.id,
        concept_id=prod.concept_id,
        ingredients=specs,
        dosage_form_code=forms.get(prod.dosage_form_id or ""),
        route_code=routes.get(prod.route_id or ""),
        release_characteristic_code=releases.get(prod.release_characteristic_id or ""),
        has_conflicts=len(conflicts) > 0,
    )


def compare_two_products(db: Session, product_id_a: str, product_id_b: str) -> ProductComparisonResult | None:
    snap_a = build_product_snapshot(db, product_id_a)
    snap_b = build_product_snapshot(db, product_id_b)
    if snap_a is None or snap_b is None:
        return None
    return compare_products(snap_a, snap_b)
