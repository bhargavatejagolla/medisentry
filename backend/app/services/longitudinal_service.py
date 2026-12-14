"""Phase 7.1, 7.2, and 7.5: Bitemporal patient timeline & longitudinal risk trends."""
from __future__ import annotations

import base64
import json
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session, selectinload

from ..authorization.patient_access import patient_access_exists
from ..authorization.permissions import AuthorizationContext
from ..db.models import (
    AssessmentRow,
    ClinicalObservationRow,
    MedicationChangeRow,
    PatientConditionRow,
    PatientEncounterRow,
    PatientMedicationRow,
    PatientRow,
    ProfileRow,
)


def _iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC).isoformat()
    return dt.astimezone(UTC).isoformat()


def _verify_patient_read(
    db: Session,
    patient_id: str,
    context: AuthorizationContext,
) -> PatientRow | None:
    return db.scalar(
        select(PatientRow).where(
            PatientRow.id == patient_id,
            PatientRow.organization_id == str(context.organization_id),
            patient_access_exists(context, PatientRow.id, "read"),
        )
    )


def _encode_cursor(eff: str | None, rec: str | None, eid: str) -> str:
    raw = json.dumps({"e": eff or "", "r": rec or "", "id": eid}, separators=(",", ":"))
    return base64.urlsafe_b64encode(raw.encode("utf-8")).decode("ascii")


def _parse_iso_utc(raw: str | None) -> datetime | None:
    if not raw:
        return None
    parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)


def _decode_cursor(
    cursor: str | None,
) -> tuple[datetime | None, datetime | None, tuple[str, str, str] | None]:
    if not cursor:
        return None, None, None
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        obj = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
        if isinstance(obj, dict) and "e" in obj and "id" in obj:
            eff_str = str(obj.get("e") or "")
            rec_str = str(obj.get("r") or "")
            eid = str(obj.get("id") or "")
            return _parse_iso_utc(eff_str), _parse_iso_utc(rec_str), (eff_str, rec_str, eid)
    except Exception:
        pass
    eff_dt = _parse_iso_utc(cursor)
    iso_eff = eff_dt.isoformat() if eff_dt else ""
    return eff_dt, None, (iso_eff, "", "")


def _keyset_where(
    eff_col: Any,
    rec_col: Any,
    id_col: Any,
    source_prefix: str,
    c_eff: datetime | None,
    c_rec: datetime | None,
    c_eid: str,
) -> Any | None:
    if c_eff is None:
        return None
    if c_rec is None:
        return eff_col < c_eff
    c_prefix, _, c_raw_id = c_eid.partition(":")
    if source_prefix == c_prefix:
        return or_(
            eff_col < c_eff,
            and_(eff_col == c_eff, rec_col < c_rec),
            and_(eff_col == c_eff, rec_col == c_rec, id_col < c_raw_id),
        )
    if source_prefix < c_prefix:
        return or_(
            eff_col < c_eff,
            and_(eff_col == c_eff, rec_col <= c_rec),
        )
    return or_(
        eff_col < c_eff,
        and_(eff_col == c_eff, rec_col < c_rec),
    )


def get_patient_timeline(
    db: Session,
    patient_id: str,
    context: AuthorizationContext,
    *,
    event_type: str | None = None,
    limit: int = 50,
    before: str | None = None,
) -> dict[str, Any] | None:
    """Return SQL-keyset-paginated bitemporal timeline across clinical events."""
    patient = _verify_patient_read(db, patient_id, context)
    if patient is None:
        return None

    c_eff, c_rec, cursor_tuple = _decode_cursor(before)
    c_eid = cursor_tuple[2] if cursor_tuple else ""
    fetch_limit = limit + 1

    med_rows = list(
        db.scalars(
            select(PatientMedicationRow).where(PatientMedicationRow.patient_id == patient_id)
        ).all()
    )
    med_name_map = {m.id: m.original_name for m in med_rows}

    med_changes: list[MedicationChangeRow] = []
    if not event_type or event_type == "medication":
        mc_stmt = (
            select(MedicationChangeRow)
            .join(
                PatientMedicationRow,
                PatientMedicationRow.id == MedicationChangeRow.patient_medication_id,
            )
            .where(PatientMedicationRow.patient_id == patient_id)
        )
        kw = _keyset_where(
            MedicationChangeRow.effective_at,
            MedicationChangeRow.recorded_at,
            MedicationChangeRow.id,
            "med_change",
            c_eff,
            c_rec,
            c_eid,
        )
        if kw is not None:
            mc_stmt = mc_stmt.where(kw)
        med_changes = list(
            db.scalars(
                mc_stmt.order_by(
                    MedicationChangeRow.effective_at.desc(),
                    MedicationChangeRow.recorded_at.desc(),
                    MedicationChangeRow.id.desc(),
                ).limit(fetch_limit)
            ).all()
        )

    observations: list[ClinicalObservationRow] = []
    if not event_type or event_type == "observation":
        obs_stmt = select(ClinicalObservationRow).where(ClinicalObservationRow.patient_id == patient_id)
        kw = _keyset_where(
            ClinicalObservationRow.observed_at,
            ClinicalObservationRow.recorded_at,
            ClinicalObservationRow.id,
            "observation",
            c_eff,
            c_rec,
            c_eid,
        )
        if kw is not None:
            obs_stmt = obs_stmt.where(kw)
        observations = list(
            db.scalars(
                obs_stmt.order_by(
                    ClinicalObservationRow.observed_at.desc(),
                    ClinicalObservationRow.recorded_at.desc(),
                    ClinicalObservationRow.id.desc(),
                ).limit(fetch_limit)
            ).all()
        )

    conditions: list[PatientConditionRow] = []
    if not event_type or event_type == "condition":
        cond_eff = func.coalesce(PatientConditionRow.onset_at, PatientConditionRow.recorded_at)
        cond_stmt = select(PatientConditionRow).where(PatientConditionRow.patient_id == patient_id)
        kw = _keyset_where(
            cond_eff,
            PatientConditionRow.recorded_at,
            PatientConditionRow.id,
            "condition",
            c_eff,
            c_rec,
            c_eid,
        )
        if kw is not None:
            cond_stmt = cond_stmt.where(kw)
        conditions = list(
            db.scalars(
                cond_stmt.order_by(
                    cond_eff.desc(),
                    PatientConditionRow.recorded_at.desc(),
                    PatientConditionRow.id.desc(),
                ).limit(fetch_limit)
            ).all()
        )

    encounters: list[PatientEncounterRow] = []
    if not event_type or event_type == "encounter":
        enc_stmt = select(PatientEncounterRow).where(PatientEncounterRow.patient_id == patient_id)
        kw = _keyset_where(
            PatientEncounterRow.started_at,
            PatientEncounterRow.recorded_at,
            PatientEncounterRow.id,
            "encounter",
            c_eff,
            c_rec,
            c_eid,
        )
        if kw is not None:
            enc_stmt = enc_stmt.where(kw)
        encounters = list(
            db.scalars(
                enc_stmt.order_by(
                    PatientEncounterRow.started_at.desc(),
                    PatientEncounterRow.recorded_at.desc(),
                    PatientEncounterRow.id.desc(),
                ).limit(fetch_limit)
            ).all()
        )

    assessments: list[AssessmentRow] = []
    if not event_type or event_type == "assessment":
        ass_stmt = select(AssessmentRow).where(AssessmentRow.patient_id == patient_id)
        kw = _keyset_where(
            AssessmentRow.created_at,
            AssessmentRow.created_at,
            AssessmentRow.id,
            "assessment",
            c_eff,
            c_rec,
            c_eid,
        )
        if kw is not None:
            ass_stmt = ass_stmt.where(kw)
        assessments = list(
            db.scalars(
                ass_stmt.order_by(
                    AssessmentRow.created_at.desc(),
                    AssessmentRow.id.desc(),
                ).limit(fetch_limit)
            ).all()
        )

    actor_ids: set[str] = set()
    for mc in med_changes:
        if mc.changed_by:
            actor_ids.add(mc.changed_by)
    for obs in observations:
        if obs.recorded_by:
            actor_ids.add(obs.recorded_by)
    for enc in encounters:
        if enc.clinician_id:
            actor_ids.add(enc.clinician_id)
    for assess in assessments:
        if assess.triggered_by:
            actor_ids.add(assess.triggered_by)

    actor_names: dict[str, str] = {}
    if actor_ids:
        profiles = db.scalars(select(ProfileRow).where(ProfileRow.id.in_(actor_ids))).all()
        actor_names = {p.id: (p.display_name or p.email or p.id) for p in profiles}

    events: list[dict[str, Any]] = []

    for mc in med_changes:
        prev_state = json.loads(mc.previous_state_json) if mc.previous_state_json else None
        new_state = json.loads(mc.new_state_json)
        med_name = new_state.get("original_name") or med_name_map.get(mc.patient_medication_id) or "Medication"
        events.append(
            {
                "event_id": f"med_change:{mc.id}",
                "event_type": "medication",
                "subtype": mc.change_type,
                "title": f"{med_name} — {mc.change_type.replace('_', ' ')}",
                "effective_at": _iso(mc.effective_at),
                "recorded_at": _iso(mc.recorded_at),
                "actor_id": mc.changed_by,
                "actor_name": actor_names.get(mc.changed_by) if mc.changed_by else None,
                "source": new_state.get("source") or "clinician",
                "previous_state": prev_state,
                "new_state": new_state,
                "reason": new_state.get("discontinuation_reason"),
                "reference_id": mc.patient_medication_id,
            }
        )

    for obs in observations:
        val = (
            f"{obs.value_numeric} {obs.unit or ''}".strip()
            if obs.value_numeric is not None
            else (obs.value_text or "")
        )
        events.append(
            {
                "event_id": f"observation:{obs.id}",
                "event_type": "observation",
                "subtype": obs.observation_type,
                "title": f"{obs.observation_type}: {val}".strip(),
                "effective_at": _iso(obs.observed_at),
                "recorded_at": _iso(obs.recorded_at),
                "actor_id": obs.recorded_by,
                "actor_name": actor_names.get(obs.recorded_by) if obs.recorded_by else None,
                "source": obs.source,
                "previous_state": None,
                "new_state": {
                    "observation_type": obs.observation_type,
                    "value_numeric": obs.value_numeric,
                    "value_text": obs.value_text,
                    "unit": obs.unit,
                    "verification_status": obs.verification_status,
                },
                "reason": obs.notes,
                "reference_id": obs.id,
            }
        )

    for cond in conditions:
        eff_dt = cond.onset_at or cond.recorded_at
        events.append(
            {
                "event_id": f"condition:{cond.id}",
                "event_type": "condition",
                "subtype": cond.clinical_status,
                "title": f"Condition: {cond.condition_name} ({cond.clinical_status})",
                "effective_at": _iso(eff_dt),
                "recorded_at": _iso(cond.recorded_at),
                "actor_id": None,
                "actor_name": None,
                "source": cond.source,
                "previous_state": None,
                "new_state": {
                    "condition_name": cond.condition_name,
                    "code": cond.code,
                    "clinical_status": cond.clinical_status,
                    "verification_status": cond.verification_status,
                },
                "reason": cond.notes,
                "reference_id": cond.id,
            }
        )

    for enc in encounters:
        events.append(
            {
                "event_id": f"encounter:{enc.id}",
                "event_type": "encounter",
                "subtype": enc.encounter_type,
                "title": f"Encounter: {enc.encounter_type}",
                "effective_at": _iso(enc.started_at),
                "recorded_at": _iso(enc.recorded_at),
                "actor_id": enc.clinician_id,
                "actor_name": actor_names.get(enc.clinician_id) if enc.clinician_id else None,
                "source": "encounter",
                "previous_state": None,
                "new_state": {"encounter_type": enc.encounter_type, "status": enc.encounter_status},
                "reason": enc.reason or enc.summary,
                "reference_id": enc.id,
            }
        )

    for assess in assessments:
        summary = json.loads(assess.summary_json or "{}")
        events.append(
            {
                "event_id": f"assessment:{assess.id}",
                "event_type": "assessment",
                "subtype": assess.completeness_status,
                "title": f"Safety Assessment ({summary.get('total_alerts', 0)} alerts)",
                "effective_at": _iso(assess.created_at),
                "recorded_at": _iso(assess.created_at),
                "actor_id": assess.triggered_by,
                "actor_name": actor_names.get(assess.triggered_by) if assess.triggered_by else None,
                "source": "safety_engine",
                "previous_state": None,
                "new_state": {
                    "assessment_id": assess.id,
                    "reference_version": assess.reference_version,
                    "completeness_status": assess.completeness_status,
                    "total_alerts": summary.get("total_alerts", 0),
                    "high": summary.get("high", 0),
                    "moderate": summary.get("moderate", 0),
                },
                "reason": None,
                "reference_id": assess.id,
            }
        )

    def _sort_key(e: dict[str, Any]) -> tuple[str, str, str]:
        return (e["effective_at"] or "", e["recorded_at"] or "", str(e["event_id"]))

    events.sort(key=_sort_key, reverse=True)
    if cursor_tuple is not None:
        events = [e for e in events if _sort_key(e) < cursor_tuple]

    has_more = len(events) > limit
    page_items = events[:limit]
    next_cursor = (
        _encode_cursor(
            page_items[-1]["effective_at"],
            page_items[-1]["recorded_at"],
            str(page_items[-1]["event_id"]),
        )
        if (has_more and page_items)
        else None
    )
    return {
        "items": page_items,
        "next_cursor": next_cursor,
        "has_more": has_more,
    }


def get_patient_trends(
    db: Session,
    patient_id: str,
    context: AuthorizationContext,
) -> dict[str, Any] | None:
    """Compute longitudinal risk, medication count, and observation trends from historical snapshots."""
    patient = _verify_patient_read(db, patient_id, context)
    if patient is None:
        return None

    assessments = list(
        db.scalars(
            select(AssessmentRow)
            .where(AssessmentRow.patient_id == patient_id)
            .options(
                selectinload(AssessmentRow.alerts),
                selectinload(AssessmentRow.medication_snapshots),
            )
            .order_by(AssessmentRow.created_at.asc())
        ).all()
    )

    points: list[dict[str, Any]] = []
    for a in assessments:
        summary = json.loads(a.summary_json or "{}")
        unresolved_list = json.loads(a.unresolved_json or "[]")
        by_type = {"interaction": 0, "duplicate": 0, "renal": 0, "contraindication": 0, "polypharmacy": 0}
        by_sev = {"high": 0, "moderate": 0, "low": 0, "review_recommended": 0, "info": 0}
        open_count = 0
        for al in a.alerts:
            if al.issue_type in by_type:
                by_type[al.issue_type] += 1
            if al.severity in by_sev:
                by_sev[al.severity] += 1
            if al.review_status in ("open", "under_investigation", "escalated"):
                open_count += 1

        points.append(
            {
                "assessment_id": a.id,
                "assessed_at": _iso(a.created_at),
                "completeness_status": summary.get("assessment_completeness", a.completeness_status),
                "medication_count": len(a.medication_snapshots),
                "unresolved_med_count": len(unresolved_list),
                "total_alerts": len(a.alerts),
                "open_alert_count": open_count,
                "high_count": by_sev["high"],
                "moderate_count": by_sev["moderate"],
                "interaction_count": by_type["interaction"],
                "duplicate_count": by_type["duplicate"],
                "renal_count": by_type["renal"],
                "contraindication_count": by_type["contraindication"],
            }
        )

    egfr_obs = list(
        db.scalars(
            select(ClinicalObservationRow)
            .where(
                ClinicalObservationRow.patient_id == patient_id,
                ClinicalObservationRow.observation_type == "egfr",
                ClinicalObservationRow.value_numeric.is_not(None),
            )
            .order_by(ClinicalObservationRow.observed_at.asc())
        ).all()
    )

    return {
        "patient_id": patient_id,
        "assessment_points": points,
        "egfr_series": [
            {
                "observed_at": _iso(o.observed_at),
                "value": o.value_numeric,
                "unit": o.unit,
            }
            for o in egfr_obs
        ],
    }
