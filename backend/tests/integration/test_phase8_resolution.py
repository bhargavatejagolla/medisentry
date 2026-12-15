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
    DosageFormTermRow,
    MedicationAliasRow,
    MedicationCatalogueVersionRow,
    MedicationConceptIngredientRow,
    MedicationConceptRow,
    MedicationIngredientRow,
    MedicationProductRow,
    OrganizationMembershipRow,
    OrganizationRow,
    PatientAccessRow,
    PatientDocumentRow,
    PatientMedicationRow,
    PatientRow,
    PrescriptionExtractionRow,
    PrescriptionMedicationDraftRow,
    PrescriptionPageRow,
    ProfileRow,
    ReleaseCharacteristicTermRow,
    RoleRow,
    RouteTermRow,
)
from app.prescriptions import service as prescription_service
from app.prescriptions.extraction.service import persist_extraction_for_job
from app.prescriptions.ocr.contracts import OCRDocumentResult, OCRPageResult, OCRProviderError, OCRTextBlock
from app.prescriptions.resolution.schemas import PrescriptionResolutionSnapshot
from app.prescriptions.resolution.service import resolve_drafts_for_job
from app.prescriptions.worker import claim_next_prescription_job, process_claimed_job


def _seed_catalogue_and_patient(
    db: Session,
) -> tuple[AuthorizationContext, AuthorizationContext, PatientRow, PatientDocumentRow, str]:
    org_id, role_id, patient_id, doc_id = str(uuid4()), str(uuid4()), str(uuid4()), str(uuid4())
    user_a, user_b = uuid4(), uuid4()
    db.add(OrganizationRow(id=org_id, name="Res Clinic", slug=f"res-{org_id[:8]}", status="active"))
    db.add(RoleRow(id=role_id, name="clinician", description="Clinician"))
    db.add(ProfileRow(id=str(user_a), email="ra@res.org", display_name="Dr A", status="active"))
    db.add(ProfileRow(id=str(user_b), email="rb@res.org", display_name="Dr B", status="active"))
    db.add(OrganizationMembershipRow(id=str(uuid4()), organization_id=org_id, user_id=str(user_a), role_id=role_id, status="active"))
    db.add(OrganizationMembershipRow(id=str(uuid4()), organization_id=org_id, user_id=str(user_b), role_id=role_id, status="active"))
    patient = PatientRow(id=patient_id, organization_id=org_id, created_by=str(user_a), display_name="Ramesh K", age=61)
    db.add(patient)
    db.add(PatientAccessRow(id=str(uuid4()), organization_id=org_id, patient_id=patient_id, user_id=str(user_a), access_level="write", granted_by=str(user_a)))
    doc = PatientDocumentRow(
        id=doc_id, organization_id=org_id, patient_id=patient_id, uploaded_by=str(user_a),
        bucket_id="patient-documents", object_path=f"{org_id}/{patient_id}/{doc_id}_rx.png",
        original_filename="rx.png", content_type="image/png", size_bytes=256,
        sha256_hex=hashlib.sha256(b"rx").hexdigest(), status="active",
    )
    db.add(doc)

    # Published active catalogue version
    ver_id = str(uuid4())
    db.add(MedicationCatalogueVersionRow(id=ver_id, version_tag="cat-v1", source_name="local", status="published", is_active=True))

    from app.medications.attributes import seed_attribute_terminology
    df_terms, rt_terms, rel_terms = seed_attribute_terminology(db)

    ing_met = MedicationIngredientRow(id=str(uuid4()), canonical_name="Metformin", normalized_name="metformin")
    ing_glim = MedicationIngredientRow(id=str(uuid4()), canonical_name="Glimepiride", normalized_name="glimepiride")
    db.add_all([ing_met, ing_glim])

    conc_met = MedicationConceptRow(id=str(uuid4()), concept_name="Metformin 500mg Tablet", catalogue_version_id=ver_id)
    conc_combo = MedicationConceptRow(id=str(uuid4()), concept_name="Metformin + Glimepiride", catalogue_version_id=ver_id)
    db.add_all([conc_met, conc_combo])
    db.add(MedicationConceptIngredientRow(concept_id=conc_met.id, ingredient_id=ing_met.id))
    db.add(MedicationConceptIngredientRow(concept_id=conc_combo.id, ingredient_id=ing_met.id))
    db.add(MedicationConceptIngredientRow(concept_id=conc_combo.id, ingredient_id=ing_glim.id))

    prod_met_500 = MedicationProductRow(
        id=str(uuid4()), product_name="Metformin 500mg Tablet", normalized_product_name="metformin",
        concept_id=conc_met.id, dosage_form_id=df_terms["tablet"].id, route_id=rt_terms["oral"].id,
        release_characteristic_id=rel_terms["immediate_release"].id, catalogue_version_id=ver_id,
    )
    prod_met_850 = MedicationProductRow(
        id=str(uuid4()), product_name="Metformin 850mg ER Tablet", normalized_product_name="metformin 850",
        concept_id=conc_met.id, dosage_form_id=df_terms["tablet"].id, route_id=rt_terms["oral"].id,
        release_characteristic_id=rel_terms["extended_release"].id, catalogue_version_id=ver_id,
    )
    prod_glycomet = MedicationProductRow(
        id=str(uuid4()), product_name="Glycomet 500", normalized_product_name="glycomet",
        concept_id=conc_met.id, dosage_form_id=df_terms["tablet"].id, route_id=rt_terms["oral"].id,
        release_characteristic_id=rel_terms["immediate_release"].id, catalogue_version_id=ver_id,
        is_brand=True,
    )
    db.add_all([prod_met_500, prod_met_850, prod_glycomet])

    from app.db.models import ProductIngredientStrengthRow
    db.add(ProductIngredientStrengthRow(
        id=str(uuid4()), product_id=prod_met_500.id, ingredient_id=ing_met.id,
        raw_strength_text="500 mg", raw_strength_value=Decimal("500"), raw_strength_unit="mg",
        normalized_strength_value=Decimal("500"), normalized_strength_unit="mg",
    ))
    db.add(ProductIngredientStrengthRow(
        id=str(uuid4()), product_id=prod_glycomet.id, ingredient_id=ing_met.id,
        raw_strength_text="500 mg", raw_strength_value=Decimal("500"), raw_strength_unit="mg",
        normalized_strength_value=Decimal("500"), normalized_strength_unit="mg",
    ))
    db.add(ProductIngredientStrengthRow(
        id=str(uuid4()), product_id=prod_met_850.id, ingredient_id=ing_met.id,
        raw_strength_text="850 mg", raw_strength_value=Decimal("850"), raw_strength_unit="mg",
        normalized_strength_value=Decimal("850"), normalized_strength_unit="mg",
    ))

    # Verified alias, unverified alias, and rejected alias
    db.add(MedicationAliasRow(
        id=str(uuid4()), alias_text="Glyco-500", normalized_alias="glyco-500", alias_type="brand_alias",
        target_type="product", product_id=prod_glycomet.id, verification_status="verified",
        approval_status="approved", source_name="local", catalogue_version_id=ver_id,
    ))
    db.add(MedicationAliasRow(
        id=str(uuid4()), alias_text="UnverBrand", normalized_alias="unverbrand", alias_type="brand_alias",
        target_type="product", product_id=prod_glycomet.id, verification_status="provisional",
        approval_status="pending", source_name="local", catalogue_version_id=ver_id,
    ))
    db.add(MedicationAliasRow(
        id=str(uuid4()), alias_text="BadAlias", normalized_alias="badalias", alias_type="brand_alias",
        target_type="product", product_id=prod_glycomet.id, verification_status="rejected",
        approval_status="rejected", source_name="local", catalogue_version_id=ver_id,
    ))
    db.commit()

    perms = frozenset({"patient.read", "patient.update", "document.upload", "document.read"})
    ctx_a = AuthorizationContext(user_id=user_a, organization_id=UUID(org_id), membership_id=uuid4(), permissions=perms, role_keys=frozenset({"clinician"}))
    ctx_b = AuthorizationContext(user_id=user_b, organization_id=UUID(org_id), membership_id=uuid4(), permissions=perms, role_keys=frozenset({"clinician"}))
    return ctx_a, ctx_b, patient, doc, ver_id


def _mem_db() -> Session:
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)()


def test_demo1_demo2_demo3_demo4_and_safety_boundaries() -> None:
    db = _mem_db()
    ctx_a, _ctx_b, patient, doc, ver_id = _seed_catalogue_and_patient(db)
    job = prescription_service.enqueue_prescription_job(db, ctx_a, patient.id, doc.id)

    blocks = [
        # Demo 1 & Demo 4: Exact brand/generic match where Phase 4 resolver auto-confirms,
        # but prescription policy MUST downgrade to 'candidate' & leave PatientMedicationRow untouched!
        OCRTextBlock(text="1. Tab Glycomet 500 mg BD", confidence=0.96, bounding_box=[40, 80, 420, 110], page_number=1, reading_order=0),
        # Demo 2: Dangerous near-match — Metformin 500 mg Injection IV (form & route mismatch vs Tablet/Oral!)
        OCRTextBlock(text="2. Inj Metformin 500 mg IV OD", confidence=0.95, bounding_box=[40, 140, 420, 170], page_number=1, reading_order=1),
        # Demo 3a: Missing strength -> must remain needs_review (never guess 500 mg!)
        OCRTextBlock(text="3. Tab Metformin OD", confidence=0.92, bounding_box=[40, 200, 350, 230], page_number=1, reading_order=2),
        # Demo 3b: Uncertain low-OCR medication name -> resolver skipped, needs_review
        OCRTextBlock(text="4. Tab UnkDrug 500 mg", confidence=0.30, bounding_box=[40, 260, 350, 290], page_number=1, reading_order=3),
        # Rejected alias -> rejected
        OCRTextBlock(text="5. Tab BadAlias 500 mg", confidence=0.95, bounding_box=[40, 320, 350, 350], page_number=1, reading_order=4),
        # Unverified alias -> excluded by default, unmatched
        OCRTextBlock(text="6. Tab UnverBrand 500 mg", confidence=0.95, bounding_box=[40, 380, 350, 410], page_number=1, reading_order=5),
    ]
    ocr = OCRDocumentResult(
        document_id=doc.id, engine_name="paddleocr", engine_version="3.8.0", model_version="PP-OCRv4",
        preprocessing_profile="basic",
        pages=[OCRPageResult(page_number=1, blocks=blocks, full_text="\n".join(b.text for b in blocks), mean_confidence=0.84, processing_time_ms=40, status="completed")],
        status="completed", total_processing_time_ms=40,
    )
    persist_extraction_for_job(db, job, ocr, actor_id=str(ctx_a.user_id))
    drafts = resolve_drafts_for_job(db, job, actor_id=str(ctx_a.user_id))
    assert len(drafts) == 6

    # Demo 1 & Demo 4: Exact match downgraded from confirmed_automatically -> candidate, unconfirmed
    snap1 = PrescriptionResolutionSnapshot.model_validate_json(drafts[0].candidates_json or "{}")
    assert snap1.catalogue_version_id == ver_id
    assert snap1.resolver_outcome == "confirmed_automatically"
    assert snap1.prescription_resolution_status == "candidate"
    assert drafts[0].resolution_outcome == "candidate"
    assert drafts[0].review_status == "pending"
    assert drafts[0].resolved_concept_id is None
    assert drafts[0].resolved_product_id is None
    assert drafts[0].final_medication_name is None

    # Demo 2: Form & route mismatch flagged as needs_review & non-interchangeable
    snap2 = PrescriptionResolutionSnapshot.model_validate_json(drafts[1].candidates_json or "{}")
    assert drafts[1].resolution_outcome == "needs_review"
    assert snap2.candidates[0].dimensions.dosage_form_comparison == "mismatch"
    assert snap2.candidates[0].dimensions.route_comparison == "mismatch"
    assert snap2.candidates[0].therapeutically_interchangeable is False

    # Demo 3a: Missing strength -> ambiguous/needs_review with strength_missing reason
    assert drafts[2].resolution_outcome in ("ambiguous", "needs_review")
    snap3 = PrescriptionResolutionSnapshot.model_validate_json(drafts[2].candidates_json or "{}")
    assert snap3.requires_clinician_review is True
    assert "strength_missing" in snap3.review_reasons

    # Demo 3b: Uncertain OCR -> resolver not invoked, needs_review
    assert drafts[3].resolution_outcome == "needs_review"
    snap4 = PrescriptionResolutionSnapshot.model_validate_json(drafts[3].candidates_json or "{}")
    assert snap4.resolver_outcome == "not_invoked_uncertain_name"
    assert snap4.candidates == []

    # Rejected & unverified aliases
    assert drafts[4].resolution_outcome == "rejected"
    assert drafts[5].resolution_outcome == "unmatched"

    # Negative check: ZERO active patient medications created or modified!
    assert db.scalars(select(PatientMedicationRow).where(PatientMedicationRow.patient_id == patient.id)).all() == []


def test_missing_catalogue_version_and_idempotent_reresolve() -> None:
    db = _mem_db()
    ctx_a, ctx_b, patient, doc, _ver_id = _seed_catalogue_and_patient(db)
    # Deactivate all catalogue versions
    for ver in db.scalars(select(MedicationCatalogueVersionRow)).all():
        ver.is_active = False
    db.commit()

    job = prescription_service.enqueue_prescription_job(db, ctx_a, patient.id, doc.id)
    ocr = OCRDocumentResult(
        document_id=doc.id, engine_name="paddleocr", engine_version="3.8.0", model_version="PP-OCRv4",
        preprocessing_profile="basic",
        pages=[OCRPageResult(page_number=1, blocks=[OCRTextBlock(text="1. Tab Glycomet 500 mg", confidence=0.95, bounding_box=[10, 10, 200, 30], page_number=1, reading_order=0)], full_text="1. Tab Glycomet 500 mg", mean_confidence=0.95, processing_time_ms=10, status="completed")],
        status="completed", total_processing_time_ms=10,
    )
    persist_extraction_for_job(db, job, ocr)
    drafts1 = resolve_drafts_for_job(db, job)
    drafts2 = resolve_drafts_for_job(db, job)
    assert len(drafts1) == len(drafts2) == 1
    assert drafts2[0].resolution_outcome == "needs_review"

    with pytest.raises(HTTPException) as exc:
        prescription_service.get_prescription_job_detail(db, ctx_b, patient.id, job.id)
    assert exc.value.status_code == 404


def test_atomic_job_claiming_and_retry_recovery(monkeypatch: pytest.MonkeyPatch) -> None:
    db = _mem_db()
    ctx_a, _ctx_b, patient, doc, _ver_id = _seed_catalogue_and_patient(db)
    job = prescription_service.enqueue_prescription_job(db, ctx_a, patient.id, doc.id)

    claimed1 = claim_next_prescription_job(db)
    claimed2 = claim_next_prescription_job(db)
    assert claimed1 is not None and claimed1.id == job.id
    assert claimed1.status == "processing"
    assert claimed1.attempt_count == 1
    assert claimed2 is None

    # Simulate retryable OCR timeout -> returns to queued
    monkeypatch.setattr("app.prescriptions.worker.download_document_bytes_verified", lambda _d: b"fake")
    class _FailProvider:
        def process_document(self, *_args: object, **_kwargs: object) -> OCRDocumentResult:
            raise OCRProviderError("OCR_TIMEOUT", "OCR timed out", retryable=True)
    monkeypatch.setattr("app.prescriptions.worker.get_ocr_provider", lambda _n=None: _FailProvider())
    monkeypatch.setattr(
        "app.prescriptions.worker.preprocess_document_bytes",
        lambda *_a, **_k: type("_Ctx", (), {"__enter__": lambda s: type("_D", (), {"pages": []})(), "__exit__": lambda *a: None})(),
    )

    after_fail = process_claimed_job(db, claimed1, max_attempts=3)
    assert after_fail.status == "queued"
    assert after_fail.error_code == "OCR_TIMEOUT"

    # Exhaust attempts -> permanent failed
    claimed_retry = claim_next_prescription_job(db)
    assert claimed_retry is not None and claimed_retry.attempt_count == 2
    after_exhaust = process_claimed_job(db, claimed_retry, max_attempts=2)
    assert after_exhaust.status == "failed"
    assert after_exhaust.completed_at is not None


def test_phase8_4_1_hardening_interchangeability_malformed_provenance_and_retry_idempotency(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from sqlalchemy.exc import OperationalError
    from app.prescriptions.resolution.adapter import resolve_prescription_draft

    db = _mem_db()
    ctx_a, _ctx_b, patient, doc, _ver_id = _seed_catalogue_and_patient(db)
    job = prescription_service.enqueue_prescription_job(db, ctx_a, patient.id, doc.id)

    # 1. Valid extraction -> verify therapeutically_interchangeable is False even on exact match
    ocr = OCRDocumentResult(
        document_id=doc.id, engine_name="paddleocr", engine_version="3.8.0", model_version="PP-OCRv4",
        preprocessing_profile="basic",
        pages=[OCRPageResult(page_number=1, blocks=[OCRTextBlock(text="1. Tab Glycomet (Metformin) 500 mg", confidence=0.96, bounding_box=[10, 10, 300, 35], page_number=1, reading_order=0)], full_text="1. Tab Glycomet (Metformin) 500 mg", mean_confidence=0.96, processing_time_ms=10, status="completed")],
        status="completed", total_processing_time_ms=10,
    )
    exts, drafts = persist_extraction_for_job(db, job, ocr)
    assert len(exts) == 1 and len(drafts) == 1
    snap_ok = resolve_prescription_draft(db, drafts[0])
    assert snap_ok.candidates[0].therapeutically_interchangeable is False
    assert snap_ok.candidates[0].ingredient_composition_verified is False
    assert snap_ok.candidates[0].dimensions.ingredient_composition == "partial_ingredient_match"

    # 2. Malformed provenance payloads must fail safely to needs_review
    for bad_json in ("[]", "{not-json", '{"fields": {"medication_name": {"status": "bogus"}}}'):
        drafts[0].bbox_json = bad_json
        snap_bad = resolve_prescription_draft(db, drafts[0])
        assert snap_bad.prescription_resolution_status == "needs_review"
        assert "malformed_provenance_payload" in snap_bad.review_reasons

    # 3. Worker retry after extraction persisted must NOT create duplicate extraction versions
    job.status = "queued"
    job.attempt_count = 1
    db.commit()
    claimed = claim_next_prescription_job(db)
    assert claimed is not None

    def _raise_op(*_a: object, **_k: object) -> list[PrescriptionMedicationDraftRow]:
        raise OperationalError("SELECT 1", {}, Exception("transient db"))

    monkeypatch.setattr("app.prescriptions.worker.resolve_drafts_for_job", _raise_op)
    retried = process_claimed_job(db, claimed, max_attempts=3)
    assert retried.status == "queued"
    assert retried.error_code == "TRANSIENT_INFRASTRUCTURE_ERROR"
    assert len(db.scalars(select(PrescriptionExtractionRow).where(PrescriptionExtractionRow.job_id == job.id)).all()) == 1

