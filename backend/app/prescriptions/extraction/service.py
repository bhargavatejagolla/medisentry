from __future__ import annotations

import json
from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ...audit.service import record_event
from ...db.models import (
    PrescriptionExtractionRow,
    PrescriptionMedicationDraftRow,
    PrescriptionPageRow,
    PrescriptionProcessingJobRow,
)
from ..ocr.contracts import OCRDocumentResult
from ..ocr.preprocessing import PreprocessedPage
from .fields import extract_medication_row_fields, extract_prescription_header
from .layout import PageLayoutResult, analyze_page_layout
from .normalization import normalize_ocr_document
from .rows import detect_medication_rows
from .schemas import StructuredPrescriptionExtraction


def extract_from_ocr_result(
    ocr_result: OCRDocumentResult,
    *,
    pages_meta: dict[int, PreprocessedPage] | None = None,
    extraction_version: int = 1,
) -> StructuredPrescriptionExtraction:
    """Run deterministic Phase 8.3 layout & structured extraction on a normalized OCR result."""
    blocks = normalize_ocr_document(ocr_result, pages_meta=pages_meta)

    page_numbers = sorted({p.page_number for p in ocr_result.pages} or {1})
    page_layouts: list[PageLayoutResult] = []
    for pnum in page_numbers:
        p_blocks = [b for b in blocks if b.page_number == pnum]
        p_height = pages_meta[pnum].height if (pages_meta and pnum in pages_meta) else 0
        page_layouts.append(
            analyze_page_layout(p_blocks, page_number=pnum, page_height=p_height)
        )

    header = extract_prescription_header(page_layouts, page_count=len(page_numbers))
    segmented_rows = detect_medication_rows(page_layouts)
    med_drafts = [extract_medication_row_fields(r) for r in segmented_rows]

    warnings: list[str] = []
    if not blocks:
        warnings.append("empty_ocr_result")
    if any(r.association_ambiguous for r in med_drafts):
        warnings.append("ambiguous_instruction_associations_detected")
    if any(r.continuation_from_previous_page for r in med_drafts):
        warnings.append("cross_page_continuation_uncertain")

    all_regions = [reg for pl in page_layouts for reg in pl.regions]
    return StructuredPrescriptionExtraction(
        schema_version="8.3.0",
        extraction_version=extraction_version,
        extractor_type="deterministic_layout",
        header=header,
        regions=all_regions,
        normalized_blocks=blocks,
        medication_rows=med_drafts,
        warnings=warnings,
    )


def _confirmed_scalar(val: str | None, status: str) -> str | None:
    if status == "extracted" and val:
        return val
    return None


def persist_extraction_for_job(
    db: Session,
    job: PrescriptionProcessingJobRow,
    ocr_result: OCRDocumentResult,
    *,
    pages_meta: dict[int, PreprocessedPage] | None = None,
    actor_id: str | None = None,
) -> tuple[list[PrescriptionExtractionRow], list[PrescriptionMedicationDraftRow]]:
    """Persist a new versioned extraction & medication drafts without overwriting prior versions."""
    max_ver = db.scalar(
        select(func.max(PrescriptionExtractionRow.extraction_version)).where(
            PrescriptionExtractionRow.job_id == job.id
        )
    )
    next_ver = int(max_ver or 0) + 1

    structured = extract_from_ocr_result(
        ocr_result,
        pages_meta=pages_meta,
        extraction_version=next_ver,
    )

    page_rows_by_num: dict[int, PrescriptionPageRow] = {}
    existing_pages = db.scalars(
        select(PrescriptionPageRow).where(PrescriptionPageRow.job_id == job.id)
    ).all()
    for ep in existing_pages:
        page_rows_by_num[ep.page_number] = ep

    for ocr_page in ocr_result.pages:
        if ocr_page.page_number in page_rows_by_num:
            p_row = page_rows_by_num[ocr_page.page_number]
            p_row.page_ocr_confidence = ocr_page.mean_confidence
        else:
            meta = pages_meta.get(ocr_page.page_number) if pages_meta else None
            p_row = PrescriptionPageRow(
                id=str(uuid4()),
                organization_id=job.organization_id,
                patient_id=job.patient_id,
                job_id=job.id,
                page_number=ocr_page.page_number,
                width_px=meta.width if meta else None,
                height_px=meta.height if meta else None,
                dpi=meta.quality.dpi if meta else None,
                rotation_deg=meta.quality.rotation_detected if meta else 0,
                preprocess_profile=ocr_result.preprocessing_profile,
                page_ocr_confidence=ocr_page.mean_confidence,
            )
            db.add(p_row)
            page_rows_by_num[ocr_page.page_number] = p_row

    db.flush()

    header_json = structured.header.model_dump_json()
    extraction_rows_by_page: dict[int, PrescriptionExtractionRow] = {}
    for ocr_page in ocr_result.pages:
        pnum = ocr_page.page_number
        p_blocks = [b.model_dump() for b in structured.normalized_blocks if b.page_number == pnum]
        p_regions = [r.model_dump() for r in structured.regions if r.page_number == pnum]
        layout_payload = {
            "schema_version": structured.schema_version,
            "warnings": structured.warnings,
            "regions": p_regions,
            "blocks": p_blocks,
        }
        ext_row = PrescriptionExtractionRow(
            id=str(uuid4()),
            organization_id=job.organization_id,
            patient_id=job.patient_id,
            job_id=job.id,
            page_id=page_rows_by_num[pnum].id,
            extraction_version=next_ver,
            extractor_type=structured.extractor_type,
            raw_text=ocr_page.full_text,
            layout_json=json.dumps(layout_payload),
            header_json=header_json,
            overall_ocr_confidence=ocr_page.mean_confidence,
        )
        db.add(ext_row)
        extraction_rows_by_page[pnum] = ext_row

    db.flush()

    draft_rows: list[PrescriptionMedicationDraftRow] = []
    for draft in structured.medication_rows:
        ext_row = extraction_rows_by_page[draft.page_number]
        f = draft.fields
        provenance_payload = {
            "schema_version": structured.schema_version,
            "row_id": draft.row_id,
            "source_block_ids": draft.source_block_ids,
            "continuation_from_previous_page": draft.continuation_from_previous_page,
            "association_ambiguous": draft.association_ambiguous,
            "competing_instruction_block_ids": draft.competing_instruction_block_ids,
            "bounding_boxes": [b.model_dump() for b in draft.bounding_boxes],
            "fields": {k: v.model_dump() for k, v in f.items()},
        }
        d_row = PrescriptionMedicationDraftRow(
            id=str(uuid4()),
            organization_id=job.organization_id,
            patient_id=job.patient_id,
            job_id=job.id,
            extraction_id=ext_row.id,
            page_number=draft.page_number,
            line_index=draft.line_index,
            raw_line_text=draft.raw_line_text,
            medication_name=_confirmed_scalar(f["medication_name"].normalized_value, f["medication_name"].status),
            strength=_confirmed_scalar(f["strength"].normalized_value, f["strength"].status),
            dosage_form=_confirmed_scalar(f["dosage_form"].normalized_value, f["dosage_form"].status),
            route=_confirmed_scalar(f["route"].normalized_value, f["route"].status),
            dose=_confirmed_scalar(f["dose"].normalized_value, f["dose"].status),
            frequency=_confirmed_scalar(f["frequency"].normalized_value, f["frequency"].status),
            duration=_confirmed_scalar(f["duration"].normalized_value, f["duration"].status),
            instructions=_confirmed_scalar(f["instructions"].normalized_value, f["instructions"].status),
            bbox_json=json.dumps(provenance_payload),
            ocr_confidence=draft.ocr_confidence,
            extraction_confidence=draft.extraction_confidence,
            review_status="pending",
        )
        db.add(d_row)
        draft_rows.append(d_row)

    job.engine_name = ocr_result.engine_name
    job.engine_version = ocr_result.engine_version
    job.status = "needs_review"
    job.completed_at = datetime.now(UTC)

    if actor_id:
        record_event(
            db,
            action="update",
            target_type="prescription_processing_job",
            target_id=job.id,
            actor_id=actor_id,
            organization_id=job.organization_id,
            patient_id=job.patient_id,
            details={
                "extraction_version": next_ver,
                "draft_count": len(draft_rows),
                "status": "needs_review",
            },
        )

    db.commit()
    return list(extraction_rows_by_page.values()), draft_rows
