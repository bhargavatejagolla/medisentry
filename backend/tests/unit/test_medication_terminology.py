from __future__ import annotations

from collections.abc import Iterator

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db.models import (
    Base,
    MedicationCatalogueVersionRow,
    MedicationConceptIngredientRow,
    MedicationConceptRow,
    MedicationIngredientRow,
    MedicationProductRow,
)
from app.medications.terminology import (
    TerminologyValidationError,
    inspect_combination_ingredient_mappings,
    list_entity_terminology_mappings,
    register_terminology_mapping,
    resolve_by_terminology_code,
    seed_terminology_systems,
)


@pytest.fixture
def db() -> Iterator[Session]:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    session = Session(engine)
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def _seed_catalogue(db: Session) -> tuple[MedicationCatalogueVersionRow, MedicationIngredientRow, MedicationIngredientRow, MedicationConceptRow, MedicationProductRow, MedicationProductRow]:
    ver = MedicationCatalogueVersionRow(
        version_tag="az-2026-12", source_name="A-Z Indian Dataset", status="published", is_active=True
    )
    amox = MedicationIngredientRow(canonical_name="Amoxicillin")
    clav = MedicationIngredientRow(canonical_name="Clavulanic Acid")
    concept = MedicationConceptRow(
        concept_name="Amoxicillin 500 mg + Clavulanic Acid 125 mg Oral Tablet",
        dosage_form="tablet",
        route="oral",
    )
    db.add_all([ver, amox, clav])
    db.flush()
    concept.catalogue_version_id = ver.id
    db.add(concept)
    db.flush()
    db.add_all([
        MedicationConceptIngredientRow(
            concept_id=concept.id, ingredient_id=amox.id, amount_value=500, amount_unit="mg", sort_order=1
        ),
        MedicationConceptIngredientRow(
            concept_id=concept.id, ingredient_id=clav.id, amount_value=125, amount_unit="mg", sort_order=2
        ),
    ])
    prod_brand = MedicationProductRow(
        concept_id=concept.id,
        product_name="Augmentin 625 Duo Tablet",
        is_brand=True,
        catalogue_version_id=ver.id,
    )
    prod_generic = MedicationProductRow(
        concept_id=concept.id,
        product_name="Amoxycillin & Clavulanate Potassium 625 mg Tablet",
        is_brand=False,
        catalogue_version_id=ver.id,
    )
    db.add_all([prod_brand, prod_generic])
    db.flush()
    return ver, amox, clav, concept, prod_brand, prod_generic


def test_seed_terminology_systems_is_idempotent(db: Session) -> None:
    first = seed_terminology_systems(db)
    second = seed_terminology_systems(db)
    assert set(first.keys()) == set(second.keys())
    assert "rxnorm" in first
    assert "az_india_csv_id" in first
    assert "drugsetu_product_id" in first


def test_unmapped_entity_remains_valid(db: Session) -> None:
    _, amox, _, _, _, _ = _seed_catalogue(db)
    summary = list_entity_terminology_mappings(db, "ingredient", amox.id)
    assert summary["overall_status"] == "unmapped"
    assert summary["has_conflicts"] is False
    assert summary["mappings"] == []


def test_rejects_invented_blank_code_and_semantic_mismatch(db: Session) -> None:
    _, amox, _, _, _, _ = _seed_catalogue(db)
    with pytest.raises(TerminologyValidationError):
        register_terminology_mapping(
            db,
            target_type="ingredient",
            target_id=amox.id,
            terminology_system="unii",
            terminology_code="   ",
            source_name="DailyMed",
        )
    with pytest.raises(TerminologyValidationError):
        register_terminology_mapping(
            db,
            target_type="ingredient",
            target_id=amox.id,
            terminology_system="ndc",
            terminology_code="00093-2263-01",
            source_name="openFDA",
        )


def test_conflicting_mapping_preserved_without_overwriting_verified(db: Session) -> None:
    ver, amox, _, _, _, _ = _seed_catalogue(db)
    first = register_terminology_mapping(
        db,
        target_type="ingredient",
        target_id=amox.id,
        terminology_system="rxnorm",
        terminology_code="723",
        term_type="IN",
        display="amoxicillin",
        mapping_status="verified",
        source_name="DailyMed",
        catalogue_version_id=ver.id,
    )
    second = register_terminology_mapping(
        db,
        target_type="ingredient",
        target_id=amox.id,
        terminology_system="rxnorm",
        terminology_code="999999",
        term_type="IN",
        display="conflicting candidate",
        mapping_status="verified",
        source_name="ExternalFeed",
        catalogue_version_id=ver.id,
    )
    assert first.mapping_status == "verified"
    assert second.mapping_status == "conflicting"
    summary = list_entity_terminology_mappings(db, "ingredient", amox.id)
    assert summary["overall_status"] == "conflicting"
    assert summary["has_conflicts"] is True
    assert len(summary["mappings"]) == 2
    assert summary["mappings"][0]["evidence_count"] == 1


def test_one_code_to_multiple_products_and_multiple_sources_per_product(db: Session) -> None:
    ver, _, _, _, prod_brand, prod_generic = _seed_catalogue(db)
    register_terminology_mapping(
        db,
        target_type="product",
        target_id=prod_brand.id,
        terminology_system="dailymed_spl_setid",
        terminology_code="setid-shared-123",
        source_name="DailyMed",
        catalogue_version_id=ver.id,
    )
    register_terminology_mapping(
        db,
        target_type="product",
        target_id=prod_generic.id,
        terminology_system="dailymed_spl_setid",
        terminology_code="setid-shared-123",
        source_name="DailyMed",
        catalogue_version_id=ver.id,
    )
    register_terminology_mapping(
        db,
        target_type="product",
        target_id=prod_brand.id,
        terminology_system="az_india_csv_id",
        terminology_code="1",
        source_name="A-Z Indian Dataset",
        catalogue_version_id=ver.id,
    )
    matches = resolve_by_terminology_code(db, "dailymed_spl_setid", "setid-shared-123")
    assert len(matches) == 2
    brand_summary = list_entity_terminology_mappings(db, "product", prod_brand.id)
    assert len(brand_summary["mappings"]) == 2


def test_combination_concept_maps_each_ingredient_independently(db: Session) -> None:
    ver, amox, clav, concept, _, _ = _seed_catalogue(db)
    register_terminology_mapping(
        db,
        target_type="ingredient",
        target_id=amox.id,
        terminology_system="unii",
        terminology_code="804826J2HU",
        mapping_status="verified",
        source_name="DailyMed",
        catalogue_version_id=ver.id,
    )
    register_terminology_mapping(
        db,
        target_type="ingredient",
        target_id=clav.id,
        terminology_system="unii",
        terminology_code="23521W1S24",
        mapping_status="verified",
        source_name="DailyMed",
        catalogue_version_id=ver.id,
    )
    report = inspect_combination_ingredient_mappings(db, concept.id)
    assert len(report) == 2
    assert report[0]["canonical_name"] == "Amoxicillin"
    assert report[0]["terminology"]["overall_status"] == "verified"
    assert report[1]["canonical_name"] == "Clavulanic Acid"
    assert report[1]["terminology"]["overall_status"] == "verified"
