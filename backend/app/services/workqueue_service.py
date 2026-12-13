"""Phase 6.5–6.7: Clinical review workqueue, reversible alert grouping, and fatigue intelligence."""
from __future__ import annotations

import json
from collections import defaultdict
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..authorization.patient_access import patient_access_exists
from ..authorization.permissions import AuthorizationContext
from ..db.models import AlertRow, AssessmentRow, PatientRow, ProfileRow

_ACTIVE_STATUSES = ("open", "under_investigation", "escalated")
_SEVERITY_RANK = {
    "high": 5,
    "moderate": 4,
    "review_recommended": 3,
    "low": 2,
    "info": 1,
}


def get_workqueue(
    db: Session,
    context: AuthorizationContext,
    *,
    status: str | None = None,
    severity: str | None = None,
    issue_type: str | None = None,
    assigned_to: str | None = None,
    patient_id: str | None = None,
    group_by: str = "none",
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    """Return patient-access-scoped alert workqueue with reversible grouping & fatigue metrics."""
    accessible_patient_ids = (
        select(PatientRow.id)
        .where(
            PatientRow.organization_id == str(context.organization_id),
            patient_access_exists(context, PatientRow.id, "read"),
        )
        .subquery()
    )

    base_stmt = (
        select(AlertRow)
        .join(AssessmentRow, AssessmentRow.id == AlertRow.assessment_id)
        .where(AssessmentRow.patient_id.in_(select(accessible_patient_ids.c.id)))
        .options(
            selectinload(AlertRow.assessment).selectinload(AssessmentRow.patient)
        )
        .order_by(AlertRow.score.desc(), AlertRow.id.asc())
    )

    all_accessible = list(db.scalars(base_stmt).all())

    # Compute org+patient-scoped active fatigue metrics from real accessible alerts
    active_alerts = [a for a in all_accessible if a.review_status in _ACTIVE_STATUSES]
    active_rule_groups: dict[str, int] = defaultdict(int)
    assigned_to_me_count = 0
    unassigned_active_count = 0
    for a in active_alerts:
        active_rule_groups[a.rule_id] += 1
        assignee = getattr(a, "assigned_to_user_id", None)
        if assignee == str(context.user_id):
            assigned_to_me_count += 1
        elif not assignee:
            unassigned_active_count += 1

    raw_active = len(active_alerts)
    grouped_clusters = len(active_rule_groups)
    repeated_rule_clusters = sum(1 for count in active_rule_groups.values() if count > 1)
    fatigue_reduction_pct = (
        round(((raw_active - grouped_clusters) / raw_active) * 100.0, 1)
        if raw_active > 0
        else 0.0
    )

    # Apply requested workqueue filters
    filtered: list[AlertRow] = []
    for a in all_accessible:
        if status == "active":
            if a.review_status not in _ACTIVE_STATUSES:
                continue
        elif status and a.review_status != status:
            continue

        if severity and a.severity != severity:
            continue
        if issue_type and a.issue_type != issue_type:
            continue

        assignee = getattr(a, "assigned_to_user_id", None)
        if assigned_to == "me" and assignee != str(context.user_id):
            continue
        elif assigned_to == "unassigned" and assignee is not None:
            continue
        elif assigned_to and assigned_to not in ("me", "unassigned") and assignee != assigned_to:
            continue

        pid = a.assessment.patient_id if a.assessment else ""
        if patient_id and pid != patient_id:
            continue

        filtered.append(a)

    total_matching = len(filtered)
    page_rows = filtered[offset : offset + limit]

    assignee_ids = {
        getattr(a, "assigned_to_user_id", None)
        for a in page_rows
        if getattr(a, "assigned_to_user_id", None)
    }
    clean_ids = {uid for uid in assignee_ids if uid}
    profile_names: dict[str, str] = {}
    if clean_ids:
        profiles = db.scalars(select(ProfileRow).where(ProfileRow.id.in_(clean_ids))).all()
        profile_names = {p.id: (p.display_name or p.email or p.id) for p in profiles}

    items: list[dict[str, Any]] = []
    for a in page_rows:
        patient = a.assessment.patient if a.assessment else None
        pid = a.assessment.patient_id if a.assessment else ""
        assignee = getattr(a, "assigned_to_user_id", None)
        items.append(
            {
                "id": a.id,
                "assessment_id": a.assessment_id,
                "patient_id": pid,
                "patient_display_name": (
                    (patient.display_name or patient.preferred_name or pid)
                    if patient
                    else pid
                ),
                "title": a.title,
                "severity": a.severity,
                "issue_type": a.issue_type,
                "rule_id": a.rule_id,
                "med_names": json.loads(a.med_names_json or "[]"),
                "score": a.score,
                "review_status": a.review_status,
                "assigned_to_user_id": assignee,
                "assigned_to_name": profile_names.get(assignee) if assignee else None,
                "version": getattr(a, "version", 1),
                "uncertainty": a.uncertainty,
                "created_at": (
                    a.assessment.created_at.isoformat()
                    if a.assessment and a.assessment.created_at
                    else None
                ),
            }
        )

    groups: list[dict[str, Any]] = []
    if group_by in ("rule", "patient", "issue_type"):
        buckets: dict[str, list[dict[str, Any]]] = defaultdict(list)
        labels: dict[str, str] = {}
        for item in items:
            if group_by == "rule":
                key = str(item["rule_id"])
                labels[key] = f"Rule {item['rule_id']} · {item['title']}"
            elif group_by == "patient":
                key = str(item["patient_id"])
                labels[key] = str(item["patient_display_name"])
            else:
                key = str(item["issue_type"])
                labels[key] = str(item["issue_type"]).replace("_", " ").title()
            buckets[key].append(item)

        for key, bucket_items in buckets.items():
            top_item = max(
                bucket_items,
                key=lambda x: (_SEVERITY_RANK.get(x["severity"], 0), x["score"]),
            )
            groups.append(
                {
                    "group_key": key,
                    "group_label": labels[key],
                    "count": len(bucket_items),
                    "highest_severity": top_item["severity"],
                    "top_score": top_item["score"],
                    "alerts": bucket_items,
                }
            )
        groups.sort(
            key=lambda g: (_SEVERITY_RANK.get(g["highest_severity"], 0), g["top_score"]),
            reverse=True,
        )

    return {
        "total_matching": total_matching,
        "group_by": group_by,
        "fatigue_metrics": {
            "raw_active_alerts": raw_active,
            "grouped_cluster_count": grouped_clusters,
            "fatigue_reduction_pct": fatigue_reduction_pct,
            "repeated_rule_clusters": repeated_rule_clusters,
            "assigned_to_me_count": assigned_to_me_count,
            "unassigned_active_count": unassigned_active_count,
        },
        "items": items,
        "groups": groups,
    }
