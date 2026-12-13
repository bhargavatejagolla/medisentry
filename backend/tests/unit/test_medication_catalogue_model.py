from __future__ import annotations

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import (
    Base,
    MedicationCatalogueVersionRow,
    MedicationConceptIngredientRow,
    MedicationConceptRow,
    MedicationIdentifierRow,
    MedicationIngredientRow,
    MedicationManufacturerRow,
    MedicationProductRow,
)


def _session() -> Session:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return Session(engine)


def test_catalogue_preserves_ingredient_concept_product_distinctions() -> None:
    db = _session()
    try:
        version = MedicationCatalogueVersionRow(
            version_tag="test-2026-12",
            source_name="test-source",
            source_release="2026-12",
            status="validated",
        )
        ingredient = MedicationIngredientRow(canonical_name="metformin", normalized_name="metformin")
        manufacturer = MedicationManufacturerRow(name="Example Pharma", normalized_name="example pharma")
        db.add_all([version, ingredient, manufacturer])
        db.flush()

        concept = MedicationConceptRow(
            catalogue_version_id=version.id,
            concept_name="metformin 500 mg oral tablet",
            stable_key="metformin-500-mg-oral-tablet",
            normalized_name="metformin 500 mg oral tablet",
            strength_value=500,
            strength_unit="mg",
            dosage_form="tablet",
            route="oral",
            concept_type="clinical_drug",
        )
        db.add(concept)
        db.flush()
        db.add(MedicationConceptIngredientRow(
            concept_id=concept.id,
            ingredient_id=ingredient.id,
            amount_text="500 mg",
            amount_value=500,
            amount_unit="mg",
            ingredient_role="active",
            is_active_ingredient=True,
        ))
        product = MedicationProductRow(
            concept_id=concept.id,
            catalogue_version_id=version.id,
            product_name="Example Metformin 500",
            normalized_product_name="example metformin 500",
            manufacturer_id=manufacturer.id,
            is_brand=True,
        )
        db.add(product)
        db.flush()
        db.add(MedicationIdentifierRow(
            concept_id=concept.id,
            catalogue_version_id=version.id,
            terminology_system="TEST",
            terminology_code="CONCEPT-001",
            display=concept.concept_name,
            source_name="test-source",
            source_release="2026-12",
            is_preferred=True,
        ))
        db.commit()

        assert db.scalar(select(MedicationConceptRow).where(MedicationConceptRow.stable_key == "metformin-500-mg-oral-tablet")) is not None
        assert product.manufacturer_id == manufacturer.id
        assert len(concept.ingredients) == 1
        assert concept.ingredients[0].ingredient.canonical_name == "metformin"
    finally:
        db.close()


def test_identifier_requires_exactly_one_catalogue_target() -> None:
    db = _session()
    try:
        ingredient = MedicationIngredientRow(canonical_name="aspirin")
        concept = MedicationConceptRow(concept_name="aspirin 75 mg oral tablet")
        db.add_all([ingredient, concept])
        db.flush()
        db.add(MedicationIdentifierRow(
            ingredient_id=ingredient.id,
            terminology_system="TEST",
            terminology_code="BAD-001",
            source_name="test-source",
        ))
        db.commit()
        db.add(MedicationIdentifierRow(
            ingredient_id=ingredient.id,
            concept_id=concept.id,
            terminology_system="TEST",
            terminology_code="BAD-002",
            source_name="test-source",
        ))
        with pytest.raises(IntegrityError):
            db.commit()
    finally:
        db.close()


def test_only_one_published_catalogue_version_can_be_active_per_source() -> None:
    db = _session()
    try:
        db.add(MedicationCatalogueVersionRow(version_tag="rxnorm-1", source_name="RxNorm", status="published", is_active=True))
        db.commit()
        db.add(MedicationCatalogueVersionRow(version_tag="rxnorm-2", source_name="RxNorm", status="published", is_active=True))
        with pytest.raises(IntegrityError):
            db.commit()
    finally:
        db.close()
