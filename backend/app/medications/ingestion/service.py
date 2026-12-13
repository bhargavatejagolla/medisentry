from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
import hashlib
import json
from typing import Any
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.medication import (
    CatalogueImportBatchRow,
    CatalogueStagingRecordRow,
    MedicationCatalogueVersionRow,
    MedicationConceptIngredientRow,
    MedicationConceptRow,
    MedicationIdentifierRow,
    MedicationIngredientRow,
    MedicationManufacturerRow,
    MedicationProductRow,
    ProductIngredientStrengthRow,
)
from app.medications.aliases import register_alias
from app.medications.attributes import (
    normalize_strength,
    parse_strength_expression,
    record_attribute_evidence,
    resolve_dosage_form,
    resolve_release_characteristic,
    resolve_route,
    seed_attribute_terminology,
)
from app.medications.terminology import register_terminology_mapping, seed_terminology_systems

from .adapters.base import AdapterFetchResult, StagedReferenceRecord


def _norm_key(value: str) -> str:
    return " ".join(value.lower().split()).strip()


def _stable_key_128(raw_key: str) -> str:
    if len(raw_key) <= 128:
        return raw_key
    digest = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()[:24]
    return f"{raw_key[:102]}::{digest}"


@dataclass(frozen=True, slots=True)
class ImportPreviewRow:
    row_number: int
    source_record_id: str
    validation_status: str
    commit_action: str
    errors: list[str] = field(default_factory=list)
    conflict_details: dict[str, Any] | None = None


@dataclass(frozen=True, slots=True)
class ImportReport:
    batch_id: str
    source_name: str
    status: str
    dry_run: bool
    catalogue_version_id: str | None
    total_rows: int
    valid_rows: int
    rejected_rows: int
    conflict_rows: int
    created_entities: int
    updated_entities: int
    skipped_entities: int
    sample_errors: list[ImportPreviewRow] = field(default_factory=list)
    sample_conflicts: list[ImportPreviewRow] = field(default_factory=list)
    summary: dict[str, Any] = field(default_factory=dict)


def _validate_record(rec: StagedReferenceRecord) -> list[str]:
    errors: list[str] = []
    if not rec.source_record_id.strip():
        errors.append("Missing source_record_id.")
    if not rec.product_name.strip():
        errors.append("Missing product_name.")
    if not rec.ingredients:
        errors.append("At least one active ingredient is required.")
    if rec.price_inr is not None:
        cleaned_price = rec.price_inr.replace(",", "").strip()
        try:
            if float(cleaned_price) < 0:
                errors.append("price_inr cannot be negative.")
        except ValueError:
            errors.append(f"Invalid numeric price_inr: {rec.price_inr!r}")
    return errors


def stage_source_records(
    db: Session,
    fetch_result: AdapterFetchResult,
    *,
    catalogue_version_id: str | None = None,
    initiated_by: str | None = None,
) -> CatalogueImportBatchRow:
    """Validate and stage raw records from a source adapter without touching catalogue tables."""
    batch = CatalogueImportBatchRow(
        id=str(uuid4()),
        catalogue_version_id=catalogue_version_id,
        source_name=fetch_result.source_name,
        source_release=fetch_result.source_release,
        source_uri=fetch_result.source_uri,
        checksum_sha256=fetch_result.checksum_sha256,
        status="staged",
        dry_run=False,
        initiated_by=initiated_by,
        started_at=datetime.now(UTC),
    )
    db.add(batch)
    db.flush()

    seen_ids: set[str] = set()
    valid_count = 0
    rejected_count = 0
    staging_rows: list[CatalogueStagingRecordRow] = []

    for rec in fetch_result.records:
        errors = _validate_record(rec)
        if rec.source_record_id in seen_ids:
            errors.append(f"Duplicate source_record_id in batch: {rec.source_record_id}")
        seen_ids.add(rec.source_record_id)

        is_valid = len(errors) == 0
        if is_valid:
            valid_count += 1
        else:
            rejected_count += 1

        staging_rows.append(
            CatalogueStagingRecordRow(
                id=str(uuid4()),
                batch_id=batch.id,
                row_number=rec.row_number,
                source_record_id=rec.source_record_id[:128],
                record_checksum=rec.checksum(),
                raw_payload_json=json.dumps(rec.raw_payload, ensure_ascii=False),
                normalized_payload_json=json.dumps(rec.normalized_dict(), ensure_ascii=False),
                validation_status="valid" if is_valid else "rejected",
                commit_action="pending" if is_valid else "rejected",
                validation_errors_json=json.dumps(errors, ensure_ascii=False),
            )
        )

    if staging_rows:
        db.add_all(staging_rows)

    batch.total_rows = len(staging_rows)
    batch.valid_rows = valid_count
    batch.rejected_rows = rejected_count
    batch.status = "validated"
    batch.summary_json = json.dumps(
        {
            "warnings": fetch_result.warnings,
            "license_name": fetch_result.license_name,
        },
        ensure_ascii=False,
    )
    db.flush()
    return batch


def _resolve_target_version(
    db: Session,
    *,
    batch: CatalogueImportBatchRow,
    target_version_id: str | None,
    version_tag: str | None,
    create_if_missing: bool,
) -> MedicationCatalogueVersionRow | None:
    vid = target_version_id or batch.catalogue_version_id
    if vid is not None:
        version = db.get(MedicationCatalogueVersionRow, vid)
        if version is None:
            raise ValueError(f"Catalogue version not found: {vid}")
        if version.status != "draft":
            raise ValueError(
                f"Cannot ingest into non-draft catalogue version {version.version_tag!r} (status={version.status!r})."
            )
        return version

    if not create_if_missing:
        return None

    tag = version_tag or f"{batch.source_name}-draft-{batch.id[:8]}"
    existing = db.scalar(
        select(MedicationCatalogueVersionRow).where(MedicationCatalogueVersionRow.version_tag == tag)
    )
    if existing is not None:
        if existing.status != "draft":
            raise ValueError(f"Catalogue version {tag!r} is not in draft status.")
        return existing

    summary = json.loads(batch.summary_json or "{}")
    version = MedicationCatalogueVersionRow(
        id=str(uuid4()),
        version_tag=tag,
        source_name=batch.source_name,
        source_release=batch.source_release,
        source_url=batch.source_uri,
        license_name=summary.get("license_name"),
        checksum_sha256=batch.checksum_sha256,
        status="draft",
        imported_at=datetime.now(UTC),
        is_active=False,
    )
    db.add(version)
    db.flush()
    batch.catalogue_version_id = version.id
    return version


def _load_existing_version_index(
    db: Session, *, version_id: str | None, source_name: str
) -> tuple[dict[str, MedicationProductRow], dict[str, MedicationConceptRow]]:
    if version_id is None:
        return {}, {}

    products_by_source_id: dict[str, MedicationProductRow] = {}
    stmt = (
        select(MedicationIdentifierRow, MedicationProductRow)
        .join(MedicationProductRow, MedicationIdentifierRow.product_id == MedicationProductRow.id)
        .where(
            MedicationIdentifierRow.catalogue_version_id == version_id,
            MedicationIdentifierRow.source_name == source_name,
            MedicationIdentifierRow.product_id.is_not(None),
        )
    )
    for ident, prod in db.execute(stmt).all():
        key = ident.source_record_id or ident.terminology_code
        products_by_source_id[key] = prod

    concepts_by_key: dict[str, MedicationConceptRow] = {
        c.stable_key: c
        for c in db.scalars(
            select(MedicationConceptRow).where(
                MedicationConceptRow.catalogue_version_id == version_id,
                MedicationConceptRow.stable_key.is_not(None),
            )
        ).all()
        if c.stable_key is not None
    }
    return products_by_source_id, concepts_by_key


def _classify_staging_rows(
    db: Session,
    batch: CatalogueImportBatchRow,
    rows: list[CatalogueStagingRecordRow],
    version: MedicationCatalogueVersionRow | None,
) -> tuple[int, int, int]:
    products_by_source_id, concepts_by_key = _load_existing_version_index(
        db, version_id=version.id if version else None, source_name=batch.source_name
    )
    conflicts = 0
    for row in rows:
        if row.validation_status == "rejected":
            row.commit_action = "rejected"
            continue

        norm = json.loads(row.normalized_payload_json or "{}")
        existing_prod = products_by_source_id.get(row.source_record_id)
        stable_key = _stable_key_128(str(norm.get("stable_concept_key") or ""))
        expected_status = "discontinued" if norm.get("is_discontinued") else "active"

        if existing_prod is None:
            row.validation_status = "valid"
            row.commit_action = "insert"
            row.conflict_details_json = None
            continue

        existing_concept = concepts_by_key.get(stable_key)
        same_concept = existing_concept is not None and existing_prod.concept_id == existing_concept.id
        if not same_concept and existing_prod.concept_id is not None:
            # Same source_record_id mapped to a different concept composition -> conflict
            row.validation_status = "conflict"
            row.commit_action = "conflict"
            row.conflict_details_json = json.dumps(
                {
                    "reason": "source_record_id_concept_mismatch",
                    "existing_product_id": existing_prod.id,
                    "existing_concept_id": existing_prod.concept_id,
                    "incoming_stable_key": stable_key,
                },
                ensure_ascii=False,
            )
            conflicts += 1
            continue

        same_name = _norm_key(existing_prod.product_name) == _norm_key(str(norm.get("product_name") or ""))
        same_status = existing_prod.product_status == expected_status
        same_pack = (existing_prod.packaging_description or "") == (norm.get("packaging_description") or "")
        if same_name and same_status and same_pack:
            row.commit_action = "skip"
        else:
            row.commit_action = "update"
        row.target_product_id = existing_prod.id
        row.target_concept_id = existing_prod.concept_id

    return (
        sum(1 for r in rows if r.validation_status == "valid"),
        sum(1 for r in rows if r.validation_status == "rejected"),
        conflicts,
    )


def preview_import_batch(
    db: Session,
    batch_id: str,
    *,
    target_version_id: str | None = None,
) -> ImportReport:
    """Preview staged rows against a draft catalogue version without mutating catalogue tables."""
    batch = db.get(CatalogueImportBatchRow, batch_id)
    if batch is None:
        raise ValueError(f"Import batch not found: {batch_id}")

    version = _resolve_target_version(
        db,
        batch=batch,
        target_version_id=target_version_id,
        version_tag=None,
        create_if_missing=False,
    )
    rows = list(
        db.scalars(
            select(CatalogueStagingRecordRow)
            .where(CatalogueStagingRecordRow.batch_id == batch.id)
            .order_by(CatalogueStagingRecordRow.row_number)
        ).all()
    )
    valid_count, rejected_count, conflict_count = _classify_staging_rows(db, batch, rows, version)
    batch.valid_rows = valid_count
    batch.rejected_rows = rejected_count
    batch.conflict_rows = conflict_count
    batch.status = "previewed"
    db.flush()
    return _build_report(batch, rows)


def commit_import_batch(
    db: Session,
    batch_id: str,
    *,
    target_version_id: str | None = None,
    dry_run: bool = False,
    version_tag: str | None = None,
) -> ImportReport:
    """Commit validated staged rows idempotently into a draft catalogue version."""
    batch = db.get(CatalogueImportBatchRow, batch_id)
    if batch is None:
        raise ValueError(f"Import batch not found: {batch_id}")

    rows = list(
        db.scalars(
            select(CatalogueStagingRecordRow)
            .where(CatalogueStagingRecordRow.batch_id == batch.id)
            .order_by(CatalogueStagingRecordRow.row_number)
        ).all()
    )

    if dry_run:
        version = _resolve_target_version(
            db,
            batch=batch,
            target_version_id=target_version_id,
            version_tag=version_tag,
            create_if_missing=False,
        )
        valid_count, rejected_count, conflict_count = _classify_staging_rows(db, batch, rows, version)
        batch.dry_run = True
        batch.valid_rows = valid_count
        batch.rejected_rows = rejected_count
        batch.conflict_rows = conflict_count
        batch.status = "dry_run"
        batch.completed_at = datetime.now(UTC)
        db.flush()
        return _build_report(batch, rows)

    version = _resolve_target_version(
        db,
        batch=batch,
        target_version_id=target_version_id,
        version_tag=version_tag,
        create_if_missing=True,
    )
    assert version is not None

    valid_count, rejected_count, conflict_count = _classify_staging_rows(db, batch, rows, version)
    seed_terminology_systems(db)
    df_terms, route_terms, rel_terms = seed_attribute_terminology(db)

    # Preload lookups to avoid N+1 queries during batch commit.
    mfg_cache: dict[str, MedicationManufacturerRow] = {
        m.normalized_name: m for m in db.scalars(select(MedicationManufacturerRow)).all()
    }
    ing_cache: dict[str, MedicationIngredientRow] = {
        _norm_key(i.canonical_name): i for i in db.scalars(select(MedicationIngredientRow)).all()
    }
    concept_cache: dict[str, MedicationConceptRow] = {
        c.stable_key: c
        for c in db.scalars(
            select(MedicationConceptRow).where(
                MedicationConceptRow.catalogue_version_id == version.id,
                MedicationConceptRow.stable_key.is_not(None),
            )
        ).all()
        if c.stable_key is not None
    }
    products_by_source_id, _ = _load_existing_version_index(
        db, version_id=version.id, source_name=batch.source_name
    )

    created = 0
    updated = 0
    skipped = 0

    source_sys_code = "az_india_csv_id" if batch.source_name == "india_az_csv" else "local_internal"

    for row in rows:
        if row.commit_action in ("rejected", "conflict"):
            continue
        if row.commit_action == "skip":
            skipped += 1
            continue

        norm = json.loads(row.normalized_payload_json or "{}")
        product_name = str(norm.get("product_name") or "").strip()
        mfg_name = (norm.get("manufacturer_name") or "").strip() or None
        mfg_row: MedicationManufacturerRow | None = None
        if mfg_name:
            mfg_norm = _norm_key(mfg_name)
            mfg_row = mfg_cache.get(mfg_norm)
            if mfg_row is None:
                mfg_row = MedicationManufacturerRow(
                    id=str(uuid4()),
                    name=mfg_name[:255],
                    normalized_name=mfg_norm[:255],
                    country_code="IN" if batch.source_name == "india_az_csv" else None,
                    source_name=batch.source_name,
                )
                db.add(mfg_row)
                db.flush()
                mfg_cache[mfg_norm] = mfg_row

        raw_ingredients: list[dict[str, Any]] = [
            item for item in (norm.get("ingredients") or []) if isinstance(item, dict)
        ]
        stable_key = _stable_key_128(str(norm.get("stable_concept_key") or ""))
        concept_row = concept_cache.get(stable_key)

        if concept_row is None:
            ing_summary = " + ".join(
                f"{item['canonical_name']} {item['strength_text']}".strip()
                if item.get("strength_text")
                else str(item["canonical_name"])
                for item in raw_ingredients
            )
            single_strength = (
                str(raw_ingredients[0]["strength_text"])[:64]
                if len(raw_ingredients) == 1 and raw_ingredients[0].get("strength_text")
                else None
            )
            concept_row = MedicationConceptRow(
                id=str(uuid4()),
                catalogue_version_id=version.id,
                concept_name=ing_summary[:255] or product_name[:255],
                stable_key=stable_key,
                normalized_name=_norm_key(ing_summary or product_name)[:255],
                strength_text=single_strength,
                dosage_form=norm.get("dosage_form"),
                route=norm.get("route"),
                concept_type="clinical_drug",
                is_active=True,
            )
            db.add(concept_row)
            db.flush()
            concept_cache[stable_key] = concept_row

            seen_ing_ids: set[str] = set()
            for idx_ing, item in enumerate(raw_ingredients):
                cname = str(item.get("canonical_name") or "").strip()
                cnorm = _norm_key(cname)
                ing_row = ing_cache.get(cnorm)
                if ing_row is None:
                    ing_row = MedicationIngredientRow(
                        id=str(uuid4()),
                        canonical_name=cname[:255],
                        normalized_name=cnorm[:255],
                        is_active=True,
                    )
                    db.add(ing_row)
                    db.flush()
                    ing_cache[cnorm] = ing_row
                if ing_row.id in seen_ing_ids:
                    continue
                seen_ing_ids.add(ing_row.id)
                db.add(
                    MedicationConceptIngredientRow(
                        concept_id=concept_row.id,
                        ingredient_id=ing_row.id,
                        amount_text=str(item["strength_text"])[:64]
                        if item.get("strength_text")
                        else None,
                        sort_order=idx_ing,
                        ingredient_role="active",
                        is_active_ingredient=True,
                    )
                )
            db.flush()

        product_status = "discontinued" if norm.get("is_discontinued") else "active"
        existing_prod = products_by_source_id.get(row.source_record_id)
        if existing_prod is not None:
            existing_prod.product_name = product_name[:255]
            existing_prod.normalized_product_name = _norm_key(product_name)[:255]
            existing_prod.manufacturer = mfg_name[:255] if mfg_name else None
            existing_prod.manufacturer_id = mfg_row.id if mfg_row else None
            existing_prod.packaging_description = norm.get("packaging_description")
            existing_prod.product_status = product_status
            prod_row = existing_prod
            updated += 1
        else:
            is_inferred = batch.source_name == "india_az_csv"
            df_res = resolve_dosage_form(norm.get("dosage_form"), inferred=is_inferred)
            rt_res = resolve_route(norm.get("route"), inferred=is_inferred)
            rel_res = resolve_release_characteristic(None, product_name_tokens=product_name)

            df_term = df_terms.get(df_res.code)
            rt_term = route_terms.get(rt_res.code)
            rel_term = rel_terms.get(rel_res.code)
            completeness = (
                "complete"
                if df_term is not None and rt_term is not None and rel_res.code != "unknown" and raw_ingredients
                else "partial"
            )

            prod_row = MedicationProductRow(
                id=str(uuid4()),
                concept_id=concept_row.id,
                product_name=product_name[:255],
                normalized_product_name=_norm_key(product_name)[:255],
                manufacturer=mfg_name[:255] if mfg_name else None,
                manufacturer_id=mfg_row.id if mfg_row else None,
                catalogue_version_id=version.id,
                dosage_form_id=df_term.id if df_term else None,
                route_id=rt_term.id if rt_term else None,
                release_characteristic_id=rel_term.id if rel_term else None,
                attribute_completeness_status=completeness,
                packaging_description=norm.get("packaging_description"),
                product_status=product_status,
                is_brand=bool(norm.get("is_brand", True)),
            )
            db.add(prod_row)
            db.flush()
            products_by_source_id[row.source_record_id] = prod_row
            created += 1

            # Record Phase 4.6 structured ingredient strengths & attribute evidence
            seen_strength_ing_ids: set[str] = set()
            for idx_ing, item in enumerate(raw_ingredients):
                cname = str(item.get("canonical_name") or "").strip()
                ing_row = ing_cache.get(_norm_key(cname))
                if ing_row is None or ing_row.id in seen_strength_ing_ids:
                    continue
                seen_strength_ing_ids.add(ing_row.id)
                parsed_str = parse_strength_expression(item.get("strength_text"))
                norm_str = normalize_strength(parsed_str)
                db.add(
                    ProductIngredientStrengthRow(
                        id=str(uuid4()),
                        product_id=prod_row.id,
                        ingredient_id=ing_row.id,
                        sort_order=idx_ing,
                        raw_strength_text=parsed_str.raw_text or None,
                        raw_strength_value=parsed_str.raw_value,
                        raw_strength_unit=parsed_str.raw_unit,
                        normalized_strength_value=norm_str.normalized_value,
                        normalized_strength_unit=norm_str.normalized_unit,
                        denominator_value=parsed_str.denominator_value,
                        denominator_unit=parsed_str.denominator_unit,
                        normalized_concentration_value=norm_str.normalized_concentration_value,
                        normalized_concentration_unit=norm_str.normalized_concentration_unit,
                        strength_basis=parsed_str.strength_basis,
                        is_concentration=parsed_str.is_concentration,
                        verification_status=parsed_str.verification_status,
                        source_name=batch.source_name,
                        source_record_id=row.source_record_id,
                    )
                )

            if norm.get("dosage_form"):
                record_attribute_evidence(
                    db,
                    product_id=prod_row.id,
                    attribute_name="dosage_form",
                    raw_value=str(norm.get("dosage_form")),
                    proposed_canonical_value=df_res.code,
                    source_name=batch.source_name,
                    source_record_id=row.source_record_id,
                    mapping_method=df_res.mapping_method,
                    verification_status=df_res.verification_status,
                )
            if norm.get("route"):
                record_attribute_evidence(
                    db,
                    product_id=prod_row.id,
                    attribute_name="route",
                    raw_value=str(norm.get("route")),
                    proposed_canonical_value=rt_res.code,
                    source_name=batch.source_name,
                    source_record_id=row.source_record_id,
                    mapping_method=rt_res.mapping_method,
                    verification_status=rt_res.verification_status,
                )

            # Register Phase 4.7 source alias (provisional, never auto-verified)
            register_alias(
                db,
                alias_text=product_name,
                alias_type="source_alias",
                target_type="product",
                target_id=prod_row.id,
                source_name=batch.source_name,
                source_record_id=row.source_record_id,
                evidence_type="source_import",
                verification_method="source_import",
                verification_status="provisional",
                approval_status="pending",
                catalogue_version_id=version.id,
            )

            register_terminology_mapping(
                db,
                target_type="product",
                target_id=prod_row.id,
                terminology_system=source_sys_code,
                terminology_code=row.source_record_id,
                source_name=batch.source_name,
                display=product_name[:255],
                mapping_status="provisional",
                mapping_method="source_import",
                source_record_id=row.source_record_id,
                source_release=batch.source_release,
                catalogue_version_id=version.id,
                is_preferred=True,
                notes=norm.get("attribution_note"),
            )

            for claim in norm.get("terminology_claims") or []:
                scope = str(claim.get("target_scope") or "product")
                target_id = concept_row.id if scope == "concept" else prod_row.id
                if scope == "ingredient":
                    first_ing = ing_cache.get(_norm_key(str(raw_ingredients[0]["canonical_name"])))
                    if first_ing is None:
                        continue
                    target_id = first_ing.id
                register_terminology_mapping(
                    db,
                    target_type=scope,
                    target_id=target_id,
                    terminology_system=str(claim["terminology_system"]),
                    terminology_code=str(claim["terminology_code"]),
                    source_name=batch.source_name,
                    display=claim.get("display"),
                    term_type=claim.get("term_type"),
                    mapping_status="provisional",
                    mapping_method=str(claim.get("mapping_method") or "source_import"),
                    source_record_id=row.source_record_id,
                    source_release=batch.source_release,
                    catalogue_version_id=version.id,
                )

        row.target_product_id = prod_row.id
        row.target_concept_id = concept_row.id

    batch.valid_rows = valid_count
    batch.rejected_rows = rejected_count
    batch.conflict_rows = conflict_count
    batch.created_entities = created
    batch.updated_entities = updated
    batch.skipped_entities = skipped
    batch.dry_run = False
    batch.status = "committed"
    batch.completed_at = datetime.now(UTC)
    db.flush()
    return _build_report(batch, rows)


def get_import_batch_report(db: Session, batch_id: str) -> ImportReport:
    batch = db.get(CatalogueImportBatchRow, batch_id)
    if batch is None:
        raise ValueError(f"Import batch not found: {batch_id}")
    rows = list(
        db.scalars(
            select(CatalogueStagingRecordRow)
            .where(CatalogueStagingRecordRow.batch_id == batch.id)
            .order_by(CatalogueStagingRecordRow.row_number)
        ).all()
    )
    return _build_report(batch, rows)


def _build_report(batch: CatalogueImportBatchRow, rows: list[CatalogueStagingRecordRow]) -> ImportReport:
    sample_errors = [
        ImportPreviewRow(
            row_number=r.row_number,
            source_record_id=r.source_record_id,
            validation_status=r.validation_status,
            commit_action=r.commit_action,
            errors=json.loads(r.validation_errors_json or "[]"),
        )
        for r in rows
        if r.validation_status == "rejected"
    ][:25]

    sample_conflicts = [
        ImportPreviewRow(
            row_number=r.row_number,
            source_record_id=r.source_record_id,
            validation_status=r.validation_status,
            commit_action=r.commit_action,
            conflict_details=json.loads(r.conflict_details_json) if r.conflict_details_json else None,
        )
        for r in rows
        if r.validation_status == "conflict"
    ][:25]

    return ImportReport(
        batch_id=batch.id,
        source_name=batch.source_name,
        status=batch.status,
        dry_run=batch.dry_run,
        catalogue_version_id=batch.catalogue_version_id,
        total_rows=batch.total_rows,
        valid_rows=batch.valid_rows,
        rejected_rows=batch.rejected_rows,
        conflict_rows=batch.conflict_rows,
        created_entities=batch.created_entities,
        updated_entities=batch.updated_entities,
        skipped_entities=batch.skipped_entities,
        sample_errors=sample_errors,
        sample_conflicts=sample_conflicts,
        summary=json.loads(batch.summary_json or "{}"),
    )
