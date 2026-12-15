from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.audit.service import record_event
from app.db.models import (
    PrescriptionExtractionRow,
    PrescriptionMedicationDraftRow,
    PrescriptionProcessingJobRow,
)

from .adapter import resolve_prescription_draft


def resolve_drafts_for_job(
    db: Session,
    job: PrescriptionProcessingJobRow,
    *,
    catalogue_version_id: str | None = None,
    max_candidates: int = 5,
    actor_id: str | None = None,
) -> list[PrescriptionMedicationDraftRow]:
    """Idempotently resolve all medication drafts for the latest extraction of a job.

    Never sets resolved_concept_id / resolved_product_id, never marks review_status='confirmed',
    and never creates or mutates PatientMedicationRow records.
    """
    latest_ver = db.scalar(
        select(func.max(PrescriptionExtractionRow.extraction_version)).where(
            PrescriptionExtractionRow.job_id == job.id
        )
    )
    if latest_ver is None:
        return []

    ext_ids = list(
        db.scalars(
            select(PrescriptionExtractionRow.id).where(
                PrescriptionExtractionRow.job_id == job.id,
                PrescriptionExtractionRow.extraction_version == latest_ver,
            )
        ).all()
    )
    if not ext_ids:
        return []

    drafts = list(
        db.scalars(
            select(PrescriptionMedicationDraftRow)
            .where(
                PrescriptionMedicationDraftRow.job_id == job.id,
                PrescriptionMedicationDraftRow.extraction_id.in_(ext_ids),
            )
            .order_by(
                PrescriptionMedicationDraftRow.page_number.asc(),
                PrescriptionMedicationDraftRow.line_index.asc(),
            )
        ).all()
    )

    for draft in drafts:
        snapshot = resolve_prescription_draft(
            db,
            draft,
            catalogue_version_id=catalogue_version_id,
            max_candidates=max_candidates,
        )
        draft.resolution_outcome = snapshot.prescription_resolution_status
        draft.resolution_confidence = snapshot.top_confidence
        draft.catalogue_version_id = snapshot.catalogue_version_id
        draft.candidates_json = snapshot.model_dump_json()
        # Safety boundary: keep confirmed identity and clinician review pending.
        draft.resolved_concept_id = None
        draft.resolved_product_id = None
        draft.review_status = "pending"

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
                "operation": "identity_resolution",
                "extraction_version": int(latest_ver),
                "draft_count": len(drafts),
            },
        )

    db.commit()
    return drafts
