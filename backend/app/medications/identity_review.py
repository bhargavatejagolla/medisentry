from __future__ import annotations

from datetime import UTC, datetime
import json
from typing import Any
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.service import record_event
from app.db.models.medication import (
    MedicationChangeRow,
    MedicationIdentityReviewRow,
    MedicationProductRow,
    PatientMedicationRow,
)


class IdentityReviewError(ValueError):
    """Raised when a clinician identity review payload violates clinical governance."""


def submit_identity_review(
    db: Session,
    *,
    organization_id: str | None,
    reviewed_by: str,
    raw_input: str,
    decision: str,
    target_type: str | None = None,
    target_id: str | None = None,
    catalogue_version_id: str | None = None,
    patient_id: str | None = None,
    patient_medication_id: str | None = None,
    resolver_outcome: str | None = None,
    confidence: float | None = None,
    reason: str | None = None,
) -> MedicationIdentityReviewRow:
    """Persist clinician confirm/reject/needs_review decision, update patient medication, and audit."""
    if decision not in ("confirmed", "rejected", "needs_review"):
        raise IdentityReviewError(f"Unsupported review decision: {decision!r}")
    if decision == "rejected" and not (reason and reason.strip()):
        raise IdentityReviewError("A reason is required when rejecting a medication identity.")
    if decision == "confirmed" and (not target_type or not target_id):
        raise IdentityReviewError("target_type and target_id are required to confirm an identity.")

    now = datetime.now(UTC)

    if patient_medication_id is not None:
        med_row = db.get(PatientMedicationRow, patient_medication_id)
        if med_row is None:
            raise IdentityReviewError(f"Patient medication not found: {patient_medication_id}")
        if patient_id is not None and med_row.patient_id != patient_id:
            raise IdentityReviewError("Patient medication does not belong to the specified patient.")
        patient_id = med_row.patient_id

        prev_state = {
            "concept_id": med_row.concept_id,
            "resolved_med_id": med_row.resolved_med_id,
            "resolution_status": med_row.resolution_status,
            "verification_status": med_row.verification_status,
            "verified": med_row.verified,
        }

        if decision == "confirmed":
            concept_id = target_id if target_type == "concept" else None
            if target_type == "product" and target_id is not None:
                prod = db.get(MedicationProductRow, target_id)
                if prod is not None:
                    concept_id = prod.concept_id
            med_row.concept_id = concept_id
            med_row.resolved_med_id = target_id
            med_row.resolution_status = "confirmed"
            med_row.resolution_method = "clinician_confirmed"
            med_row.resolution_confidence = confidence if confidence is not None else 1.0
            med_row.resolution_ambiguity = False
            med_row.verified = True
            med_row.verification_status = "verified"
            med_row.verified_by = reviewed_by
        elif decision == "rejected":
            med_row.resolution_status = "rejected"
            med_row.resolution_ambiguity = True
            med_row.verified = False
            med_row.verification_status = "rejected"
        else:
            med_row.resolution_status = "ambiguous"
            med_row.resolution_ambiguity = True

        new_state = {
            "concept_id": med_row.concept_id,
            "resolved_med_id": med_row.resolved_med_id,
            "resolution_status": med_row.resolution_status,
            "verification_status": med_row.verification_status,
            "verified": med_row.verified,
            "catalogue_version_id": catalogue_version_id,
        }
        db.add(
            MedicationChangeRow(
                id=str(uuid4()),
                patient_medication_id=med_row.id,
                change_type=f"identity_{decision}",
                previous_state_json=json.dumps(prev_state),
                new_state_json=json.dumps(new_state),
                changed_by=reviewed_by,
                effective_at=now,
            )
        )

    review = MedicationIdentityReviewRow(
        id=str(uuid4()),
        organization_id=organization_id,
        patient_id=patient_id,
        patient_medication_id=patient_medication_id,
        raw_input=raw_input[:255],
        decision=decision,
        target_type=target_type,
        target_id=target_id,
        catalogue_version_id=catalogue_version_id,
        resolver_outcome=resolver_outcome,
        confidence=confidence,
        reason=reason.strip() if reason else None,
        reviewed_by=reviewed_by,
        reviewed_at=now,
    )
    db.add(review)
    db.flush()

    record_event(
        db,
        action="medication.identity_review",
        actor_id=reviewed_by,
        organization_id=organization_id,
        patient_id=patient_id,
        target_type="patient_medication" if patient_medication_id else "catalogue_identity",
        target_id=patient_medication_id or target_id or review.id,
        details={
            "review_id": review.id,
            "decision": decision,
            "raw_input": raw_input,
            "target_type": target_type,
            "target_id": target_id,
            "catalogue_version_id": catalogue_version_id,
            "reason": review.reason,
        },
    )
    db.flush()
    return review


def list_identity_reviews(
    db: Session,
    *,
    organization_id: str | None,
    patient_id: str | None = None,
    limit: int = 50,
) -> list[dict[str, Any]]:
    stmt = select(MedicationIdentityReviewRow).order_by(MedicationIdentityReviewRow.reviewed_at.desc())
    if organization_id is not None:
        stmt = stmt.where(MedicationIdentityReviewRow.organization_id == organization_id)
    if patient_id is not None:
        stmt = stmt.where(MedicationIdentityReviewRow.patient_id == patient_id)

    rows = list(db.scalars(stmt.limit(limit)).all())
    return [
        {
            "id": r.id,
            "patient_id": r.patient_id,
            "patient_medication_id": r.patient_medication_id,
            "raw_input": r.raw_input,
            "decision": r.decision,
            "target_type": r.target_type,
            "target_id": r.target_id,
            "catalogue_version_id": r.catalogue_version_id,
            "resolver_outcome": r.resolver_outcome,
            "confidence": r.confidence,
            "reason": r.reason,
            "reviewed_by": r.reviewed_by,
            "reviewed_at": r.reviewed_at.isoformat(),
        }
        for r in rows
    ]
