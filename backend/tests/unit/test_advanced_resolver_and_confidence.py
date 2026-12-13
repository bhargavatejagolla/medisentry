from __future__ import annotations

from decimal import Decimal

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.db.base import Base
from app.db.models.identity import ProfileRow
from app.db.models.medication import (
    MedicationCatalogueVersionRow,
    MedicationConceptRow,
    MedicationIngredientRow,
    MedicationProductRow,
    ProductIngredientStrengthRow,
)
from app.medications.aliases import register_alias
from app.medications.attributes import seed_attribute_terminology
from app.medications.governance import publish_catalogue_version
from app.medications.resolver import ResolverInput, resolve_medication_against_catalogue


def _mem_session() -> Session:
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)()


def test_advanced_resolver_strength_formulation_and_outcomes() -> None:
    db = _mem_session()
    try:
        df_terms, rt_terms, rel_terms = seed_attribute_terminology(db)
        reviewer = ProfileRow(display_name="Dr. Sen")
        v1 = MedicationCatalogueVersionRow(
            version_tag="v1-pub", source_name="local", status="published", is_active=True
        )
        v2 = MedicationCatalogueVersionRow(
            version_tag="v2-draft", source_name="local", status="draft", is_active=False
        )
        ing_met = MedicationIngredientRow(canonical_name="Metformin", normalized_name="metformin")
        ing_amox = MedicationIngredientRow(canonical_name="Amoxicillin", normalized_name="amoxicillin")
        c_met = MedicationConceptRow(catalogue_version_id=v1.id, concept_name="Metformin 500mg Tablet")
        c_amox_tab = MedicationConceptRow(catalogue_version_id=v1.id, concept_name="Amoxicillin 500mg Tablet")
        c_amox_susp = MedicationConceptRow(catalogue_version_id=v1.id, concept_name="Amoxicillin 500mg/5mL Suspension")
        db.add_all([reviewer, v1, v2, ing_met, ing_amox, c_met, c_amox_tab, c_amox_susp])
        db.flush()

        p_met = MedicationProductRow(
            concept_id=c_met.id,
            product_name="Glycomet",
            normalized_product_name="glycomet",
            catalogue_version_id=v1.id,
            dosage_form_id=df_terms["tablet"].id,
            route_id=rt_terms["oral"].id,
            release_characteristic_id=rel_terms["immediate_release"].id,
            is_brand=True,
        )
        p_amox_tab = MedicationProductRow(
            concept_id=c_amox_tab.id,
            product_name="Amoxil Tablet",
            normalized_product_name="amoxil tablet",
            catalogue_version_id=v1.id,
            dosage_form_id=df_terms["tablet"].id,
            route_id=rt_terms["oral"].id,
            is_brand=True,
        )
        p_amox_susp = MedicationProductRow(
            concept_id=c_amox_susp.id,
            product_name="Amoxil Suspension",
            normalized_product_name="amoxil suspension",
            catalogue_version_id=v1.id,
            dosage_form_id=df_terms["oral_suspension"].id,
            route_id=rt_terms["oral"].id,
            is_brand=True,
        )
        p_v2_only = MedicationProductRow(
            concept_id=c_met.id,
            product_name="V2OnlyMed",
            normalized_product_name="v2onlymed",
            catalogue_version_id=v2.id,
            is_brand=True,
        )
        db.add_all([p_met, p_amox_tab, p_amox_susp, p_v2_only])
        db.flush()

        db.add_all(
            [
                ProductIngredientStrengthRow(
                    product_id=p_met.id,
                    ingredient_id=ing_met.id,
                    raw_strength_text="500 mg",
                    raw_strength_value=Decimal("500"),
                    raw_strength_unit="mg",
                    normalized_strength_value=Decimal("500"),
                    normalized_strength_unit="mg",
                    is_concentration=False,
                    verification_status="verified",
                ),
                ProductIngredientStrengthRow(
                    product_id=p_amox_tab.id,
                    ingredient_id=ing_amox.id,
                    raw_strength_text="500 mg",
                    raw_strength_value=Decimal("500"),
                    raw_strength_unit="mg",
                    normalized_strength_value=Decimal("500"),
                    normalized_strength_unit="mg",
                    is_concentration=False,
                    verification_status="verified",
                ),
                ProductIngredientStrengthRow(
                    product_id=p_amox_susp.id,
                    ingredient_id=ing_amox.id,
                    raw_strength_text="500 mg/5 mL",
                    raw_strength_value=Decimal("500"),
                    raw_strength_unit="mg",
                    normalized_strength_value=Decimal("500"),
                    normalized_strength_unit="mg",
                    denominator_value=Decimal("5"),
                    denominator_unit="mL",
                    normalized_concentration_value=Decimal("100"),
                    normalized_concentration_unit="mg/mL",
                    is_concentration=True,
                    verification_status="verified",
                ),
            ]
        )
        db.flush()

        # 1. Exact product + unit conversion equivalence (0.5 g == 500 mg) -> confirmed_automatically
        res_exact = resolve_medication_against_catalogue(db, ResolverInput("Glycomet 0.5g Tablet"))
        assert res_exact.outcome == "confirmed_automatically"
        assert res_exact.requires_clinician_review is False
        assert res_exact.selected_candidate is not None
        assert res_exact.selected_candidate.product_id == p_met.id
        assert res_exact.selected_candidate.evidence.strength_match == "exact"

        # 2. Fuzzy typo -> NEVER confirmed_automatically
        res_fuzzy = resolve_medication_against_catalogue(db, ResolverInput("Glcomet 500mg"))
        assert res_fuzzy.outcome == "candidate"
        assert res_fuzzy.requires_clinician_review is True
        assert res_fuzzy.selected_candidate is None
        assert res_fuzzy.candidates[0].confidence.calibrated_confidence <= 0.84

        # 3. Concentration input ranks Suspension above Tablet
        res_conc = resolve_medication_against_catalogue(db, ResolverInput("Amoxil 500mg/5ml"))
        assert res_conc.candidates[0].product_id == p_amox_susp.id
        assert res_conc.candidates[0].evidence.strength_match == "exact"

        # 4. Ambiguous verified alias across two products -> ambiguous
        register_alias(
            db,
            alias_text="SharedAmox",
            alias_type="brand_alias",
            target_type="product",
            target_id=p_amox_tab.id,
            source_name="curated",
            verification_status="verified",
            approval_status="approved",
            reviewed_by=reviewer.id,
            catalogue_version_id=v1.id,
        )
        register_alias(
            db,
            alias_text="SharedAmox",
            alias_type="brand_alias",
            target_type="product",
            target_id=p_amox_susp.id,
            source_name="curated",
            verification_status="verified",
            approval_status="approved",
            reviewed_by=reviewer.id,
            catalogue_version_id=v1.id,
        )
        res_ambig = resolve_medication_against_catalogue(db, ResolverInput("SharedAmox"))
        assert res_ambig.outcome == "ambiguous"
        assert res_ambig.requires_clinician_review is True
        assert len(res_ambig.candidates) >= 2

        # 5. Explicitly rejected alias -> rejected
        register_alias(
            db,
            alias_text="BadAliasXYZ",
            alias_type="curated_misspelling",
            target_type="product",
            target_id=p_met.id,
            source_name="curated",
            verification_status="rejected",
            approval_status="rejected",
            reviewed_by=reviewer.id,
            catalogue_version_id=v1.id,
        )
        res_rej = resolve_medication_against_catalogue(db, ResolverInput("BadAliasXYZ"))
        assert res_rej.outcome == "rejected"

        # 6. Version isolation: V2OnlyMed not found in active v1, found when requesting v2
        assert resolve_medication_against_catalogue(db, ResolverInput("V2OnlyMed")).outcome == "unmatched"
        res_v2 = resolve_medication_against_catalogue(
            db, ResolverInput("V2OnlyMed", catalogue_version_id=v2.id)
        )
        assert res_v2.candidates[0].product_id == p_v2_only.id
        assert res_v2.outcome == "candidate"  # missing ingredient/strength evidence requires review
        assert res_v2.catalogue_version_id == v2.id

        # 7. Route mismatch blocks auto-confirmation ("Glycomet 500mg IV" vs oral product)
        res_route_mismatch = resolve_medication_against_catalogue(db, ResolverInput("Glycomet 500mg IV"))
        assert res_route_mismatch.outcome == "candidate"
        assert res_route_mismatch.requires_clinician_review is True
        assert res_route_mismatch.candidates[0].evidence.formulation_match == "mismatch"

        # 8. Governance publish transitions v2 -> published & retires v1; non-existent version fails closed
        pub_v2 = publish_catalogue_version(db, v2.id, reviewed_by=reviewer.id)
        assert pub_v2.is_active is True
        assert pub_v2.status == "published"
        db.refresh(v1)
        assert v1.is_active is False
        assert v1.status == "retired"
        assert resolve_medication_against_catalogue(
            db, ResolverInput("Glycomet", catalogue_version_id="missing-ver")
        ).outcome == "unmatched"
    finally:
        db.close()
