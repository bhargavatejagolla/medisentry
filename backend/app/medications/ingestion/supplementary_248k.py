from __future__ import annotations

from dataclasses import dataclass
import json
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.medication import (
    MedicationProductRow,
    MedicationSupplementaryProfileRow,
)

from .adapters.medicine_248k_csv import Supplementary248KFetchResult


@dataclass(frozen=True, slots=True)
class SupplementaryIngestReport:
    source_name: str
    total_records: int
    created: int
    updated: int
    matched: int
    ambiguous: int
    unmatched: int


def ingest_supplementary_248k(
    db: Session,
    fetch_result: Supplementary248KFetchResult,
    *,
    catalogue_version_id: str | None = None,
) -> SupplementaryIngestReport:
    """Idempotently ingest 248K supplementary profiles and link unambiguous products."""
    # Preload product exact/normalized indexes once to avoid N+1 queries.
    products_by_raw_lower: dict[str, list[str]] = {}
    products_by_norm: dict[str, list[str]] = {}
    for prod in db.scalars(select(MedicationProductRow)).all():
        products_by_raw_lower.setdefault(prod.product_name.strip().lower(), []).append(prod.id)
        if prod.normalized_product_name:
            products_by_norm.setdefault(prod.normalized_product_name, []).append(prod.id)

    existing_by_source_id: dict[str, MedicationSupplementaryProfileRow] = {
        r.source_record_id: r
        for r in db.scalars(
            select(MedicationSupplementaryProfileRow).where(
                MedicationSupplementaryProfileRow.source_name == fetch_result.source_name
            )
        ).all()
    }

    created = 0
    updated = 0
    matched = 0
    ambiguous = 0
    unmatched = 0

    for rec in fetch_result.records:
        raw_hits = products_by_raw_lower.get(rec.raw_name.lower(), [])
        norm_hits = raw_hits if raw_hits else products_by_norm.get(rec.normalized_name, [])

        if len(norm_hits) == 1:
            matched_product_id: str | None = norm_hits[0]
            match_status = "matched"
            match_confidence: float | None = 0.95 if raw_hits else 0.85
            matched += 1
        elif len(norm_hits) > 1:
            matched_product_id = None
            match_status = "ambiguous"
            match_confidence = 0.50
            ambiguous += 1
        else:
            matched_product_id = None
            match_status = "unmatched"
            match_confidence = None
            unmatched += 1

        subs_json = json.dumps(list(rec.substitutes), ensure_ascii=False)
        se_json = json.dumps(list(rec.side_effects), ensure_ascii=False)
        uses_json = json.dumps(list(rec.uses), ensure_ascii=False)

        existing = existing_by_source_id.get(rec.source_record_id)
        if existing is not None:
            existing.raw_name = rec.raw_name
            existing.normalized_name = rec.normalized_name
            existing.matched_product_id = matched_product_id
            existing.match_status = match_status
            existing.match_confidence = match_confidence
            existing.substitutes_json = subs_json
            existing.side_effects_json = se_json
            existing.uses_json = uses_json
            existing.chemical_class = rec.chemical_class
            existing.therapeutic_class = rec.therapeutic_class
            existing.action_class = rec.action_class
            existing.habit_forming = rec.habit_forming
            existing.catalogue_version_id = catalogue_version_id
            updated += 1
        else:
            row = MedicationSupplementaryProfileRow(
                id=str(uuid4()),
                source_name=fetch_result.source_name,
                source_record_id=rec.source_record_id,
                raw_name=rec.raw_name,
                normalized_name=rec.normalized_name,
                matched_product_id=matched_product_id,
                match_status=match_status,
                match_confidence=match_confidence,
                substitutes_json=subs_json,
                side_effects_json=se_json,
                uses_json=uses_json,
                chemical_class=rec.chemical_class,
                therapeutic_class=rec.therapeutic_class,
                action_class=rec.action_class,
                habit_forming=rec.habit_forming,
                catalogue_version_id=catalogue_version_id,
            )
            db.add(row)
            existing_by_source_id[rec.source_record_id] = row
            created += 1

    db.flush()
    return SupplementaryIngestReport(
        source_name=fetch_result.source_name,
        total_records=len(fetch_result.records),
        created=created,
        updated=updated,
        matched=matched,
        ambiguous=ambiguous,
        unmatched=unmatched,
    )
