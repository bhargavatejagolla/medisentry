from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from ..db.models import (
    AlertRow,
    AssessmentRow,
    AuditEventRow,
    ClinicalObservationRow,
    MedicationChangeRow,
    PatientConditionRow,
    PatientMedicationRow,
    PatientRow,
)
from ..authorization.patient_access import patient_access_exists
from ..authorization.permissions import AuthorizationContext
from ..domain.enums import Severity

_OPEN_STATUSES = ("open", "under_investigation", "escalated")


def _as_utc(dt: datetime | None) -> datetime | None:
    """Normalize naive (e.g. SQLite) or offset-aware datetimes to UTC for safe comparison."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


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

    # Operational review metrics (Phase 6.8)
    all_accessible_alerts = db.scalars(
        select(AlertRow)
        .join(AssessmentRow, AssessmentRow.id == AlertRow.assessment_id)
        .where(AssessmentRow.patient_id.in_(select(accessible_patient_ids.c.id)))
        .options(selectinload(AlertRow.assessment))
    ).all()
    status_counts = {
        "open": 0,
        "under_investigation": 0,
        "escalated": 0,
        "acknowledged": 0,
        "resolved": 0,
        "dismissed": 0,
    }
    turnaround_hours: list[float] = []
    assigned_to_me = 0
    unassigned_active = 0
    caller_uid = str(context.user_id) if context is not None else None
    for a in all_accessible_alerts:
        if a.review_status in status_counts:
            status_counts[a.review_status] += 1
        if a.review_status in _OPEN_STATUSES:
            assignee = getattr(a, "assigned_to_user_id", None)
            if caller_uid and assignee == caller_uid:
                assigned_to_me += 1
            elif not assignee:
                unassigned_active += 1
        if a.reviewed_at is not None and a.assessment and a.assessment.created_at is not None:
            reviewed_utc = _as_utc(a.reviewed_at)
            created_utc = _as_utc(a.assessment.created_at)
            if reviewed_utc is not None and created_utc is not None:
                delta_h = (reviewed_utc - created_utc).total_seconds() / 3600.0
                if delta_h >= 0:
                    turnaround_hours.append(delta_h)

    # Operational metric definitions:
    # - resolution_rate_pct: (alerts with review_status == 'resolved') / (total accessible alerts) * 100
    # - closure_rate_pct: (alerts with review_status in ('resolved', 'dismissed')) / (total accessible alerts) * 100
    # - avg_review_hours: mean hours from assessment.created_at to alert.reviewed_at across reviewed alerts
    total_alerts = len(all_accessible_alerts)
    resolved_alerts = status_counts["resolved"]
    closed_alerts = status_counts["resolved"] + status_counts["dismissed"]
    resolution_rate_pct = (
        round((resolved_alerts / total_alerts) * 100.0, 1) if total_alerts > 0 else 0.0
    )
    closure_rate_pct = (
        round((closed_alerts / total_alerts) * 100.0, 1) if total_alerts > 0 else 0.0
    )
    avg_review_hours = (
        round(sum(turnaround_hours) / len(turnaround_hours), 1)
        if turnaround_hours
        else None
    )

    # Continuous assessment review triggers (Phase 6.9)
    # Note: detects clinical/medication changes after the latest assessment (including deletes & status transitions);
    # this is a clinician review trigger, not an automatic reassessment.
    all_patients_for_reassess = db.scalars(
        select(PatientRow).where(PatientRow.id.in_(select(accessible_patient_ids.c.id)))
    ).all()
    reassessment_queue: list[dict[str, Any]] = []
    for p in all_patients_for_reassess:
        last_assessed_at = _as_utc(
            db.scalar(
                select(func.max(AssessmentRow.created_at)).where(AssessmentRow.patient_id == p.id)
            )
        )
        latest_med_at = _as_utc(
            db.scalar(
                select(func.max(PatientMedicationRow.updated_at)).where(
                    PatientMedicationRow.patient_id == p.id
                )
            )
        )
        latest_med_change_at = _as_utc(
            db.scalar(
                select(func.max(MedicationChangeRow.effective_at))
                .join(
                    PatientMedicationRow,
                    PatientMedicationRow.id == MedicationChangeRow.patient_medication_id,
                )
                .where(PatientMedicationRow.patient_id == p.id)
            )
        )
        latest_clinical_audit_at = _as_utc(
            db.scalar(
                select(func.max(AuditEventRow.occurred_at)).where(
                    AuditEventRow.patient_id == p.id,
                    AuditEventRow.target_type.in_(
                        ("medication", "patient_medication", "observation", "condition")
                    ),
                    AuditEventRow.action.in_(
                        (
                            "create",
                            "update",
                            "discontinue",
                            "delete",
                            "medication_created",
                            "medication_updated",
                            "medication_discontinued",
                        )
                    ),
                )
            )
        )
        latest_obs_at = _as_utc(
            db.scalar(
                select(func.max(ClinicalObservationRow.recorded_at)).where(
                    ClinicalObservationRow.patient_id == p.id
                )
            )
        )
        latest_cond_at = _as_utc(
            db.scalar(
                select(func.max(PatientConditionRow.recorded_at)).where(
                    PatientConditionRow.patient_id == p.id
                )
            )
        )
        change_points: list[tuple[datetime, str]] = []
        if latest_med_at is not None:
            change_points.append((latest_med_at, "Medication list updated"))
        if latest_med_change_at is not None:
            change_points.append((latest_med_change_at, "Medication status changed"))
        if latest_clinical_audit_at is not None:
            change_points.append((latest_clinical_audit_at, "Clinical record modified or removed"))
        if latest_obs_at is not None:
            change_points.append((latest_obs_at, "Clinical observation recorded"))
        if latest_cond_at is not None:
            change_points.append((latest_cond_at, "Condition/diagnosis updated"))

        if not change_points:
            continue
        latest_change_at, reason_text = max(change_points, key=lambda pair: pair[0])
        if last_assessed_at is None or latest_change_at > last_assessed_at:
            reassessment_queue.append(
                {
                    "patient_id": p.id,
                    "display_name": p.display_name or p.preferred_name or p.id,
                    "reason": (
                        "Never assessed since clinical records added"
                        if last_assessed_at is None
                        else f"{reason_text} after last assessment"
                    ),
                    "latest_change_at": latest_change_at.isoformat(),
                    "last_assessed_at": (
                        last_assessed_at.isoformat() if last_assessed_at else None
                    ),
                }
            )
    reassessment_queue.sort(key=lambda item: item["latest_change_at"], reverse=True)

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
        "operational_metrics": {
            "review_status_counts": status_counts,
            "resolution_rate_pct": resolution_rate_pct,
            "closure_rate_pct": closure_rate_pct,
            "avg_review_hours": avg_review_hours,
            "assigned_to_me": assigned_to_me,
            "unassigned_active": unassigned_active,
        },
        "reassessment_queue": reassessment_queue[:6],
    }
