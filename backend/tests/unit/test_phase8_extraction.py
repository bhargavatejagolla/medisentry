from __future__ import annotations

import hashlib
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
    PatientRow,
    PrescriptionExtractionRow,
    PrescriptionMedicationDraftRow,
    PrescriptionProcessingJobRow,
    ProfileRow,
    RoleRow,
)
from app.prescriptions import service as prescription_service
from app.prescriptions.extraction.service import extract_from_ocr_result, persist_extraction_for_job
from app.prescriptions.ocr.contracts import OCRDocumentResult, OCRPageResult, OCRTextBlock
from app.prescriptions.ocr.preprocessing import PreprocessedPage
from app.prescriptions.ocr.quality import PageQualityReport


def _blk(
    text: str,
    box: list[int],
    *,
    page: int = 1,
    order: int = 0,
    conf: float | None = 0.92,
) -> OCRTextBlock:
    return OCRTextBlock(
        text=text,
        confidence=conf,
        bounding_box=box,
        page_number=page,
        reading_order=order,
        block_type="line",
    )


def _doc_result(pages: list[OCRPageResult], *, engine: str = "paddleocr") -> OCRDocumentResult:
    return OCRDocumentResult(
        document_id="doc-test",
        engine_name=engine,
        engine_version="3.8.0",
        model_version="PP-OCRv4",
        preprocessing_profile="basic",
        pages=pages,
        status="completed",
        total_processing_time_ms=100,
    )


def test_demo1_row_association_and_demo2_honest_uncertainty() -> None:
    """Demonstrations 1, 2, & 3: multi-medicine row association, honest uncertainty, and evidence provenance."""
    blocks = [
        _blk("MEDICAL PRESCRIPTION", [40, 20, 400, 50], order=0),
        _blk("Patient: Example Patient  Date: 03/04/2026", [40, 60, 550, 90], order=1),
        _blk("1. Example Medicine A - 500 mg", [40, 140, 480, 175], order=2, conf=0.95),
        _blk("Take one tablet twice daily.", [60, 180, 420, 210], order=3, conf=0.91),
        _blk("2. Example Medicine B", [40, 250, 380, 285], order=4, conf=0.89),
        _blk("5 ml - frequency unclear.", [60, 290, 400, 320], order=5, conf=0.42),
    ]
    ocr = _doc_result([OCRPageResult(page_number=1, blocks=blocks, full_text="\n".join(b.text for b in blocks), mean_confidence=0.85, processing_time_ms=50, status="completed")])
    res = extract_from_ocr_result(ocr)

    # Header: ambiguous DD/MM vs MM/DD date preserved as uncertain with raw_text
    assert res.header.patient_name.normalized_value == "Example Patient"
    assert res.header.prescription_date.status == "uncertain"
    assert res.header.prescription_date.raw_text == "03/04/2026"

    # Demo 1: Two distinct rows with non-bleeding instructions
    assert len(res.medication_rows) == 2
    row1, row2 = res.medication_rows
    assert row1.fields["medication_name"].normalized_value == "Example Medicine A"
    assert row1.fields["strength"].normalized_value == "500 mg"
    assert row1.fields["dose"].normalized_value == "one tablet"
    assert row1.fields["frequency"].normalized_value == "twice daily"

    # Demo 2: Second medicine keeps missing strength & unreadable frequency
    assert row2.fields["medication_name"].normalized_value == "Example Medicine B"
    assert row2.fields["strength"].status == "missing"
    assert row2.fields["dose"].normalized_value == "5 ml"
    assert row2.fields["frequency"].status == "unreadable"
    assert row2.fields["frequency"].normalized_value is None

    # Demo 3: Evidence provenance points to exact page, block IDs, and bounding box
    ev = row1.fields["strength"].evidence[0]
    assert ev.source_page == 1
    assert "page-1-block-002" in ev.source_block_ids
    assert ev.bounding_boxes[0].x_min == 40
    assert ev.bounding_boxes[0].coordinate_space == "original_page_pixels"


def test_two_column_layout_and_coordinate_deskew_mapping() -> None:
    blocks = [
        _blk("1. Metformin 500 mg", [40, 120, 320, 150], order=0, conf=None),
        _blk("Take 1 tablet BD", [40, 155, 280, 185], order=1, conf=None),
        _blk("3. Atorvastatin 10 mg", [520, 120, 820, 150], order=2, conf=None),
        _blk("Take 1 tablet HS", [520, 155, 780, 185], order=3, conf=None),
        _blk("2. Telmisartan 40 mg", [40, 210, 320, 240], order=4, conf=None),
        _blk("Take 1 tablet OD", [40, 245, 280, 275], order=5, conf=None),
    ]
    ocr = _doc_result([OCRPageResult(page_number=1, blocks=blocks, full_text="", mean_confidence=None, processing_time_ms=20, status="completed")])
    meta = {
        1: PreprocessedPage(
            page_number=1,
            source_type="image",
            extracted_text_layer=None,
            image_path=None,
            width=1000,
            height=800,
            preprocessing_profile="document_scan",
            transformations_applied=["grayscale", "clahe_gentle", "deskew_3.50deg"],
            quality=PageQualityReport(
                page_number=1, width=1000, height=800, dpi=200, rotation_detected=0,
                blur_score=100.0, contrast_score=40.0, skew_angle=3.5, is_blank=False,
                is_cropped=False, quality_status="good", preprocessing_profile="document_scan",
            ),
            processing_time_ms=10,
            status="completed",
        )
    }
    res = extract_from_ocr_result(ocr, pages_meta=meta)
    assert len(res.medication_rows) == 3
    # Left column comes before right column, and missing confidence stays None
    assert [r.fields["medication_name"].normalized_value for r in res.medication_rows] == [
        "Metformin",
        "Telmisartan",
        "Atorvastatin",
    ]
    assert res.medication_rows[0].ocr_confidence is None
    assert res.normalized_blocks[0].bounding_box.approximate is True
    assert res.normalized_blocks[0].processed_bounding_box is not None


def test_conflicting_strength_equidistant_instruction_and_cross_page_continuation() -> None:
    p1_blocks = [
        _blk("1. Tab Glycomet 500 mg 250 mg", [40, 100, 450, 135], order=0),
        _blk("Take 1 tablet BD", [40, 170, 300, 200], order=1),
        _blk("2. Tab Telma 40 mg", [40, 235, 350, 270], order=2),
    ]
    p2_blocks = [
        _blk("Take 1 tablet OD for 10 days", [40, 60, 420, 95], order=0),
    ]
    ocr = _doc_result([
        OCRPageResult(page_number=1, blocks=p1_blocks, full_text="", mean_confidence=0.9, processing_time_ms=10, status="completed"),
        OCRPageResult(page_number=2, blocks=p2_blocks, full_text="", mean_confidence=0.9, processing_time_ms=10, status="completed"),
    ])
    res = extract_from_ocr_result(ocr)
    assert res.medication_rows[0].fields["strength"].status == "conflicting"
    assert res.medication_rows[0].fields["strength"].conflicting_candidates == ["500 mg", "250 mg"]
    assert res.medication_rows[0].association_ambiguous is True
    assert res.medication_rows[2].continuation_from_previous_page is True
    assert res.medication_rows[2].association_ambiguous is True


def test_empty_ocr_and_unicode_normalization() -> None:
    empty_ocr = _doc_result([OCRPageResult(page_number=1, blocks=[], full_text="", mean_confidence=None, processing_time_ms=5, status="empty")])
    res_empty = extract_from_ocr_result(empty_ocr)
    assert res_empty.medication_rows == []
    assert "empty_ocr_result" in res_empty.warnings

    # Duplicate block + Unicode full-width digit normalization
    u_blocks = [
        _blk("1. Tab\u00a0Paracetamol ５００ mg", [40, 100, 400, 130], order=0),
        _blk("1. Tab Paracetamol 500 mg", [40, 100, 400, 130], order=1),
    ]
    u_ocr = _doc_result([OCRPageResult(page_number=1, blocks=u_blocks, full_text="", mean_confidence=0.9, processing_time_ms=5, status="completed")])
    res_u = extract_from_ocr_result(u_ocr)
    assert len(res_u.medication_rows) == 1
    assert res_u.medication_rows[0].fields["strength"].normalized_value == "500 mg"


def test_persist_extraction_versions_and_patient_isolation() -> None:
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    db: Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)()

    org_id, role_id, patient_id, doc_id = str(uuid4()), str(uuid4()), str(uuid4()), str(uuid4())
    user_a, user_b = uuid4(), uuid4()
    db.add(OrganizationRow(id=org_id, name="Ext Clinic", slug=f"ext-{org_id[:8]}", status="active"))
    db.add(RoleRow(id=role_id, name="clinician", description="Clinician"))
    db.add(ProfileRow(id=str(user_a), email="a@ext.org", display_name="Dr A", status="active"))
    db.add(ProfileRow(id=str(user_b), email="b@ext.org", display_name="Dr B", status="active"))
    db.add(OrganizationMembershipRow(id=str(uuid4()), organization_id=org_id, user_id=str(user_a), role_id=role_id, status="active"))
    db.add(OrganizationMembershipRow(id=str(uuid4()), organization_id=org_id, user_id=str(user_b), role_id=role_id, status="active"))
    db.add(PatientRow(id=patient_id, organization_id=org_id, created_by=str(user_a), display_name="Test P", age=50))
    db.add(PatientAccessRow(id=str(uuid4()), organization_id=org_id, patient_id=patient_id, user_id=str(user_a), access_level="write", granted_by=str(user_a)))
    db.add(PatientDocumentRow(
        id=doc_id, organization_id=org_id, patient_id=patient_id, uploaded_by=str(user_a),
        bucket_id="patient-documents", object_path=f"{org_id}/{patient_id}/{doc_id}_rx.png",
        original_filename="rx.png", content_type="image/png", size_bytes=512,
        sha256_hex=hashlib.sha256(b"x").hexdigest(), status="active",
    ))
    db.commit()

    perms = frozenset({"patient.read", "patient.update", "document.upload", "document.read"})
    ctx_a = AuthorizationContext(user_id=user_a, organization_id=UUID(org_id), membership_id=uuid4(), permissions=perms, role_keys=frozenset({"clinician"}))
    ctx_b = AuthorizationContext(user_id=user_b, organization_id=UUID(org_id), membership_id=uuid4(), permissions=perms, role_keys=frozenset({"clinician"}))

    job = prescription_service.enqueue_prescription_job(db, ctx_a, patient_id, doc_id)
    ocr = _doc_result([
        OCRPageResult(
            page_number=1,
            blocks=[_blk("1. Tab Glycomet 500 mg BD", [40, 120, 420, 155], order=0, conf=0.95)],
            full_text="1. Tab Glycomet 500 mg BD",
            mean_confidence=0.95,
            processing_time_ms=30,
            status="completed",
        )
    ])
    exts1, drafts1 = persist_extraction_for_job(db, job, ocr, actor_id=str(user_a))
    exts2, _ = persist_extraction_for_job(db, job, ocr, actor_id=str(user_a))
    assert exts1[0].extraction_version == 1
    assert exts2[0].extraction_version == 2
    assert len(drafts1) == 1
    assert len(db.scalars(select(PrescriptionExtractionRow).where(PrescriptionExtractionRow.job_id == job.id)).all()) == 2
    assert len(db.scalars(select(PrescriptionMedicationDraftRow).where(PrescriptionMedicationDraftRow.job_id == job.id)).all()) == 2

    detail = prescription_service.get_prescription_job_detail(db, ctx_a, patient_id, job.id)
    assert detail["job"]["status"] == "needs_review"
    assert "layout" in detail["extractions"][0]
    assert "object_path" not in str(detail)

    with pytest.raises(HTTPException) as exc_unauth:
        prescription_service.get_prescription_job_detail(db, ctx_b, patient_id, job.id)
    assert exc_unauth.value.status_code == 404
