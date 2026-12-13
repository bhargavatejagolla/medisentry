from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from app.db.base import Base
from app.db.models.identity import ProfileRow
from app.db.models.medication import (
    MedicationAliasRow,
    MedicationConceptRow,
    MedicationIngredientRow,
    MedicationProductRow,
    ProductIngredientStrengthRow,
)
from app.domain.reference import ReferenceData
from app.domain.schemas import MedicationReference, PatientMedicationInput
from app.engine.normalizer import parse_medication_input
from app.engine.resolver import MedicationResolver
from app.medications.aliases import (
    AliasValidationError,
    approve_alias_suggestion,
    propose_alias_suggestion,
    register_alias,
    reject_alias_suggestion,
    retire_alias,
    search_aliases,
)
from app.medications.attributes import (
    IngredientStrengthSpec,
    ProductSnapshot,
    UnsupportedUnitConversionError,
    compare_products,
    convert_unit,
    detect_attribute_conflicts,
    normalize_strength,
    parse_strength_expression,
    record_attribute_evidence,
    resolve_release_characteristic,
)
from app.medications.ingestion import commit_import_batch, stage_source_records
from app.medications.ingestion.adapters import AZIndiaCSVAdapter


def _mem_session() -> Session:
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)()


def test_strength_and_concentration_normalization_and_iu_guard() -> None:
    # 0.5 g == 500 mg
    s_gram = normalize_strength(parse_strength_expression("0.5 g"))
    s_mg = normalize_strength(parse_strength_expression("500 mg"))
    assert s_gram.normalized_value == Decimal("500")
    assert s_gram.normalized_unit == "mg"
    assert s_gram.normalized_value == s_mg.normalized_value

    # 500 mg/5 mL retains raw numerator/denominator AND computes 100 mg/mL
    conc = normalize_strength(parse_strength_expression("500 mg/5 mL"))
    assert conc.parsed.is_concentration is True
    assert conc.parsed.raw_value == Decimal("500")
    assert conc.parsed.denominator_value == Decimal("5")
    assert conc.parsed.denominator_unit == "mL"
    assert conc.normalized_concentration_value == Decimal("100")
    assert conc.normalized_concentration_unit == "mg/mL"

    # IU cannot convert to mg
    with pytest.raises(UnsupportedUnitConversionError):
        convert_unit(Decimal("1000"), "IU", "mg")


def test_release_characteristic_never_assumes_immediate_when_unspecified() -> None:
    rel_unknown = resolve_release_characteristic(None, product_name_tokens="Amoxicillin 500 Tablet")
    assert rel_unknown.code == "unknown"
    assert rel_unknown.verification_status == "missing"

    rel_sr = resolve_release_characteristic(None, product_name_tokens="Metformin 500 SR Tablet")
    assert rel_sr.code == "sustained_release"


def test_adversarial_product_comparisons() -> None:
    amox_tab = ProductSnapshot(
        product_id="p1",
        concept_id="c1",
        ingredients=(IngredientStrengthSpec("amoxicillin", Decimal("500"), "mg"),),
        dosage_form_code="tablet",
        route_code="oral",
        release_characteristic_code="immediate_release",
    )
    amox_susp = ProductSnapshot(
        product_id="p2",
        concept_id="c2",
        ingredients=(
            IngredientStrengthSpec(
                "amoxicillin",
                Decimal("500"),
                "mg",
                Decimal("100"),
                "mg/mL",
                is_concentration=True,
            ),
        ),
        dosage_form_code="oral_suspension",
        route_code="oral",
        release_characteristic_code="immediate_release",
    )
    assert compare_products(amox_tab, amox_susp).outcome == "same_ingredients_different_strength"

    amox_tab_er = ProductSnapshot(
        product_id="p3",
        concept_id="c3",
        ingredients=(IngredientStrengthSpec("amoxicillin", Decimal("500"), "mg"),),
        dosage_form_code="tablet",
        route_code="oral",
        release_characteristic_code="extended_release",
    )
    assert compare_products(amox_tab, amox_tab_er).outcome == "different_release_characteristic"

    amox_iv = ProductSnapshot(
        product_id="p4",
        concept_id="c4",
        ingredients=(IngredientStrengthSpec("amoxicillin", Decimal("500"), "mg"),),
        dosage_form_code="injection",
        route_code="intravenous",
        release_characteristic_code="immediate_release",
    )
    assert compare_products(amox_tab, amox_iv).outcome == "same_ingredients_different_route"

    combo = ProductSnapshot(
        product_id="p5",
        concept_id="c5",
        ingredients=(
            IngredientStrengthSpec("amoxicillin", Decimal("500"), "mg"),
            IngredientStrengthSpec("clavulanic acid", Decimal("125"), "mg"),
        ),
        dosage_form_code="tablet",
        route_code="oral",
        release_characteristic_code="immediate_release",
    )
    assert compare_products(amox_tab, combo).outcome == "partial_composition_match"

    missing_strength = ProductSnapshot(
        product_id="p6",
        concept_id="c6",
        ingredients=(IngredientStrengthSpec("amoxicillin", verification_status="missing"),),
        dosage_form_code="tablet",
        route_code="oral",
        release_characteristic_code="immediate_release",
    )
    res_missing = compare_products(amox_tab, missing_strength)
    assert res_missing.outcome == "insufficient_information"
    assert "strength:amoxicillin" in res_missing.missing_attributes


def test_attribute_conflict_detection_and_alias_governance() -> None:
    db = _mem_session()
    try:
        reviewer = ProfileRow(display_name="Dr. Rao")
        ing = MedicationIngredientRow(canonical_name="Amoxicillin")
        concept = MedicationConceptRow(concept_name="Amoxicillin 500mg Tablet")
        db.add_all([reviewer, ing, concept])
        db.flush()

        p1 = MedicationProductRow(concept_id=concept.id, product_name="Mox 500", is_brand=True)
        p2 = MedicationProductRow(concept_id=concept.id, product_name="Novamox 500", is_brand=True)
        db.add_all([p1, p2])
        db.flush()

        # Two sources disagree on dosage form -> conflict detected
        record_attribute_evidence(
            db,
            product_id=p1.id,
            attribute_name="dosage_form",
            raw_value="Tablet",
            proposed_canonical_value="tablet",
            source_name="india_az_csv",
        )
        record_attribute_evidence(
            db,
            product_id=p1.id,
            attribute_name="dosage_form",
            raw_value="Capsule",
            proposed_canonical_value="capsule",
            source_name="openfda",
        )
        conflicts = detect_attribute_conflicts(db, p1.id)
        assert len(conflicts) == 1
        assert conflicts[0].distinct_values == ["capsule", "tablet"]

        # DrugSetu cannot be persisted as catalogue alias
        with pytest.raises(AliasValidationError, match="live-only"):
            register_alias(
                db,
                alias_text="Mox",
                alias_type="brand_alias",
                target_type="product",
                target_id=p1.id,
                source_name="drugsetu_live",
            )

        # Fuzzy suggestion cannot auto-verify
        sugg = propose_alias_suggestion(
            db,
            proposed_alias="Moxx 500",
            target_type="product",
            target_id=p1.id,
            suggestion_method="fuzzy",
            confidence=0.88,
        )
        assert sugg.review_status == "pending"
        assert search_aliases(db, "Moxx 500").candidates == []

        # Approve suggestion -> becomes verified
        promoted = approve_alias_suggestion(db, sugg.id, reviewed_by=reviewer.id)
        assert promoted.verification_status == "verified"
        found = search_aliases(db, "Moxx 500")
        assert len(found.candidates) == 1
        assert found.candidates[0].target_id == p1.id

        # Rejecting a suggestion prevents promotion
        sugg_bad = propose_alias_suggestion(
            db,
            proposed_alias="WrongMed",
            target_type="product",
            target_id=p1.id,
            suggestion_method="phonetic",
            confidence=0.65,
        )
        reject_alias_suggestion(db, sugg_bad.id, reviewed_by=reviewer.id, rejection_reason="Wrong drug")
        with pytest.raises(AliasValidationError, match="rejected"):
            approve_alias_suggestion(db, sugg_bad.id, reviewed_by=reviewer.id)

        # Colliding alias pointing to two products returns ambiguity=True
        register_alias(
            db,
            alias_text="Amox 500",
            alias_type="brand_alias",
            target_type="product",
            target_id=p1.id,
            source_name="curated",
            verification_status="verified",
            approval_status="approved",
            reviewed_by=reviewer.id,
        )
        register_alias(
            db,
            alias_text="Amox 500",
            alias_type="brand_alias",
            target_type="product",
            target_id=p2.id,
            source_name="curated",
            verification_status="verified",
            approval_status="approved",
            reviewed_by=reviewer.id,
        )
        collision = search_aliases(db, "Amox 500")
        assert collision.is_ambiguous is True
        assert {c.target_id for c in collision.candidates} == {p1.id, p2.id}

        # Retired alias is excluded
        retire_alias(db, promoted.id, reviewed_by=reviewer.id, valid_until=date.today() - timedelta(days=1))
        assert search_aliases(db, "Moxx 500").candidates == []
    finally:
        db.close()


def test_normalizer_preserves_attributes_and_resolver_handles_alias_collisions() -> None:
    parsed = parse_medication_input("Augmentin 625 SR Tablet 500mg/5ml")
    assert parsed.raw_text == "Augmentin 625 SR Tablet 500mg/5ml"
    assert parsed.normalized_name == "augmentin 625"
    assert parsed.strength_text == "500mg/5ml"
    assert "tablet" in parsed.dosage_form_tokens
    assert "sr" in parsed.release_tokens

    ref = ReferenceData()
    ref.medications["m1"] = MedicationReference(med_id="m1", generic_name="Amoxicillin", drug_class="Penicillin")
    ref.medications["m2"] = MedicationReference(med_id="m2", generic_name="Ampicillin", drug_class="Penicillin")
    ref.build_indexes()
    ref.register_verified_alias("mox", "m1")
    ref.register_verified_alias("shared alias", "m1")
    ref.register_verified_alias("shared alias", "m2")

    resolver = MedicationResolver(ref)
    single = resolver.resolve(PatientMedicationInput(original_name="Mox"), 0)
    assert single.med_id == "m1"
    assert single.method == "exact_alias"

    ambig = resolver.resolve(PatientMedicationInput(original_name="Shared Alias"), 1)
    assert ambig.ambiguity is True
    assert ambig.method == "unresolved"
    assert {c.med_id for c in ambig.candidates} == {"m1", "m2"}


def test_ingestion_populates_strengths_attributes_and_provisional_aliases(tmp_path: Path) -> None:
    csv_path = tmp_path / "az_combo.csv"
    csv_path.write_text(
        "id,name,price(₹),Is_discontinued,manufacturer_name,type,pack_size_label,short_composition1,short_composition2\n"
        '101,Augmentin 625 Duo Tablet,223.42,FALSE,GSK,allopathy,strip of 10 tablets,"Amoxycillin  (500mg) ","Clavulanic Acid (125mg) "\n',
        encoding="utf-8",
    )
    db = _mem_session()
    try:
        batch = stage_source_records(db, AZIndiaCSVAdapter(csv_path).fetch_records())
        report = commit_import_batch(db, batch.id, version_tag="az-46-47-test")
        assert report.created_entities == 1

        strengths = list(db.scalars(select(ProductIngredientStrengthRow)).all())
        assert len(strengths) == 2
        assert {s.normalized_strength_value for s in strengths} == {Decimal("500.000000"), Decimal("125.000000")}

        aliases = list(db.scalars(select(MedicationAliasRow)).all())
        assert len(aliases) == 1
        assert aliases[0].verification_status == "provisional"
        assert aliases[0].approval_status == "pending"
    finally:
        db.close()
