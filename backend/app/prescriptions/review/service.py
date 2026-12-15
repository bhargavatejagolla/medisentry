from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.audit.service import record_event
from app.authorization.patient_access import require_patient_access
from app.authorization.permissions import AuthorizationContext, bind_rls_context
from app.db.models import (
    PatientDocumentRow,
    PrescriptionExtractionRow,
    PrescriptionMedicationDraftRow,
    PrescriptionProcessingJobRow,
    PrescriptionReconciliationAnalysisRow,
    PrescriptionReviewEventRow,
    PrescriptionVerificationRow,
)
from app.prescriptions.service import get_prescription_job_detail

from .schemas import (
    REVIEWABLE_FIELDS,
    CandidateReviewRequest,
    DraftDecisionRequest,
    FieldReviewRequest,
    PrescriptionVerificationRequest,
)


def _current_event_version(db: Session, job_id: str) -> int:
    val = db.scalar(
        select(func.max(PrescriptionReviewEventRow.event_version)).where(
            PrescriptionReviewEventRow.job_id == job_id
        )
    )
    return int(val or 0)


def _check_idempotency(
    db: Session,
    *,
    organization_id: str,
    job_id: str,
    idempotency_key: str | None,
) -> PrescriptionReviewEventRow | None:
    if not idempotency_key:
        return None
    return db.scalar(
        select(PrescriptionReviewEventRow).where(
            PrescriptionReviewEventRow.organization_id == organization_id,
            PrescriptionReviewEventRow.job_id == job_id,
            PrescriptionReviewEventRow.idempotency_key == idempotency_key.strip(),
        )
    )


def _load_writable_job_and_draft(
    db: Session,
    context: AuthorizationContext,
    patient_id: str,
    job_id: str,
    draft_id: str | None = None,
) -> tuple[PrescriptionProcessingJobRow, PrescriptionMedicationDraftRow | None]:
    bind_rls_context(db, context, "patient.update")
    patient = require_patient_access(db, context, patient_id, "write")
    if patient.archived_at is not None:
        raise HTTPException(
            status_code=409,
            detail="Archived patient records are read-only; restore the patient first",
        )
    job = db.scalar(
        select(PrescriptionProcessingJobRow).where(
            PrescriptionProcessingJobRow.id == job_id,
            PrescriptionProcessingJobRow.patient_id == patient_id,
            PrescriptionProcessingJobRow.organization_id == str(context.organization_id),
        )
    )
    if job is None:
        raise HTTPException(status_code=404, detail="Prescription processing job not found")

    if draft_id is None:
        return job, None

    draft = db.scalar(
        select(PrescriptionMedicationDraftRow).where(
            PrescriptionMedicationDraftRow.id == draft_id,
            PrescriptionMedicationDraftRow.job_id == job_id,
            PrescriptionMedicationDraftRow.patient_id == patient_id,
            PrescriptionMedicationDraftRow.organization_id == str(context.organization_id),
        )
    )
    if draft is None:
        raise HTTPException(status_code=404, detail="Prescription medication draft not found")
    return job, draft


def _serialize_event(ev: PrescriptionReviewEventRow) -> dict[str, Any]:
    return {
        "id": ev.id,
        "job_id": ev.job_id,
        "draft_id": ev.draft_id,
        "reviewer_id": ev.reviewer_id,
        "event_type": ev.event_type,
        "field_name": ev.field_name,
        "previous_value": json.loads(ev.previous_value_json) if ev.previous_value_json else None,
        "new_value": json.loads(ev.new_value_json) if ev.new_value_json else None,
        "reason": ev.reason,
        "source_page": ev.source_page,
        "source_bbox": json.loads(ev.source_bbox_json) if ev.source_bbox_json else None,
        "extraction_version": ev.extraction_version,
        "catalogue_version_id": ev.catalogue_version_id,
        "event_version": ev.event_version,
        "created_at": ev.created_at.isoformat() if ev.created_at else None,
    }


def list_review_history(
    db: Session,
    context: AuthorizationContext,
    patient_id: str,
    job_id: str,
) -> list[dict[str, Any]]:
    bind_rls_context(db, context, "document.read")
    require_patient_access(db, context, patient_id, "read")
    rows = db.scalars(
        select(PrescriptionReviewEventRow)
        .where(
            PrescriptionReviewEventRow.job_id == job_id,
            PrescriptionReviewEventRow.patient_id == patient_id,
            PrescriptionReviewEventRow.organization_id == str(context.organization_id),
        )
        .order_by(PrescriptionReviewEventRow.event_version.asc())
    ).all()
    return [_serialize_event(r) for r in rows]


def get_review_workspace(
    db: Session,
    context: AuthorizationContext,
    patient_id: str,
    job_id: str,
) -> dict[str, Any]:
    detail = get_prescription_job_detail(db, context, patient_id, job_id)
    doc = db.get(PatientDocumentRow, detail["job"]["document_id"])
    events = db.scalars(
        select(PrescriptionReviewEventRow)
        .where(
            PrescriptionReviewEventRow.job_id == job_id,
            PrescriptionReviewEventRow.patient_id == patient_id,
            PrescriptionReviewEventRow.organization_id == str(context.organization_id),
        )
        .order_by(PrescriptionReviewEventRow.event_version.asc())
    ).all()

    field_states: dict[tuple[str, str], dict[str, Any]] = {}
    for ev in events:
        if ev.event_type == "field_review" and ev.draft_id and ev.field_name:
            new_v = json.loads(ev.new_value_json) if ev.new_value_json else {}
            field_states[(ev.draft_id, ev.field_name)] = {
                "state": new_v.get("state", "pending"),
                "value": new_v.get("value"),
                "reviewer_id": ev.reviewer_id,
                "reason": ev.reason,
                "updated_at": ev.created_at.isoformat() if ev.created_at else None,
            }

    for d in detail["drafts"]:
        d["field_reviews"] = {
            fname: field_states.get((d["id"], fname), {"state": "pending", "value": d.get(f"final_{fname}")})
            for fname in sorted(REVIEWABLE_FIELDS)
        }

    latest_analysis = db.scalar(
        select(PrescriptionReconciliationAnalysisRow)
        .where(
            PrescriptionReconciliationAnalysisRow.job_id == job_id,
            PrescriptionReconciliationAnalysisRow.patient_id == patient_id,
        )
        .order_by(PrescriptionReconciliationAnalysisRow.analysis_version.desc())
        .limit(1)
    )

    pending_drafts = [d["id"] for d in detail["drafts"] if d["review_status"] == "pending"]
    latest_verif = detail["verifications"][0] if detail["verifications"] else None
    blockers: list[str] = []
    if pending_drafts:
        blockers.append(f"{len(pending_drafts)} medication draft(s) still require a clinician decision")
    if not latest_verif or not latest_verif.get("patient_identity_confirmed"):
        blockers.append("Patient identity on the prescription has not been confirmed")

    return {
        **detail,
        "document": (
            {
                "id": doc.id,
                "filename": doc.original_filename,
                "content_type": doc.content_type,
                "size_bytes": doc.size_bytes,
            }
            if doc is not None
            else None
        ),
        "current_event_version": max((e.event_version for e in events), default=0),
        "review_history": [_serialize_event(e) for e in events],
        "reconciliation_analysis": (
            {
                "analysis_version": latest_analysis.analysis_version,
                "summary": json.loads(latest_analysis.summary_json),
                "findings": json.loads(latest_analysis.findings_json),
                "created_at": latest_analysis.created_at.isoformat() if latest_analysis.created_at else None,
            }
            if latest_analysis is not None
            else None
        ),
        "approval_blockers": blockers,
    }


def _commit_review_event(
    db: Session,
    *,
    job: PrescriptionProcessingJobRow,
    context: AuthorizationContext,
    event_type: str,
    draft_id: str | None = None,
    field_name: str | None = None,
    previous_value: Any = None,
    new_value: Any = None,
    reason: str | None = None,
    source_page: int | None = None,
    source_bbox: Any = None,
    extraction_version: int | None = None,
    catalogue_version_id: str | None = None,
    expected_event_version: int | None = None,
    expected_extraction_version: int | None = None,
    idempotency_key: str | None = None,
) -> PrescriptionReviewEventRow:
    curr_ver = _current_event_version(db, job.id)
    if expected_event_version is not None and expected_event_version != curr_ver:
        raise HTTPException(
            status_code=409,
            detail=f"Concurrent review edit detected (expected version {expected_event_version}, current {curr_ver}). Refresh and retry.",
        )
    if expected_extraction_version is not None:
        latest_ext_ver = db.scalar(
            select(func.max(PrescriptionExtractionRow.extraction_version)).where(
                PrescriptionExtractionRow.job_id == job.id
            )
        )
        if latest_ext_ver is not None and int(latest_ext_ver) != expected_extraction_version:
            raise HTTPException(
                status_code=409,
                detail=f"Stale extraction version (expected {expected_extraction_version}, current {int(latest_ext_ver)}). Refresh and retry.",
            )

    ev = PrescriptionReviewEventRow(
        id=str(uuid4()),
        organization_id=job.organization_id,
        patient_id=job.patient_id,
        job_id=job.id,
        draft_id=draft_id,
        reviewer_id=str(context.user_id),
        event_type=event_type,
        field_name=field_name,
        previous_value_json=json.dumps(previous_value) if previous_value is not None else None,
        new_value_json=json.dumps(new_value) if new_value is not None else None,
        reason=reason,
        source_page=source_page,
        source_bbox_json=json.dumps(source_bbox) if source_bbox is not None else None,
        extraction_version=extraction_version,
        catalogue_version_id=catalogue_version_id,
        event_version=curr_ver + 1,
        idempotency_key=idempotency_key.strip() if idempotency_key else None,
    )
    db.add(ev)
    record_event(
        db,
        action="update",
        target_type="prescription_review",
        target_id=ev.id,
        actor_id=str(context.user_id),
        organization_id=job.organization_id,
        patient_id=job.patient_id,
        details={
            "job_id": job.id,
            "draft_id": draft_id,
            "event_type": event_type,
            "field_name": field_name,
            "event_version": ev.event_version,
        },
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Concurrent edit or duplicate review event conflict; refresh and retry.",
        ) from exc
    db.refresh(ev)
    return ev


def _extraction_version_for_draft(db: Session, draft: PrescriptionMedicationDraftRow) -> int | None:
    ext = db.get(PrescriptionExtractionRow, draft.extraction_id)
    return ext.extraction_version if ext else None


def review_draft_field(
    db: Session,
    context: AuthorizationContext,
    patient_id: str,
    job_id: str,
    draft_id: str,
    field_name: str,
    payload: FieldReviewRequest,
) -> dict[str, Any]:
    if field_name not in REVIEWABLE_FIELDS:
        raise HTTPException(status_code=400, detail=f"Unsupported field for review: {field_name}")

    job, draft = _load_writable_job_and_draft(db, context, patient_id, job_id, draft_id)
    assert draft is not None
    existing = _check_idempotency(
        db, organization_id=job.organization_id, job_id=job.id, idempotency_key=payload.idempotency_key
    )
    if existing is not None:
        return get_review_workspace(db, context, patient_id, job_id)

    final_col = f"final_{field_name}"
    prev_val = getattr(draft, final_col)
    extracted_val = getattr(draft, field_name)

    if payload.state == "corrected":
        if not payload.value or not payload.value.strip():
            raise HTTPException(status_code=422, detail="Corrected field state requires a non-empty value")
        if not payload.reason or not payload.reason.strip():
            raise HTTPException(status_code=422, detail="A clinical reason is required when correcting a field")
        new_val: str | None = payload.value.strip()
    elif payload.state == "accepted":
        new_val = (payload.value.strip() if payload.value and payload.value.strip() else extracted_val)
        if not new_val:
            raise HTTPException(status_code=422, detail="Cannot accept an empty field; mark it missing or unreadable")
    else:
        new_val = None

    setattr(draft, final_col, new_val)
    draft.reviewed_by = str(context.user_id)
    draft.reviewed_at = datetime.now(UTC)

    bbox_payload = json.loads(draft.bbox_json) if draft.bbox_json else None
    _commit_review_event(
        db,
        job=job,
        context=context,
        event_type="field_review",
        draft_id=draft.id,
        field_name=field_name,
        previous_value={"value": prev_val, "extracted": extracted_val},
        new_value={"state": payload.state, "value": new_val},
        reason=payload.reason,
        source_page=draft.page_number,
        source_bbox=bbox_payload.get("bounding_boxes") if isinstance(bbox_payload, dict) else None,
        extraction_version=_extraction_version_for_draft(db, draft),
        catalogue_version_id=draft.catalogue_version_id,
        expected_event_version=payload.expected_event_version,
        expected_extraction_version=payload.expected_extraction_version,
        idempotency_key=payload.idempotency_key,
    )
    return get_review_workspace(db, context, patient_id, job_id)


def review_draft_candidate(
    db: Session,
    context: AuthorizationContext,
    patient_id: str,
    job_id: str,
    draft_id: str,
    payload: CandidateReviewRequest,
) -> dict[str, Any]:
    job, draft = _load_writable_job_and_draft(db, context, patient_id, job_id, draft_id)
    assert draft is not None
    existing = _check_idempotency(
        db, organization_id=job.organization_id, job_id=job.id, idempotency_key=payload.idempotency_key
    )
    if existing is not None:
        return get_review_workspace(db, context, patient_id, job_id)

    prev_identity = {
        "resolved_concept_id": draft.resolved_concept_id,
        "resolved_product_id": draft.resolved_product_id,
        "resolution_outcome": draft.resolution_outcome,
    }

    if payload.action == "select":
        if not payload.target_id:
            raise HTTPException(status_code=422, detail="target_id is required when selecting a candidate")
        snap = json.loads(draft.candidates_json) if draft.candidates_json else {}
        cands = snap.get("candidates", []) if isinstance(snap, dict) else []
        matched = next((c for c in cands if c.get("target_id") == payload.target_id), None)
        if matched is None:
            raise HTTPException(status_code=404, detail="Selected candidate does not belong to this draft snapshot")
        draft.resolved_concept_id = matched.get("concept_id")
        draft.resolved_product_id = matched.get("product_id")
        draft.catalogue_version_id = matched.get("catalogue_version_id") or draft.catalogue_version_id
        draft.resolution_outcome = "confirmed"
        ev_type = "candidate_select"
    elif payload.action == "reject":
        draft.resolved_concept_id = None
        draft.resolved_product_id = None
        draft.resolution_outcome = "rejected"
        ev_type = "candidate_reject"
    else:
        draft.resolved_concept_id = None
        draft.resolved_product_id = None
        draft.resolution_outcome = "unmatched"
        ev_type = "candidate_unresolved"

    draft.reviewed_by = str(context.user_id)
    draft.reviewed_at = datetime.now(UTC)

    _commit_review_event(
        db,
        job=job,
        context=context,
        event_type=ev_type,
        draft_id=draft.id,
        previous_value=prev_identity,
        new_value={
            "action": payload.action,
            "target_id": payload.target_id,
            "resolved_concept_id": draft.resolved_concept_id,
            "resolved_product_id": draft.resolved_product_id,
            "resolution_outcome": draft.resolution_outcome,
        },
        reason=payload.reason,
        source_page=draft.page_number,
        extraction_version=_extraction_version_for_draft(db, draft),
        catalogue_version_id=draft.catalogue_version_id,
        expected_event_version=payload.expected_event_version,
        expected_extraction_version=payload.expected_extraction_version,
        idempotency_key=payload.idempotency_key,
    )
    return get_review_workspace(db, context, patient_id, job_id)


def decide_draft(
    db: Session,
    context: AuthorizationContext,
    patient_id: str,
    job_id: str,
    draft_id: str,
    payload: DraftDecisionRequest,
) -> dict[str, Any]:
    job, draft = _load_writable_job_and_draft(db, context, patient_id, job_id, draft_id)
    assert draft is not None
    existing = _check_idempotency(
        db, organization_id=job.organization_id, job_id=job.id, idempotency_key=payload.idempotency_key
    )
    if existing is not None:
        return get_review_workspace(db, context, patient_id, job_id)

    prev_status = draft.review_status
    if payload.decision == "approved":
        missing_mandatory: list[str] = []
        if not (draft.final_medication_name or draft.medication_name):
            missing_mandatory.append("medication_name")
        if not draft.resolved_concept_id and not draft.resolved_product_id and not payload.override_incomplete:
            missing_mandatory.append("confirmed_medication_identity")
        if missing_mandatory:
            raise HTTPException(
                status_code=422,
                detail=f"Cannot approve draft with unresolved mandatory items: {', '.join(missing_mandatory)}",
            )
        if payload.override_incomplete and (not payload.reason or not payload.reason.strip()):
            raise HTTPException(status_code=422, detail="Override approval requires a clinical reason")
        if not draft.final_medication_name and draft.medication_name:
            draft.final_medication_name = draft.medication_name
        has_corrections = db.scalar(
            select(func.count(PrescriptionReviewEventRow.id)).where(
                PrescriptionReviewEventRow.draft_id == draft.id,
                PrescriptionReviewEventRow.event_type == "field_review",
                PrescriptionReviewEventRow.new_value_json.contains('"corrected"'),
            )
        )
        draft.review_status = "edited" if int(has_corrections or 0) > 0 else "confirmed"
    elif payload.decision == "rejected":
        draft.review_status = "rejected"
    else:
        draft.review_status = "pending"

    draft.reviewed_by = str(context.user_id)
    draft.reviewed_at = datetime.now(UTC)

    _commit_review_event(
        db,
        job=job,
        context=context,
        event_type="draft_decision",
        draft_id=draft.id,
        previous_value={"review_status": prev_status},
        new_value={
            "decision": payload.decision,
            "review_status": draft.review_status,
            "override_incomplete": payload.override_incomplete,
        },
        reason=payload.reason,
        source_page=draft.page_number,
        extraction_version=_extraction_version_for_draft(db, draft),
        catalogue_version_id=draft.catalogue_version_id,
        expected_event_version=payload.expected_event_version,
        expected_extraction_version=payload.expected_extraction_version,
        idempotency_key=payload.idempotency_key,
    )
    return get_review_workspace(db, context, patient_id, job_id)


def submit_prescription_verification(
    db: Session,
    context: AuthorizationContext,
    patient_id: str,
    job_id: str,
    payload: PrescriptionVerificationRequest,
) -> dict[str, Any]:
    job, _ = _load_writable_job_and_draft(db, context, patient_id, job_id)
    existing = _check_idempotency(
        db, organization_id=job.organization_id, job_id=job.id, idempotency_key=payload.idempotency_key
    )
    if existing is not None:
        return get_review_workspace(db, context, patient_id, job_id)

    if payload.decision == "approved":
        if not payload.patient_identity_confirmed:
            raise HTTPException(
                status_code=422,
                detail="Patient identity confirmation is required before approving the prescription",
            )
        pending_count = db.scalar(
            select(func.count(PrescriptionMedicationDraftRow.id)).where(
                PrescriptionMedicationDraftRow.job_id == job_id,
                PrescriptionMedicationDraftRow.review_status == "pending",
            )
        )
        if int(pending_count or 0) > 0:
            raise HTTPException(
                status_code=422,
                detail=f"Cannot approve prescription while {pending_count} medication draft(s) remain pending",
            )

    verif = PrescriptionVerificationRow(
        id=str(uuid4()),
        organization_id=job.organization_id,
        patient_id=patient_id,
        job_id=job.id,
        verified_by=str(context.user_id),
        decision=payload.decision,
        patient_identity_confirmed=payload.patient_identity_confirmed,
        notes=payload.notes,
    )
    db.add(verif)

    prev_job_status = job.status
    if payload.decision == "approved":
        job.status = "verified"
    elif payload.decision == "rejected":
        job.status = "rejected"
    else:
        job.status = "needs_review"

    ev_type = "request_reupload" if payload.decision == "needs_reupload" else "prescription_verification"
    _commit_review_event(
        db,
        job=job,
        context=context,
        event_type=ev_type,
        previous_value={"job_status": prev_job_status},
        new_value={
            "decision": payload.decision,
            "job_status": job.status,
            "patient_identity_confirmed": payload.patient_identity_confirmed,
            "verification_id": verif.id,
        },
        reason=payload.notes,
        expected_event_version=payload.expected_event_version,
        expected_extraction_version=payload.expected_extraction_version,
        idempotency_key=payload.idempotency_key,
    )
    return get_review_workspace(db, context, patient_id, job_id)
