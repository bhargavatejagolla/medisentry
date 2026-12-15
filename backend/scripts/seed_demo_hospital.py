"""Idempotent synthetic demonstration seeder for MediSentry Demo Hospital.

Creates clearly labelled [SYNTHETIC] patients, medications, safety assessments,
alerts, and approved clinical evidence sources through real application services.
"""
from __future__ import annotations

from uuid import UUID

from sqlalchemy import select

from app.authorization.permissions import load_authorization_context
from app.db.models import OrganizationRow, PatientRow, ProfileRow
from app.db.session import SessionLocal
from app.intelligence.evidence import EvidenceRegistry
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
                source_name="CDSCO Anticoagulant & NSAID Bleeding Precaution",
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

        db.commit()
        print(f"Seeded {created_patients} synthetic patients and verified evidence sources in {org.name}.")


if __name__ == "__main__":
    main()
