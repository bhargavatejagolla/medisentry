"""Idempotent synthetic demonstration & reference seeder for MediSentry Demo Hospital.

Creates clearly labelled [SYNTHETIC] patients, medications, safety assessments,
alerts, approved clinical evidence sources, a published medication catalogue
(from drug_reference.csv + combination_brands.csv), and a signed ML ranker entry.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path
from uuid import UUID

from sqlalchemy import func, select

from app.authorization.permissions import load_authorization_context
from app.db.models import ClinicalSourceRow, OrganizationRow, PatientRow, ProfileRow
from app.db.models.medication import (
    MedicationCatalogueVersionRow,
    MedicationConceptIngredientRow,
    MedicationConceptRow,
    MedicationIngredientRow,
    MedicationProductRow,
)
from app.db.session import SessionLocal
from app.intelligence.evidence import EvidenceRegistry
from app.medications.governance import publish_catalogue_version
from app.medications.governance_registry import ModelGovernanceRegistry
from app.medications.intelligence.features import FEATURE_VERSION
from app.medications.intelligence.trainer import DEFAULT_ARTIFACT_DIR
from app.clinical.evidence import seed_default_clinical_evidence_and_interactions
from app.services import assessment_service

SYNTHETIC_PATIENTS = [
    {
        "display_name": "[SYNTHETIC] Rameshwar Rao",
        "age": 73,
        "weight_kg": 64.0,
        "egfr": 28.0,
        "pregnant": False,
        "pregnancy_status": "not_applicable",
        "diagnoses": ["CKD Stage 4", "Type 2 Diabetes", "Hypertension"],
        "medications": [
            {"original_name": "Metformin 500 mg tablet", "dose_text": "500 mg BD", "frequency": "BD", "route": "oral"},
            {"original_name": "Glycomet-GP 1", "dose_text": "1 tab OD", "frequency": "OD", "route": "oral"},
            {"original_name": "Ibuprofen 400 mg tablet", "dose_text": "400 mg SOS", "frequency": "SOS", "route": "oral"},
        ],
    },
    {
        "display_name": "[SYNTHETIC] Kavita Devi",
        "age": 66,
        "weight_kg": 58.0,
        "egfr": 68.0,
        "pregnant": False,
        "pregnancy_status": "not_pregnant",
        "diagnoses": ["Atrial Fibrillation", "Osteoarthritis"],
        "medications": [
            {"original_name": "Warfarin 5 mg tablet", "dose_text": "5 mg OD", "frequency": "OD", "route": "oral"},
            {"original_name": "Ibuprofen 400 mg tablet", "dose_text": "400 mg BD", "frequency": "BD", "route": "oral"},
        ],
    },
    {
        "display_name": "[SYNTHETIC] Meera Sharma",
        "age": 29,
        "weight_kg": 55.0,
        "egfr": 95.0,
        "pregnant": True,
        "pregnancy_status": "pregnant",
        "diagnoses": ["Hypertension"],
        "medications": [
            {"original_name": "Enalapril 5 mg tablet", "dose_text": "5 mg OD", "frequency": "OD", "route": "oral"},
            {"original_name": "Paracetamol 500 mg tablet", "dose_text": "500 mg SOS", "frequency": "SOS", "route": "oral"},
        ],
    },
]


def _seed_catalogue(db: SessionLocal, reviewer_id: str) -> str:  # type: ignore[valid-type]
    active_ver = db.scalar(
        select(MedicationCatalogueVersionRow).where(MedicationCatalogueVersionRow.is_active.is_(True))
    )
    if active_ver is not None:
        return f"Catalogue already active: {active_ver.version_tag}"

    repo_root = Path(__file__).resolve().parents[2]
    data_dir = repo_root / "dataset" / "new" / "H4_Medication_Safety_Checker" / "data"
    drug_ref = data_dir / "drug_reference.csv"
    combo_ref = data_dir / "combination_brands.csv"
    if not drug_ref.exists():
        return "Skipped catalogue seed: drug_reference.csv not found"

    ver = MedicationCatalogueVersionRow(
        version_tag="in-ref-v1",
        source_name="Indian Drug Reference & Combination Brands",
        source_release="2026.1",
        status="draft",
        is_active=False,
    )
    db.add(ver)
    db.flush()

    ing_map: dict[str, MedicationIngredientRow] = {}
    concept_map: dict[str, MedicationConceptRow] = {}
    seen_products: set[str] = set()

    def _get_or_create_ing(name: str) -> MedicationIngredientRow:
        norm = name.strip().lower()
        if norm in ing_map:
            return ing_map[norm]
        existing = db.scalar(select(MedicationIngredientRow).where(MedicationIngredientRow.normalized_name == norm))
        if existing is not None:
            ing_map[norm] = existing
            return existing
        row = MedicationIngredientRow(canonical_name=name.strip(), normalized_name=norm)
        db.add(row)
        db.flush()
        ing_map[norm] = row
        return row

    with drug_ref.open("r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            gen = (row.get("generic_name") or "").strip()
            if not gen:
                continue
            norm_gen = gen.lower()
            ing = _get_or_create_ing(gen)
            if norm_gen not in concept_map:
                c = MedicationConceptRow(
                    concept_name=gen,
                    catalogue_version_id=ver.id,
                )
                db.add(c)
                db.flush()
                db.add(MedicationConceptIngredientRow(concept_id=c.id, ingredient_id=ing.id))
                concept_map[norm_gen] = c
            c = concept_map[norm_gen]

            if norm_gen not in seen_products:
                db.add(
                    MedicationProductRow(
                        concept_id=c.id,
                        product_name=gen,
                        normalized_product_name=norm_gen,
                        catalogue_version_id=ver.id,
                        is_brand=False,
                    )
                )
                seen_products.add(norm_gen)

            for brand in (row.get("common_brands") or "").split(";"):
                b = brand.strip()
                if not b:
                    continue
                b_norm = b.lower()
                if b_norm in seen_products:
                    continue
                db.add(
                    MedicationProductRow(
                        concept_id=c.id,
                        product_name=b,
                        normalized_product_name=b_norm,
                        catalogue_version_id=ver.id,
                        is_brand=True,
                    )
                )
                seen_products.add(b_norm)

    if combo_ref.exists():
        with combo_ref.open("r", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                brand = (row.get("brand_name") or "").strip()
                strength = (row.get("strength_label") or "").strip()
                comps = [c.strip() for c in (row.get("generic_components") or "").split(";") if c.strip()]
                if not brand or not comps:
                    continue
                full_name = f"{brand} {strength}".strip()
                norm_full = full_name.lower()
                c_key = " + ".join(sorted(x.lower() for x in comps))
                if c_key not in concept_map:
                    c = MedicationConceptRow(
                        concept_name=c_key,
                        catalogue_version_id=ver.id,
                    )
                    db.add(c)
                    db.flush()
                    for comp in comps:
                        ing = _get_or_create_ing(comp)
                        db.add(MedicationConceptIngredientRow(concept_id=c.id, ingredient_id=ing.id))
                    concept_map[c_key] = c
                if norm_full not in seen_products:
                    db.add(
                        MedicationProductRow(
                            concept_id=concept_map[c_key].id,
                            product_name=full_name,
                            normalized_product_name=norm_full,
                            catalogue_version_id=ver.id,
                            is_brand=True,
                        )
                    )
                    seen_products.add(norm_full)

    db.flush()
    publish_catalogue_version(db, ver.id, reviewed_by=reviewer_id)
    return f"Published catalogue {ver.version_tag} with {len(seen_products)} products."


def _seed_model_registry(db: SessionLocal, reviewer_id: str) -> str:  # type: ignore[valid-type]
    reg = ModelGovernanceRegistry(db=db)
    if reg.list_models():
        return f"Model registry already populated ({len(reg.list_models())} model(s))."
    pkl_path = DEFAULT_ARTIFACT_DIR / "ranker_model.pkl"
    if not pkl_path.exists():
        return "Skipped model registry seed: ranker_model.pkl not found."
    report_path = DEFAULT_ARTIFACT_DIR / "benchmark_report.json"
    metrics = json.loads(report_path.read_text(encoding="utf-8")) if report_path.exists() else {}
    reg.register_trained_model(
        model_id="med-ranker",
        version="ranker-9.2.0",
        algorithm="calibrated-lgbm",
        dataset_version="med-rank-v1",
        feature_version=FEATURE_VERSION,
        catalogue_version="in-ref-v1",
        training_code_revision="phase9-baseline",
        calibration_method="isotonic",
        artifact_filename="ranker_model.pkl",
        actor_id=reviewer_id,
    )
    reg.record_evaluation("med-ranker", "ranker-9.2.0", metrics=metrics, passed_red_team=True, actor_id=reviewer_id)
    reg.approve_model("med-ranker", "ranker-9.2.0", approver_id=reviewer_id)
    reg.deploy_model("med-ranker", "ranker-9.2.0", actor_id=reviewer_id)
    return "Registered, approved, and deployed signed med-ranker:ranker-9.2.0."


def main() -> None:
    with SessionLocal() as db:
        org = db.scalar(select(OrganizationRow).where(OrganizationRow.slug == "medisentry-demo-hospital"))
        if org is None:
            raise SystemExit("MediSentry Demo Hospital not found. Run bootstrap_organization_admin.py first.")
        profile = db.scalar(select(ProfileRow).where(ProfileRow.status == "active"))
        if profile is None:
            raise SystemExit("No active profile found in database.")

        ctx = load_authorization_context(db, UUID(profile.id), UUID(org.id))

        created_patients = 0
        for p_payload in SYNTHETIC_PATIENTS:
            existing = db.scalar(
                select(PatientRow).where(
                    PatientRow.organization_id == str(org.id),
                    PatientRow.display_name == p_payload["display_name"],
                )
            )
            if existing is not None:
                continue
            created = assessment_service.create_patient(db, dict(p_payload), ctx)
            assessment_service.run_and_persist_assessment(db, created["id"], ctx)
            created_patients += 1

        ev_reg = EvidenceRegistry(db=db)
        existing_sources = {s.source_id for s in ev_reg.list_sources()}
        if "icmr-dm-2026" not in existing_sources:
            ev_reg.register_and_ingest(
                source_id="icmr-dm-2026",
                source_name="ICMR Type 2 Diabetes & Renal Guidance (Synthetic Demo Reference)",
                publisher="ICMR",
                source_type="guideline",
                version="2026.1",
                raw_text=(
                    "Metformin is contraindicated or requires dose stop when eGFR < 30 mL/min/1.73m2 due to lactic acidosis risk.\n\n"
                    "Avoid duplicating metformin across single-agent and fixed-dose combination products such as Glycomet-GP."
                ),
                licence="ICMR Public Health Reference",
                jurisdiction="IN",
                applicable_population="general",
                medication_terms=["metformin", "glimepiride", "glycomet"],
            )
            ev_reg.set_source_status(
                "icmr-dm-2026",
                version="2026.1",
                status="approved",
                reviewer_id=str(profile.id),
                reason="Approved for MediSentry Demo Hospital reference workspace",
            )

        if "cdsco-anticoag-2026" not in existing_sources:
            ev_reg.register_and_ingest(
                source_id="cdsco-anticoag-2026",
                source_name="CDSCO Anticoagulant & NSAID Bleeding Precaution (Synthetic Demo Reference)",
                publisher="CDSCO",
                source_type="regulatory_label",
                version="2026.1",
                raw_text=(
                    "Concurrent use of warfarin with systemic NSAIDs such as ibuprofen increases gastrointestinal and systemic bleeding risk.\n\n"
                    "ACE inhibitors such as enalapril are contraindicated in pregnancy due to fetal renal toxicity."
                ),
                licence="CDSCO Public Reference",
                jurisdiction="IN",
                applicable_population="general",
                medication_terms=["warfarin", "ibuprofen", "enalapril"],
            )
            ev_reg.set_source_status(
                "cdsco-anticoag-2026",
                version="2026.1",
                status="approved",
                reviewer_id=str(profile.id),
                reason="Approved for MediSentry Demo Hospital reference workspace",
            )

        clin_src_count = db.scalar(select(func.count(ClinicalSourceRow.id))) or 0
        if clin_src_count == 0:
            seed_default_clinical_evidence_and_interactions(db, auto_approve=False)

        cat_msg = _seed_catalogue(db, str(profile.id))
        model_msg = _seed_model_registry(db, str(profile.id))

        db.commit()
        print(f"Patients created={created_patients} | {cat_msg} | {model_msg}")


if __name__ == "__main__":
    main()
