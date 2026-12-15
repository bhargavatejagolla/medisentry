from __future__ import annotations

import hashlib
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.authorization.permissions import AuthorizationContext
from app.db.models import (
    Base,
    MedicationCatalogueVersionRow,
    MedicationConceptRow,
    MedicationIngredientRow,
    MedicationProductRow,
    OrganizationMembershipRow,
    OrganizationRow,
    PatientAccessRow,
    PatientDocumentRow,
    PatientMedicationRow,
    PatientRow,
    ProductIngredientStrengthRow,
    ProfileRow,
    RoleRow,
)
from app.medications.attributes import seed_attribute_terminology
from app.prescriptions import service as prescription_service
from app.prescriptions.extraction.service import persist_extraction_for_job
from app.prescriptions.ocr.contracts import OCRDocumentResult, OCRPageResult, OCRTextBlock
from app.prescriptions.resolution.service import resolve_drafts_for_job
from app.prescriptions.review.schemas import (
    CandidateReviewRequest,
    DraftDecisionRequest,
    FieldReviewRequest,
    PrescriptionVerificationRequest,
)
from app.prescriptions.review.service import (
    decide_draft,
    get_review_workspace,
    list_review_history,
    review_draft_candidate,
    review_draft_field,
    submit_prescription_verification,
)


def _mem_db() -> Session:
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)()


def _seed(db: Session) -> tuple[AuthorizationContext, AuthorizationContext, PatientRow, PatientDocumentRow, str]:
    org_id, role_id, patient_id, doc_id = str(uuid4()), str(uuid4()), str(uuid4()), str(uuid4())
    user_a, user_b = uuid4(), uuid4()
    db.add(OrganizationRow(id=org_id, name="Rev Clinic", slug=f"rev-{org_id[:8]}", status="active"))
    db.add(RoleRow(id=role_id, name="clinician", description="Clinician"))
    db.add(ProfileRow(id=str(user_a), email="ra@rev.org", display_name="Dr RevA", status="active"))
    db.add(ProfileRow(id=str(user_b), email="rb@rev.org", display_name="Dr RevB", status="active"))
    db.add(OrganizationMembershipRow(id=str(uuid4()), organization_id=org_id, user_id=str(user_a), role_id=role_id, status="active"))
    db.add(OrganizationMembershipRow(id=str(uuid4()), organization_id=org_id, user_id=str(user_b), role_id=role_id, status="active"))
    patient = PatientRow(id=patient_id, organization_id=org_id, created_by=str(user_a), display_name="Meera N", age=58)
    db.add(patient)
    db.add(PatientAccessRow(id=str(uuid4()), organization_id=org_id, patient_id=patient_id, user_id=str(user_a), access_level="write", granted_by=str(user_a)))
    doc = PatientDocumentRow(
        id=doc_id, organization_id=org_id, patient_id=patient_id, uploaded_by=str(user_a),
        bucket_id="patient-documents", object_path=f"{org_id}/{patient_id}/{doc_id}_rx.png",
        original_filename="rx.png", content_type="image/png", size_bytes=256,
        sha256_hex=hashlib.sha256(b"rx").hexdigest(), status="active",
    )
    db.add(doc)

    df_terms, rt_terms, rel_terms = seed_attribute_terminology(db)
    ver_id = str(uuid4())
    db.add(MedicationCatalogueVersionRow(id=ver_id, version_tag="rev-v1", source_name="local", status="published", is_active=True))
    ing_met = MedicationIngredientRow(id=str(uuid4()), canonical_name="Metformin", normalized_name="metformin")
    db.add(ing_met)
    conc_met = MedicationConceptRow(id=str(uuid4()), concept_name="Metformin 500mg Tablet", catalogue_version_id=ver_id)
    db.add(conc_met)
    prod = MedicationProductRow(
        id=str(uuid4()), product_name="Glycomet 500", normalized_product_name="glycomet",
        concept_id=conc_met.id, dosage_form_id=df_terms["tablet"].id, route_id=rt_terms["oral"].id,
        release_characteristic_id=rel_terms["immediate_release"].id, catalogue_version_id=ver_id, is_brand=True,
    )
    db.add(prod)
    db.add(ProductIngredientStrengthRow(
        id=str(uuid4()), product_id=prod.id, ingredient_id=ing_met.id,
        raw_strength_text="500 mg", raw_strength_value=Decimal("500"), raw_strength_unit="mg",
        normalized_strength_value=Decimal("500"), normalized_strength_unit="mg",
    ))
    db.commit()

    perms = frozenset({"patient.read", "patient.update", "document.upload", "document.read"})
    ctx_a = AuthorizationContext(user_id=user_a, organization_id=UUID(org_id), membership_id=uuid4(), permissions=perms, role_keys=frozenset({"clinician"}))
    ctx_b = AuthorizationContext(user_id=user_b, organization_id=UUID(org_id), membership_id=uuid4(), permissions=perms, role_keys=frozenset({"clinician"}))
    return ctx_a, ctx_b, patient, doc, prod.id


def test_demos_1_2_3_4_concurrency_idempotency_and_isolation() -> None:
    db = _mem_db()
    ctx_a, ctx_b, patient, doc, prod_id = _seed(db)
    job = prescription_service.enqueue_prescription_job(db, ctx_a, patient.id, doc.id)

    ocr = OCRDocumentResult(
        document_id=doc.id, engine_name="paddleocr", engine_version="3.8.0", model_version="PP-OCRv4",
        preprocessing_profile="basic",
        pages=[OCRPageResult(
            page_number=1,
            blocks=[OCRTextBlock(text="1. Tab Glycomet 500 mg - frequency unclear", confidence=0.94, bounding_box=[30, 80, 460, 115], page_number=1, reading_order=0)],
            full_text="1. Tab Glycomet 500 mg - frequency unclear",
            mean_confidence=0.94,
            processing_time_ms=20,
            status="completed",
        )],
        status="completed",
        total_processing_time_ms=20,
    )
    persist_extraction_for_job(db, job, ocr, actor_id=str(ctx_a.user_id))
    drafts = resolve_drafts_for_job(db, job, actor_id=str(ctx_a.user_id))
    draft_id = drafts[0].id

    # Demo 1: Source-linked strength correction preserves raw OCR & creates audit event
    ws1 = review_draft_field(
        db, ctx_a, patient.id, job.id, draft_id, "strength",
        FieldReviewRequest(state="corrected", value="850 mg", reason="Verified against strip", expected_event_version=0, idempotency_key="k-str-1"),
    )
    assert ws1["current_event_version"] == 1
    assert ws1["drafts"][0]["strength"] == "500 mg"  # immutable original OCR
    assert ws1["drafts"][0]["final_strength"] == "850 mg"

    # Idempotent retry does not increment version or duplicate event
    ws1_dup = review_draft_field(
        db, ctx_a, patient.id, job.id, draft_id, "strength",
        FieldReviewRequest(state="corrected", value="850 mg", reason="Verified against strip", expected_event_version=0, idempotency_key="k-str-1"),
    )
    assert ws1_dup["current_event_version"] == 1

    # Stale expected_event_version triggers 409 Conflict
    with pytest.raises(HTTPException) as exc_conflict:
        review_draft_field(
            db, ctx_a, patient.id, job.id, draft_id, "dose",
            FieldReviewRequest(state="corrected", value="1 tablet", reason="Clear", expected_event_version=0),
        )
    assert exc_conflict.value.status_code == 409

    # Demo 3: Mark frequency unreadable without inventing a value
    ws2 = review_draft_field(
        db, ctx_a, patient.id, job.id, draft_id, "frequency",
        FieldReviewRequest(state="unreadable", reason="Smudged ink", expected_event_version=1),
    )
    assert ws2["drafts"][0]["final_frequency"] is None

    # Demo 2: Reject foreign candidate ID -> 404; select valid candidate
    with pytest.raises(HTTPException) as exc_bad_cand:
        review_draft_candidate(
            db, ctx_a, patient.id, job.id, draft_id,
            CandidateReviewRequest(action="select", target_type="product", target_id=str(uuid4()), expected_event_version=2),
        )
    assert exc_bad_cand.value.status_code == 404

    ws3 = review_draft_candidate(
        db, ctx_a, patient.id, job.id, draft_id,
        CandidateReviewRequest(action="select", target_type="product", target_id=prod_id, reason="Matched Glycomet", expected_event_version=2),
    )
    assert ws3["drafts"][0]["resolved_product_id"] == prod_id

    # Demo 4: Cannot approve prescription while draft is pending or identity unconfirmed
    with pytest.raises(HTTPException) as exc_premature:
        submit_prescription_verification(
            db, ctx_a, patient.id, job.id,
            PrescriptionVerificationRequest(decision="approved", patient_identity_confirmed=True, expected_event_version=3),
        )
    assert exc_premature.value.status_code == 422

    ws4 = decide_draft(
        db, ctx_a, patient.id, job.id, draft_id,
        DraftDecisionRequest(decision="approved", reason="Draft reviewed", expected_event_version=3),
    )
    assert ws4["drafts"][0]["review_status"] == "edited"

    ws5 = submit_prescription_verification(
        db, ctx_a, patient.id, job.id,
        PrescriptionVerificationRequest(decision="approved", patient_identity_confirmed=True, notes="All verified", expected_event_version=4),
    )
    assert ws5["job"]["status"] == "verified"
    assert len(list_review_history(db, ctx_a, patient.id, job.id)) == 5

    # Zero PatientMedicationRow mutations occurred
    assert db.scalars(select(PatientMedicationRow).where(PatientMedicationRow.patient_id == patient.id)).all() == []

    # Cross-patient / unauthorized access blocked
    with pytest.raises(HTTPException) as exc_unauth:
        get_review_workspace(db, ctx_b, patient.id, job.id)
    assert exc_unauth.value.status_code == 404
