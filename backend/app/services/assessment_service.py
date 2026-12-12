from __future__ import annotations

import json
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..authorization.permissions import AuthorizationContext
from ..db.models import (AlertReviewRow, AlertRow, AssessmentRow, AuditEventRow, PatientAccessRow, PatientCareTeamRow, PatientMedicationRow, PatientRow)
from ..domain.enums import MedSource, MedStatus
from ..domain.reference import ReferenceData, load_reference
from ..domain.schemas import Patient, PatientMedicationInput
from ..engine.pipeline import run_assessment
from ..engine.resolver import MedicationResolver
from ..intelligence.groq_client import format_alert_prose


@lru_cache
def get_reference() -> ReferenceData:
    data_dir = Path(__file__).resolve().parents[2] / "data" / "reference"
    return load_reference(data_dir)


def _serialize_patient(row: PatientRow) -> dict[str, Any]:
    return {
        "id": row.id,
        "age": row.age,
        "weight_kg": row.weight_kg,
        "egfr": row.egfr,
        "pregnant": row.pregnant,
        "diagnoses": json.loads(row.diagnoses_json),
        "medications": [
            {
                "id": m.id,
                "original_name": m.original_name,
                "strength": m.strength,
                "status": m.status,
                "source": m.source,
                "verified": m.verified,
                "resolved_med_id": m.resolved_med_id,
                "resolution_confidence": m.resolution_confidence,
                "resolution_method": m.resolution_method,
                "resolution_ambiguity": m.resolution_ambiguity,
            }
            for m in row.medications
        ],
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


def _serialize_alert(row: AlertRow) -> dict[str, Any]:
    return {
        "id": row.id,
        "issue_type": row.issue_type,
        "severity": row.severity,
        "rule_id": row.rule_id,
        "reference_version": row.reference_version,
        "med_ids": json.loads(row.med_ids_json),
        "med_names": json.loads(row.med_names_json),
        "match_confidences": json.loads(row.match_confidences_json),
        "uncertainty": row.uncertainty,
        "patient_context_used": json.loads(row.patient_context_json),
        "suggested_action": row.suggested_action,
        "limitations": row.limitations,
        "score": row.score,
        "title": row.title,
        "reasoning": json.loads(row.reasoning_json),
        "review_status": row.review_status,
        "review_reason": row.review_reason,
    }


def _serialize_assessment(row: AssessmentRow) -> dict[str, Any]:
    sorted_alerts = sorted(row.alerts, key=lambda a: a.score, reverse=True)
    return {
        "id": row.id,
        "patient_id": row.patient_id,
        "reference_version": row.reference_version,
        "summary": json.loads(row.summary_json),
        "unresolved_medications": json.loads(row.unresolved_json),
        "polypharmacy_review": (
            json.loads(row.polypharmacy_json) if row.polypharmacy_json else None
        ),
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "alerts": [_serialize_alert(a) for a in sorted_alerts],
        "disclaimer": row.disclaimer,
        "no_issue_statement": row.no_issue_statement,
    }


def create_patient(
    db: Session, payload: dict[str, Any], context: AuthorizationContext | None = None
) -> dict[str, Any]:
    ref = get_reference()
    resolver = MedicationResolver(ref)

    patient_row = PatientRow(
        age=payload.get("age"),
        weight_kg=payload.get("weight_kg"),
        egfr=payload.get("egfr"),
        pregnant=bool(payload.get("pregnant", False)),
        diagnoses_json=json.dumps(payload.get("diagnoses", [])),
        organization_id=str(context.organization_id) if context is not None else None,
        created_by=str(context.user_id) if context is not None else None,
    )
    db.add(patient_row)
    db.flush()
    # The creator receives explicit, auditable patient access; organization membership
    # alone never implies access to every clinical record.
    if context is not None:
        db.add(PatientAccessRow(
            organization_id=str(context.organization_id),
            patient_id=patient_row.id,
            user_id=str(context.user_id),
            granted_by=str(context.user_id),
            access_level="care_lead",
        ))
        db.add(PatientCareTeamRow(
            organization_id=str(context.organization_id),
            patient_id=patient_row.id,
            user_id=str(context.user_id),
            role_label="clinician",
            active=True,
        ))
        # Ensure the creator's access grant is visible to RLS checks for the
        # medication rows flushed immediately after this point.
        db.flush()

    for idx, med_data in enumerate(payload.get("medications", [])):
        med_input = PatientMedicationInput(**med_data)
        resolved = resolver.resolve(med_input, idx)
        med_row = PatientMedicationRow(
            patient_id=patient_row.id,
            original_name=med_input.original_name,
            strength=med_input.strength,
            dose=med_input.dose,
            route=med_input.route,
            frequency=med_input.frequency,
            status=med_input.status.value,
            source=med_input.source.value,
            verified=med_input.verified,
            resolved_med_id=resolved.med_id,
            resolution_confidence=resolved.confidence,
            resolution_method=resolved.method,
            resolution_ambiguity=resolved.ambiguity,
        )
        db.add(med_row)

    db.commit()
    from ..authorization.permissions import bind_rls_context
    if context is not None:
        bind_rls_context(db, context, "patient.create")
    db.refresh(patient_row)
    return get_patient(db, patient_row.id, context) or {}


def list_patients(db: Session, context: AuthorizationContext | None = None) -> list[dict[str, Any]]:
    stmt = (
        select(PatientRow)
        .options(selectinload(PatientRow.medications))
        .order_by(PatientRow.created_at.desc())
    )
    if context is not None:
        from ..authorization.patient_access import patient_access_exists
        stmt = stmt.where(PatientRow.organization_id == str(context.organization_id))
        stmt = stmt.where(patient_access_exists(context, PatientRow.id, "read"))
    rows = db.scalars(stmt).all()
    return [_serialize_patient(r) for r in rows]


def get_patient(db: Session, patient_id: str, context: AuthorizationContext | None = None) -> dict[str, Any] | None:
    stmt = (
        select(PatientRow)
        .where(PatientRow.id == patient_id)
        .options(selectinload(PatientRow.medications))
    )
    if context is not None:
        from ..authorization.patient_access import patient_access_exists
        stmt = stmt.where(
            PatientRow.organization_id == str(context.organization_id),
            patient_access_exists(context, patient_id, "read"),
        )
    row = db.scalar(stmt)
    return _serialize_patient(row) if row else None


def run_and_persist_assessment(
    db: Session, patient_id: str, context: AuthorizationContext | None = None
) -> dict[str, Any] | None:
    stmt = (
        select(PatientRow)
        .where(PatientRow.id == patient_id)
        .options(selectinload(PatientRow.medications))
    )
    if context is not None:
        from ..authorization.patient_access import patient_access_exists
        stmt = stmt.where(
            PatientRow.organization_id == str(context.organization_id),
            patient_access_exists(context, patient_id, "write"),
        )
    patient_row = db.scalar(stmt)
    if patient_row is None:
        return None

    med_inputs = [
        PatientMedicationInput(
            original_name=m.original_name,
            strength=m.strength,
            dose=m.dose,
            route=m.route,
            frequency=m.frequency,
            status=MedStatus(m.status),
            source=MedSource(m.source),
            verified=m.verified,
        )
        for m in patient_row.medications
    ]
    domain_patient = Patient(
        id=UUID(patient_row.id),
        age=patient_row.age,
        weight_kg=patient_row.weight_kg,
        egfr=patient_row.egfr,
        pregnant=patient_row.pregnant,
        diagnoses=json.loads(patient_row.diagnoses_json),
        medications=med_inputs,
    )

    ref = get_reference()
    result = run_assessment(
        domain_patient,
        ref,
        prose_formatter=format_alert_prose,
    )

    assessment_row = AssessmentRow(
        id=result.assessment_id,
        patient_id=patient_row.id,
        reference_version=result.reference_version,
        summary_json=result.summary.model_dump_json(),
        unresolved_json=json.dumps(
            [u.model_dump() for u in result.unresolved_medications]
        ),
        polypharmacy_json=(
            result.polypharmacy_review.model_dump_json()
            if result.polypharmacy_review
            else None
        ),
        disclaimer=result.disclaimer,
        no_issue_statement=result.no_issue_statement,
    )
    db.add(assessment_row)
    db.flush()

    for alert in result.alerts:
        alert_row = AlertRow(
            id=alert.alert_id,
            assessment_id=assessment_row.id,
            issue_type=alert.issue_type.value,
            severity=alert.severity.value,
            rule_id=alert.rule_id,
            reference_version=alert.reference_version,
            med_ids_json=json.dumps(alert.med_ids),
            med_names_json=json.dumps(alert.med_names),
            match_confidences_json=json.dumps(alert.match_confidences),
            uncertainty=alert.uncertainty,
            patient_context_json=json.dumps(alert.patient_context_used),
            suggested_action=alert.suggested_action,
            limitations=alert.limitations,
            score=alert.score,
            title=alert.title,
            reasoning_json=json.dumps(alert.reasoning),
        )
        db.add(alert_row)

    db.commit()
    if context is not None:
        from ..authorization.permissions import bind_rls_context
        bind_rls_context(db, context, "assessment.run")
    return get_assessment(db, assessment_row.id, context)


def get_assessment(db: Session, assessment_id: str, context: AuthorizationContext | None = None) -> dict[str, Any] | None:
    stmt = (
        select(AssessmentRow)
        .where(AssessmentRow.id == assessment_id)
        .options(selectinload(AssessmentRow.alerts))
    )
    if context is not None:
        from ..authorization.patient_access import patient_access_exists
        stmt = stmt.join(PatientRow, PatientRow.id == AssessmentRow.patient_id).where(
            PatientRow.organization_id == str(context.organization_id),
            patient_access_exists(context, PatientRow.id, "read"),
        )
    row = db.scalar(stmt)
    return _serialize_assessment(row) if row else None


def get_patient_history(db: Session, patient_id: str, context: AuthorizationContext | None = None) -> list[dict[str, Any]]:
    stmt = (
        select(AssessmentRow)
        .where(AssessmentRow.patient_id == patient_id)
        .order_by(AssessmentRow.created_at.desc())
    )
    if context is not None:
        from ..authorization.patient_access import patient_access_exists
        stmt = stmt.join(PatientRow, PatientRow.id == AssessmentRow.patient_id).where(
            PatientRow.organization_id == str(context.organization_id),
            patient_access_exists(context, patient_id, "read"),
        )
    rows = db.scalars(stmt).all()
    return [
        {
            "id": r.id,
            "created_at": r.created_at.isoformat() if r.created_at else None,
            "summary": json.loads(r.summary_json),
        }
        for r in rows
    ]


_ACTION_STATUS = {
    "acknowledge": "acknowledged",
    "escalate": "escalated",
    "dismiss": "dismissed",
}


def review_alert(
    db: Session,
    alert_id: str,
    action: str,
    reason: str | None = None,
    context: AuthorizationContext | None = None,
) -> dict[str, Any] | None:
    stmt = select(AlertRow).where(AlertRow.id == alert_id)
    if context is not None:
        from ..authorization.patient_access import patient_access_exists
        stmt = stmt.join(AssessmentRow, AssessmentRow.id == AlertRow.assessment_id).join(
            PatientRow, PatientRow.id == AssessmentRow.patient_id
        ).where(
            PatientRow.organization_id == str(context.organization_id),
            patient_access_exists(context, PatientRow.id, "read"),
        )
    row = db.scalar(stmt)
    if row is None:
        return None
    status = _ACTION_STATUS.get(action)
    if status is None:
        raise ValueError(f"Unsupported review action: {action}")
    if action == "dismiss" and not (reason and reason.strip()):
        raise ValueError("Reason is required when dismissing an alert.")

    row.review_status = status
    row.review_reason = reason.strip() if reason else None
    row.reviewed_at = datetime.now(UTC)
    if context is not None:
        db.add(AlertReviewRow(
            alert_id=row.id,
            reviewer_id=str(context.user_id),
            decision=action,
            reason=row.review_reason,
            occurred_at=row.reviewed_at,
        ))
        db.add(AuditEventRow(
            organization_id=str(context.organization_id),
            patient_id=db.scalar(select(AssessmentRow.patient_id).where(AssessmentRow.id == row.assessment_id)),
            actor_user_id=str(context.user_id),
            action="review",
            target_type="alert",
            target_id=row.id,
            details_json=json.dumps({"decision": status, "reason": row.review_reason}),
        ))
    db.commit()
    if context is not None:
        from ..authorization.permissions import bind_rls_context
        bind_rls_context(db, context, "alert.review")
    db.refresh(row)

    return {
        "id": row.id,
        "review_status": row.review_status,
        "review_reason": row.review_reason,
        "reviewed_at": row.reviewed_at.isoformat() if row.reviewed_at else None,
    }
