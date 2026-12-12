from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from ..db.models import AlertRow, AssessmentRow, PatientMedicationRow, PatientRow
from ..authorization.patient_access import patient_access_exists
from ..authorization.permissions import AuthorizationContext
from ..domain.enums import Severity

_OPEN_STATUSES = ("open", "escalated")


def get_dashboard_summary(db: Session, context: AuthorizationContext | None = None) -> dict[str, Any]:
    patient_scope = select(PatientRow.id)
    if context is not None:
        patient_scope = patient_scope.where(
            PatientRow.organization_id == str(context.organization_id),
            patient_access_exists(context, PatientRow.id, "read"),
        )
    accessible_patient_ids = patient_scope.subquery()
    patients_count = db.scalar(select(func.count(PatientRow.id)).where(
        PatientRow.id.in_(select(accessible_patient_ids.c.id)))) or 0
    medications_count = db.scalar(select(func.count(PatientMedicationRow.id)).where(
        PatientMedicationRow.patient_id.in_(select(accessible_patient_ids.c.id)))) or 0
    assessments_count = db.scalar(select(func.count(AssessmentRow.id)).where(
        AssessmentRow.patient_id.in_(select(accessible_patient_ids.c.id)))) or 0

    unresolved_count = (
        db.scalar(
            select(func.count(PatientMedicationRow.id)).where(
                PatientMedicationRow.resolved_med_id.is_(None),
                PatientMedicationRow.patient_id.in_(select(accessible_patient_ids.c.id)),
            )
        )
        or 0
    )
    ambiguous_count = (
        db.scalar(
            select(func.count(PatientMedicationRow.id)).where(
                PatientMedicationRow.resolution_ambiguity.is_(True),
                PatientMedicationRow.patient_id.in_(select(accessible_patient_ids.c.id)),
            )
        )
        or 0
    )

    # Open alerts (excludes acknowledged & dismissed)
    open_alerts = db.scalars(
        select(AlertRow)
        .join(AssessmentRow, AssessmentRow.id == AlertRow.assessment_id)
        .where(AlertRow.review_status.in_(_OPEN_STATUSES),
               AssessmentRow.patient_id.in_(select(accessible_patient_ids.c.id)))
        .options(selectinload(AlertRow.assessment))
        .order_by(AlertRow.score.desc())
    ).all()

    severity_dist = {s.value: 0 for s in Severity}
    for a in open_alerts:
        if a.severity in severity_dist:
            severity_dist[a.severity] += 1

    # 7-day assessment activity (honest zero-activity days included)
    today = datetime.now(UTC).date()
    day_counts: dict[str, int] = {
        (today - timedelta(days=offset)).isoformat(): 0
        for offset in range(6, -1, -1)
    }
    cutoff = datetime.combine(
        today - timedelta(days=6), datetime.min.time(), tzinfo=UTC
    )
    recent_assessments = db.scalars(
        select(AssessmentRow).where(
            AssessmentRow.created_at >= cutoff,
            AssessmentRow.patient_id.in_(select(accessible_patient_ids.c.id)),
        )
    ).all()
    for row in recent_assessments:
        if row.created_at is not None:
            key = row.created_at.astimezone(UTC).date().isoformat()
            if key in day_counts:
                day_counts[key] += 1

    activity = [{"date": d, "count": c} for d, c in day_counts.items()]

    # Recent open/escalated alerts for review queue (top 6)
    recent_alerts_payload = [
        {
            "id": a.id,
            "assessment_id": a.assessment_id,
            "patient_id": a.assessment.patient_id if a.assessment else "",
            "title": a.title,
            "severity": a.severity,
            "issue_type": a.issue_type,
            "rule_id": a.rule_id,
            "med_names": json.loads(a.med_names_json),
            "review_status": a.review_status,
        }
        for a in open_alerts[:6]
    ]

    # Unresolved or ambiguous medication identities (top 6)
    med_queue_rows = db.scalars(
        select(PatientMedicationRow)
        .where(
            ((PatientMedicationRow.resolved_med_id.is_(None))
             | (PatientMedicationRow.resolution_ambiguity.is_(True))),
            PatientMedicationRow.patient_id.in_(select(accessible_patient_ids.c.id)),
        )
        .limit(6)
    ).all()
    unresolved_queue = [
        {
            "id": m.id,
            "patient_id": m.patient_id,
            "original_name": m.original_name,
            "resolved_med_id": m.resolved_med_id,
            "resolution_confidence": m.resolution_confidence,
            "resolution_method": m.resolution_method,
            "resolution_ambiguity": m.resolution_ambiguity,
        }
        for m in med_queue_rows
    ]

    # Recent patients (top 6)
    recent_patient_rows = db.scalars(
        select(PatientRow)
        .options(selectinload(PatientRow.medications))
        .where(PatientRow.id.in_(select(accessible_patient_ids.c.id)))
        .order_by(PatientRow.created_at.desc())
        .limit(6)
    ).all()
    recent_patients = [
        {
            "id": p.id,
            "age": p.age,
            "egfr": p.egfr,
            "pregnant": p.pregnant,
            "medication_count": len(p.medications),
            "created_at": p.created_at.isoformat() if p.created_at else None,
        }
        for p in recent_patient_rows
    ]

    return {
        "counts": {
            "patients": patients_count,
            "medications": medications_count,
            "assessments": assessments_count,
            "open_alerts": len(open_alerts),
            "high_open_alerts": severity_dist[Severity.HIGH.value],
            "unresolved_medications": unresolved_count,
            "ambiguous_medications": ambiguous_count,
        },
        "severity_distribution": severity_dist,
        "assessment_activity": activity,
        "recent_alerts": recent_alerts_payload,
        "unresolved_queue": unresolved_queue,
        "recent_patients": recent_patients,
    }
