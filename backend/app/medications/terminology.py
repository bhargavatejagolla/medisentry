"""Phase 4.2 Medication Terminology & Identity Standards service."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..db.models import (
    MedicationConceptIngredientRow,
    MedicationIdentifierRow,
    MedicationTerminologyEvidenceRow,
    TerminologySystemRow,
)

MAPPING_STATUSES = frozenset(
    {"verified", "provisional", "conflicting", "rejected", "unmapped", "unsupported"}
)
TARGET_TYPES = frozenset({"ingredient", "concept", "product"})


class TerminologyValidationError(ValueError):
    """Raised when a terminology mapping violates Phase 4.2 identity rules."""


@dataclass(frozen=True)
class TerminologySystemSpec:
    code: str
    name: str
    canonical_uri: str | None
    entity_scope: str
    allowed_targets: frozenset[str]
    is_external: bool
    description: str


TERMINOLOGY_SYSTEMS: dict[str, TerminologySystemSpec] = {
    "rxnorm": TerminologySystemSpec(
        code="rxnorm",
        name="RxNorm (NLM)",
        canonical_uri="http://www.nlm.nih.gov/research/umls/rxnorm",
        entity_scope="multi",
        allowed_targets=frozenset({"ingredient", "concept", "product"}),
        is_external=True,
        description="Standardized clinical/branded drug & ingredient RxCUI (term types IN, SCD, SBD, GPCK, BPCK).",
    ),
    "unii": TerminologySystemSpec(
        code="unii",
        name="FDA UNII",
        canonical_uri="http://fdasis.nlm.nih.gov",
        entity_scope="ingredient",
        allowed_targets=frozenset({"ingredient"}),
        is_external=True,
        description="FDA Unique Ingredient Identifier for active substances and moieties.",
    ),
    "ndc": TerminologySystemSpec(
        code="ndc",
        name="FDA National Drug Code",
        canonical_uri="http://hl7.org/fhir/sid/ndc",
        entity_scope="product",
        allowed_targets=frozenset({"product"}),
        is_external=True,
        description="US marketed drug product/package identifier (not interchangeable with RxCUI or ingredient).",
    ),
    "dailymed_spl_setid": TerminologySystemSpec(
        code="dailymed_spl_setid",
        name="DailyMed SPL Set ID",
        canonical_uri="https://dailymed.nlm.nih.gov",
        entity_scope="multi",
        allowed_targets=frozenset({"concept", "product"}),
        is_external=True,
        description="Structured Product Labeling document Set ID (identifies a label, not a single package).",
    ),
    "drugsetu_product_id": TerminologySystemSpec(
        code="drugsetu_product_id",
        name="DrugSetu Product ID",
        canonical_uri="https://drugsetu.com",
        entity_scope="product",
        allowed_targets=frozenset({"product"}),
        is_external=True,
        description="DrugSetu Indian marketed product identifier (subject to API terms).",
    ),
    "az_india_csv_id": TerminologySystemSpec(
        code="az_india_csv_id",
        name="A-Z Indian Medicine Dataset ID",
        canonical_uri="https://www.kaggle.com/datasets/shudhanshusingh/a-z-medicines-dataset-of-india",
        entity_scope="product",
        allowed_targets=frozenset({"product"}),
        is_external=True,
        description="Original record ID from the local A-Z Medicine Dataset of India CSV.",
    ),
    "medisentry_internal": TerminologySystemSpec(
        code="medisentry_internal",
        name="MediSentry Internal Identity",
        canonical_uri=None,
        entity_scope="multi",
        allowed_targets=frozenset({"ingredient", "concept", "product"}),
        is_external=False,
        description="Stable internal MediSentry UUID when no external terminology code exists.",
    ),
}


def seed_terminology_systems(db: Session) -> dict[str, TerminologySystemRow]:
    """Ensure all Phase 4.2 terminology systems exist idempotently."""
    existing = {
        row.code: row
        for row in db.scalars(select(TerminologySystemRow)).all()
    }
    for code, spec in TERMINOLOGY_SYSTEMS.items():
        if code not in existing:
            row = TerminologySystemRow(
                code=spec.code,
                name=spec.name,
                canonical_uri=spec.canonical_uri,
                entity_scope=spec.entity_scope,
                is_external=spec.is_external,
                description=spec.description,
            )
            db.add(row)
            existing[code] = row
    db.flush()
    return existing


def _target_column(target_type: str) -> Any:
    if target_type == "ingredient":
        return MedicationIdentifierRow.ingredient_id
    if target_type == "concept":
        return MedicationIdentifierRow.concept_id
    if target_type == "product":
        return MedicationIdentifierRow.product_id
    raise TerminologyValidationError(f"Unsupported target_type: {target_type}")


def register_terminology_mapping(
    db: Session,
    *,
    target_type: str,
    target_id: str,
    terminology_system: str,
    terminology_code: str,
    source_name: str,
    display: str | None = None,
    term_type: str | None = None,
    mapping_status: str = "provisional",
    mapping_method: str = "source_import",
    source_record_id: str | None = None,
    source_url: str | None = None,
    source_release: str | None = None,
    catalogue_version_id: str | None = None,
    effective_date: date | None = None,
    is_preferred: bool = False,
    reviewed_by: str | None = None,
    notes: str | None = None,
) -> MedicationIdentifierRow:
    """Register a terminology mapping with provenance, conflict detection, and zero invented codes."""
    if target_type not in TARGET_TYPES:
        raise TerminologyValidationError(f"Invalid target_type '{target_type}'")
    if mapping_status not in MAPPING_STATUSES:
        raise TerminologyValidationError(f"Invalid mapping_status '{mapping_status}'")

    clean_code = terminology_code.strip()
    if not clean_code:
        raise TerminologyValidationError("terminology_code cannot be empty or invented from a blank value")
    clean_system = terminology_system.strip().lower()
    if not clean_system:
        raise TerminologyValidationError("terminology_system is required")

    spec = TERMINOLOGY_SYSTEMS.get(clean_system)
    if spec is not None and target_type not in spec.allowed_targets and mapping_status != "unsupported":
        raise TerminologyValidationError(
            f"Terminology system '{clean_system}' cannot target '{target_type}' "
            f"(allowed: {sorted(spec.allowed_targets)})"
        )

    systems = seed_terminology_systems(db)
    system_row = systems.get(clean_system)

    target_col = _target_column(target_type)
    existing_for_target = db.scalars(
        select(MedicationIdentifierRow).where(
            target_col == target_id,
            MedicationIdentifierRow.terminology_system == clean_system,
            MedicationIdentifierRow.catalogue_version_id == catalogue_version_id,
        )
    ).all()

    exact_existing = next(
        (row for row in existing_for_target if row.terminology_code == clean_code and row.source_name == source_name),
        None,
    )

    resolved_status = mapping_status
    if exact_existing is None and mapping_status == "verified":
        # Never silently overwrite an existing verified different code in the same system; mark conflicting.
        other_verified = [
            row
            for row in existing_for_target
            if row.mapping_status == "verified" and row.terminology_code != clean_code
        ]
        if other_verified:
            resolved_status = "conflicting"

    now = datetime.now(UTC)
    if exact_existing is not None:
        identifier = exact_existing
        if display is not None:
            identifier.display = display
        if term_type is not None:
            identifier.term_type = term_type
        identifier.mapping_status = resolved_status
        identifier.mapping_method = mapping_method
        identifier.source_record_id = source_record_id or identifier.source_record_id
        identifier.source_release = source_release or identifier.source_release
        identifier.effective_date = effective_date or identifier.effective_date
        if resolved_status in {"verified", "rejected"}:
            identifier.reviewed_by = reviewed_by
            identifier.reviewed_at = now
    else:
        identifier = MedicationIdentifierRow(
            terminology_system_id=system_row.id if system_row else None,
            ingredient_id=target_id if target_type == "ingredient" else None,
            concept_id=target_id if target_type == "concept" else None,
            product_id=target_id if target_type == "product" else None,
            catalogue_version_id=catalogue_version_id,
            terminology_system=clean_system,
            terminology_code=clean_code,
            term_type=term_type,
            display=display,
            mapping_status=resolved_status,
            mapping_method=mapping_method,
            source_name=source_name,
            source_record_id=source_record_id,
            source_release=source_release,
            effective_date=effective_date,
            reviewed_by=reviewed_by if resolved_status in {"verified", "rejected"} else None,
            reviewed_at=now if resolved_status in {"verified", "rejected"} else None,
            is_preferred=is_preferred and resolved_status == "verified",
        )
        db.add(identifier)
        db.flush()

    evidence_status = resolved_status if resolved_status in {"verified", "provisional", "conflicting", "rejected"} else "provisional"
    db.add(
        MedicationTerminologyEvidenceRow(
            identifier_id=identifier.id,
            source_name=source_name,
            source_record_id=source_record_id,
            source_url=source_url,
            source_version=source_release,
            mapping_method=mapping_method,
            verification_status=evidence_status,
            raw_code=clean_code,
            raw_display=display,
            notes=notes,
            retrieved_at=now,
        )
    )
    db.flush()
    return identifier


def resolve_by_terminology_code(
    db: Session,
    terminology_system: str,
    terminology_code: str,
    *,
    catalogue_version_id: str | None = None,
) -> list[MedicationIdentifierRow]:
    """Indexed lookup of all internal targets mapped to a given terminology system + code."""
    stmt = (
        select(MedicationIdentifierRow)
        .options(selectinload(MedicationIdentifierRow.evidence_records))
        .where(
            MedicationIdentifierRow.terminology_system == terminology_system.strip().lower(),
            MedicationIdentifierRow.terminology_code == terminology_code.strip(),
        )
    )
    if catalogue_version_id is not None:
        stmt = stmt.where(MedicationIdentifierRow.catalogue_version_id == catalogue_version_id)
    return list(db.scalars(stmt).all())


def list_entity_terminology_mappings(
    db: Session,
    target_type: str,
    target_id: str,
) -> dict[str, Any]:
    """Return all terminology mappings + evidence for an entity; unmapped entities remain valid."""
    target_col = _target_column(target_type)
    rows = list(
        db.scalars(
            select(MedicationIdentifierRow)
            .options(selectinload(MedicationIdentifierRow.evidence_records))
            .where(target_col == target_id)
            .order_by(MedicationIdentifierRow.terminology_system, MedicationIdentifierRow.created_at)
        ).all()
    )
    if not rows:
        return {
            "target_type": target_type,
            "target_id": target_id,
            "overall_status": "unmapped",
            "has_conflicts": False,
            "mappings": [],
        }

    statuses = {row.mapping_status for row in rows}
    has_conflicts = "conflicting" in statuses
    if has_conflicts:
        overall = "conflicting"
    elif "verified" in statuses:
        overall = "verified"
    elif "provisional" in statuses:
        overall = "provisional"
    else:
        overall = next(iter(statuses))

    return {
        "target_type": target_type,
        "target_id": target_id,
        "overall_status": overall,
        "has_conflicts": has_conflicts,
        "mappings": [
            {
                "id": row.id,
                "terminology_system": row.terminology_system,
                "terminology_code": row.terminology_code,
                "term_type": row.term_type,
                "display": row.display,
                "mapping_status": row.mapping_status,
                "mapping_method": row.mapping_method,
                "source_name": row.source_name,
                "source_record_id": row.source_record_id,
                "source_release": row.source_release,
                "is_preferred": row.is_preferred,
                "evidence_count": len(row.evidence_records),
            }
            for row in rows
        ],
    }


def inspect_combination_ingredient_mappings(
    db: Session,
    concept_id: str,
) -> list[dict[str, Any]]:
    """Verify each active ingredient in a concept has its own independent identity & mappings."""
    links = list(
        db.scalars(
            select(MedicationConceptIngredientRow)
            .options(selectinload(MedicationConceptIngredientRow.ingredient))
            .where(MedicationConceptIngredientRow.concept_id == concept_id)
            .order_by(MedicationConceptIngredientRow.sort_order)
        ).all()
    )
    results: list[dict[str, Any]] = []
    for link in links:
        mapping_summary = list_entity_terminology_mappings(db, "ingredient", link.ingredient_id)
        results.append(
            {
                "ingredient_id": link.ingredient_id,
                "canonical_name": link.ingredient.canonical_name,
                "amount_value": float(link.amount_value) if link.amount_value is not None else None,
                "amount_unit": link.amount_unit,
                "terminology": mapping_summary,
            }
        )
    return results
