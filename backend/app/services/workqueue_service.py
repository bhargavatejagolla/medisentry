"""Phase 6.5–6.7: Clinical review workqueue, reversible alert grouping, and fatigue intelligence."""
from __future__ import annotations

import json
from collections import defaultdict
from typing import Any

from sqlalchemy import case, func, or_, select, tuple_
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
    """Return patient-access-scoped alert workqueue using SQL filtering, pagination, and aggregates."""
    accessible_patient_ids = (
        select(PatientRow.id)
        .where(
            PatientRow.organization_id == str(context.organization_id),
            patient_access_exists(context, PatientRow.id, "read"),
        )
        .subquery()
    )

    caller_uid = str(context.user_id)

    # 1. Bounded SQL aggregates for active alert fatigue & ownership metrics
    active_agg_row = db.execute(
        select(
            func.count(AlertRow.id),
            func.coalesce(
                func.sum(case((AlertRow.assigned_to_user_id == caller_uid, 1), else_=0)),
                0,
            ),
            func.coalesce(
                func.sum(case((AlertRow.assigned_to_user_id.is_(None), 1), else_=0)),
                0,
            ),
        )
        .join(AssessmentRow, AssessmentRow.id == AlertRow.assessment_id)
        .where(
            AssessmentRow.patient_id.in_(select(accessible_patient_ids.c.id)),
            AlertRow.review_status.in_(_ACTIVE_STATUSES),
        )
    ).one()

    raw_active = int(active_agg_row[0] or 0)
    assigned_to_me_count = int(active_agg_row[1] or 0)
    unassigned_active_count = int(active_agg_row[2] or 0)

    cluster_counts = db.execute(
        select(func.count(AlertRow.id))
        .join(AssessmentRow, AssessmentRow.id == AlertRow.assessment_id)
        .where(
            AssessmentRow.patient_id.in_(select(accessible_patient_ids.c.id)),
            AlertRow.review_status.in_(_ACTIVE_STATUSES),
        )
        .group_by(AssessmentRow.patient_id, AlertRow.rule_id)
    ).scalars().all()

    grouped_clusters = len(cluster_counts)
    repeated_patient_rule_clusters = sum(1 for c in cluster_counts if int(c) > 1)
    potential_consolidation_pct = (
        round(((raw_active - grouped_clusters) / raw_active) * 100.0, 1)
        if raw_active > 0
        else 0.0
    )

    # 2. SQL-level filtering
    filters: list[Any] = [
        AssessmentRow.patient_id.in_(select(accessible_patient_ids.c.id)),
    ]
    if status == "active":
        filters.append(AlertRow.review_status.in_(_ACTIVE_STATUSES))
    elif status:
        filters.append(AlertRow.review_status == status)

    if severity:
        filters.append(AlertRow.severity == severity)
    if issue_type:
        filters.append(AlertRow.issue_type == issue_type)

    if assigned_to == "me":
        filters.append(AlertRow.assigned_to_user_id == caller_uid)
    elif assigned_to == "unassigned":
        filters.append(AlertRow.assigned_to_user_id.is_(None))
    elif assigned_to:
        filters.append(AlertRow.assigned_to_user_id == assigned_to)

    if patient_id:
        filters.append(AssessmentRow.patient_id == patient_id)

    total_matching = int(
        db.scalar(
            select(func.count(AlertRow.id))
            .join(AssessmentRow, AssessmentRow.id == AlertRow.assessment_id)
            .where(*filters)
        )
        or 0
    )

    total_groups = 0
    if group_by in ("rule", "patient", "issue_type"):
        group_cols: tuple[Any, ...]
        if group_by == "rule":
            group_cols = (AssessmentRow.patient_id, AlertRow.rule_id)
        elif group_by == "patient":
            group_cols = (AssessmentRow.patient_id,)
        else:
            group_cols = (AlertRow.issue_type,)

        grouped_keys = db.execute(
            select(*group_cols, func.max(AlertRow.score).label("top_score"))
            .join(AssessmentRow, AssessmentRow.id == AlertRow.assessment_id)
            .where(*filters)
            .group_by(*group_cols)
            .order_by(func.max(AlertRow.score).desc())
        ).all()
        total_groups = len(grouped_keys)
        paged_keys = grouped_keys[offset : offset + limit]

        if not paged_keys:
            page_rows = []
        else:
            if group_by == "rule":
                key_filter = tuple_(AssessmentRow.patient_id, AlertRow.rule_id).in_(
                    [(r[0], r[1]) for r in paged_keys]
                )
            elif group_by == "patient":
                key_filter = AssessmentRow.patient_id.in_([r[0] for r in paged_keys])
            else:
                key_filter = AlertRow.issue_type.in_([r[0] for r in paged_keys])

            page_stmt = (
                select(AlertRow)
                .join(AssessmentRow, AssessmentRow.id == AlertRow.assessment_id)
                .where(*filters, key_filter)
                .options(
                    selectinload(AlertRow.assessment).selectinload(AssessmentRow.patient)
                )
                .order_by(AlertRow.score.desc(), AlertRow.id.asc())
            )
            page_rows = list(db.scalars(page_stmt).all())
    else:
        page_stmt = (
            select(AlertRow)
            .join(AssessmentRow, AssessmentRow.id == AlertRow.assessment_id)
            .where(*filters)
            .options(
                selectinload(AlertRow.assessment).selectinload(AssessmentRow.patient)
            )
            .order_by(AlertRow.score.desc(), AlertRow.id.asc())
            .offset(offset)
            .limit(limit)
        )
        page_rows = list(db.scalars(page_stmt).all())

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
                # A rule can fire for many unrelated patients; never merge those cases.
                key = f"{item['patient_id']}::{item['rule_id']}"
                labels[key] = (
                    f"{item['patient_display_name']} · Rule {item['rule_id']}"
                )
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
        "total_groups": total_groups,
        "limit": limit,
        "offset": offset,
        "group_by": group_by,
        "fatigue_metrics": {
            "raw_active_alerts": raw_active,
            "patient_rule_cluster_count": grouped_clusters,
            "potential_consolidation_pct": potential_consolidation_pct,
            "repeated_patient_rule_clusters": repeated_patient_rule_clusters,
            "assigned_to_me_count": assigned_to_me_count,
            "unassigned_active_count": unassigned_active_count,
        },
        "items": items,
        "groups": groups,
    }
