from __future__ import annotations

import hashlib
from datetime import UTC, date, datetime
from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.authorization.permissions import AuthorizationContext
from app.db.models import (
    Base,
    OrganizationMembershipRow,
    OrganizationRow,
    PatientAccessRow,
    PatientDocumentRow,
    PatientMedicationRow,
    PatientRow,
    PrescriptionMedicationDraftRow,
    PrescriptionReconciliationAnalysisRow,
    PrescriptionVerificationRow,
    ProfileRow,
    RoleRow,
)
from app.prescriptions import service as prescription_service
from app.prescriptions.extraction.service import persist_extraction_for_job
from app.prescriptions.ocr.contracts import OCRDocumentResult, OCRPageResult, OCRTextBlock
from app.prescriptions.reconciliation.service import (
    list_reconciliation_analyses,
    run_prescription_reconciliation_analysis,
)


def _mem_db() -> Session:
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)()


def _seed(db: Session, *, allergy_status: str = "no_known_allergies") -> tuple[AuthorizationContext, AuthorizationContext, PatientRow, PatientDocumentRow]:
    org_id, role_id, patient_id, doc_id = str(uuid4()), str(uuid4()), str(uuid4()), str(uuid4())
    user_a, user_b = uuid4(), uuid4()
    db.add(OrganizationRow(id=org_id, name="Recon Clinic", slug=f"rec-{org_id[:8]}", status="active"))
    db.add(RoleRow(id=role_id, name="clinician", description="Clinician"))
    db.add(ProfileRow(id=str(user_a), email="ra@rec.org", display_name="Dr A", status="active"))
    db.add(ProfileRow(id=str(user_b), email="rb@rec.org", display_name="Dr B", status="active"))
    db.add(OrganizationMembershipRow(id=str(uuid4()), organization_id=org_id, user_id=str(user_a), role_id=role_id, status="active"))
    db.add(OrganizationMembershipRow(id=str(uuid4()), organization_id=org_id, user_id=str(user_b), role_id=role_id, status="active"))
    patient = PatientRow(
        id=patient_id, organization_id=org_id, created_by=str(user_a),
        display_name="Sita Devi", age=67, allergy_status=allergy_status,
    )
    db.add(patient)
    db.add(PatientAccessRow(id=str(uuid4()), organization_id=org_id, patient_id=patient_id, user_id=str(user_a), access_level="write", granted_by=str(user_a)))
    doc = PatientDocumentRow(
        id=doc_id, organization_id=org_id, patient_id=patient_id, uploaded_by=str(user_a),
        bucket_id="patient-documents", object_path=f"{org_id}/{patient_id}/{doc_id}_rx.png",
        original_filename="rx.png", content_type="image/png", size_bytes=256,
        sha256_hex=hashlib.sha256(b"rx").hexdigest(), status="active",
    )
    db.add(doc)
    db.commit()

    perms = frozenset({"patient.read", "patient.update", "document.upload", "document.read"})
    ctx_a = AuthorizationContext(user_id=user_a, organization_id=UUID(org_id), membership_id=uuid4(), permissions=perms, role_keys=frozenset({"clinician"}))
    ctx_b = AuthorizationContext(user_id=user_b, organization_id=UUID(org_id), membership_id=uuid4(), permissions=perms, role_keys=frozenset({"clinician"}))
    return ctx_a, ctx_b, patient, doc


def test_demos_a_b_c_completeness_contradictions_duplicates_and_verification_gate() -> None:
    db = _mem_db()
    ctx_a, ctx_b, patient, doc = _seed(db)
    job = prescription_service.enqueue_prescription_job(db, ctx_a, patient.id, doc.id)

    blocks = [
        # Demo A: Metformin 500 mg with unreadable frequency
        OCRTextBlock(text="1. Tab Metformin 500 mg - 1 tablet frequency unclear", confidence=0.92, bounding_box=[20, 40, 480, 70], page_number=1, reading_order=0),
        # Demo B: Conflicting strength on same row
        OCRTextBlock(text="2. Tab Telma 40 mg 80 mg OD", confidence=0.93, bounding_box=[20, 90, 450, 120], page_number=1, reading_order=1),
        # Demo C: Exact duplicate rows
        OCRTextBlock(text="3. Tab Ecosprin 75 mg OD", confidence=0.95, bounding_box=[20, 140, 400, 170], page_number=1, reading_order=2),
        OCRTextBlock(text="3. Tab Ecosprin 75 mg OD", confidence=0.95, bounding_box=[20, 190, 400, 220], page_number=1, reading_order=3),
    ]
    ocr = OCRDocumentResult(
        document_id=doc.id, engine_name="paddleocr", engine_version="3.8.0", model_version="PP-OCRv4",
        preprocessing_profile="basic",
        pages=[OCRPageResult(page_number=1, blocks=blocks, full_text="\n".join(b.text for b in blocks), mean_confidence=0.94, processing_time_ms=25, status="completed")],
        status="completed", total_processing_time_ms=25,
    )
    _exts, drafts = persist_extraction_for_job(db, job, ocr, actor_id=str(ctx_a.user_id))
    assert len(drafts) == 4

    # Run before verification -> verification gate blocks definitive comparison, emits awaiting_verification
    report = run_prescription_reconciliation_analysis(db, ctx_a, patient.id, job.id)
    assert report.summary.verification_gate.gate_passed is False
    types = {f.finding_type for f in report.findings}
    assert "unreadable_dosage_information" in types
    assert "conflicting_strength" in types
    assert "possible_exact_duplicate" in types
    assert "awaiting_verification" in types
    # Never uses the phrase "medication error" for unconfirmed findings
    assert all("medication error" not in f.explanation.lower() for f in report.findings)
    # Duplicate rows were NOT deleted
    assert len(db.scalars(select(PrescriptionMedicationDraftRow).where(PrescriptionMedicationDraftRow.job_id == job.id)).all()) == 4

    # Patient isolation check
    with pytest.raises(HTTPException) as exc:
        list_reconciliation_analyses(db, ctx_b, patient.id, job.id)
    assert exc.value.status_code == 404


def test_demos_d_e_f_current_historical_and_incomplete_history() -> None:
    db = _mem_db()
    ctx_a, _ctx_b, patient, doc = _seed(db, allergy_status="unknown")

    # Existing current Metformin 500 mg + historical discontinued Atorvastatin 10 mg
    med_curr = PatientMedicationRow(
        id=str(uuid4()), patient_id=patient.id, original_name="Metformin", normalized_name="metformin",
        strength="500 mg", dose="1 tablet", route="Oral", frequency="BD",
        status="active", verification_status="verified", source="clinician",
    )
    med_hist = PatientMedicationRow(
        id=str(uuid4()), patient_id=patient.id, original_name="Atorvastatin", normalized_name="atorvastatin",
        strength="10 mg", dose="1 tablet", route="Oral", frequency="HS",
        status="discontinued", verification_status="verified", source="clinician",
        start_date=date(2025, 1, 10), end_date=date(2025, 6, 15),
        discontinued_at=datetime(2025, 6, 15, tzinfo=UTC), discontinuation_reason="Completed course",
    )
    db.add_all([med_curr, med_hist])
    db.commit()

    job = prescription_service.enqueue_prescription_job(db, ctx_a, patient.id, doc.id)
    blocks = [
        # Demo D: Metformin 850 mg vs current Metformin 500 mg -> possible_strength_change
        OCRTextBlock(text="1. Tab Metformin 850 mg - 1 tablet BD", confidence=0.96, bounding_box=[20, 40, 450, 70], page_number=1, reading_order=0),
        # Demo E: Atorvastatin 10 mg vs discontinued Atorvastatin -> possible_restart
        OCRTextBlock(text="2. Tab Atorvastatin 10 mg - 1 tablet HS", confidence=0.96, bounding_box=[20, 90, 450, 120], page_number=1, reading_order=1),
        # Demo F: Telmisartan 40 mg absent from incomplete history -> incomplete_history_possible_new_medication
        OCRTextBlock(text="3. Tab Telmisartan 40 mg - 1 tablet OD", confidence=0.96, bounding_box=[20, 140, 450, 170], page_number=1, reading_order=2),
    ]
    ocr = OCRDocumentResult(
        document_id=doc.id, engine_name="paddleocr", engine_version="3.8.0", model_version="PP-OCRv4",
        preprocessing_profile="basic",
        pages=[OCRPageResult(page_number=1, blocks=blocks, full_text="\n".join(b.text for b in blocks), mean_confidence=0.96, processing_time_ms=25, status="completed")],
        status="completed", total_processing_time_ms=25,
    )
    _exts, drafts = persist_extraction_for_job(db, job, ocr, actor_id=str(ctx_a.user_id))

    # Approve prescription verification + confirm drafts (simulating Phase 8.6 gate passed)
    db.add(
        PrescriptionVerificationRow(
            id=str(uuid4()), organization_id=job.organization_id, patient_id=patient.id,
            job_id=job.id, verified_by=str(ctx_a.user_id), decision="approved",
            patient_identity_confirmed=True, notes="Confirmed against patient chart",
        )
    )
    for d in drafts:
        d.review_status = "confirmed"
        d.final_medication_name = d.medication_name
        d.final_strength = d.strength
        d.final_dose = d.dose
        d.final_frequency = d.frequency
    db.commit()

    report = run_prescription_reconciliation_analysis(db, ctx_a, patient.id, job.id)
    assert report.summary.verification_gate.gate_passed is True
    assert report.summary.patient_history_incomplete is True
    types = {f.finding_type for f in report.findings}
    assert "possible_strength_change" in types
    assert "possible_restart" in types
    assert "incomplete_history_possible_new_medication" in types

    # Negative check: PatientMedicationRow records were NEVER mutated or created!
    meds_after = db.scalars(select(PatientMedicationRow).where(PatientMedicationRow.patient_id == patient.id)).all()
    assert len(meds_after) == 2
    assert meds_after[0].strength == "500 mg"
    assert meds_after[1].status == "discontinued"

    # Immutable versioned analysis persisted
    report2 = run_prescription_reconciliation_analysis(db, ctx_a, patient.id, job.id)
    assert report2.analysis_version == 2
    assert len(db.scalars(select(PrescriptionReconciliationAnalysisRow).where(PrescriptionReconciliationAnalysisRow.job_id == job.id)).all()) == 2
