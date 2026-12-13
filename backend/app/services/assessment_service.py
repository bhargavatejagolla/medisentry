from __future__ import annotations

import json
from datetime import UTC, date, datetime
from functools import lru_cache
from pathlib import Path
from typing import Any, cast
from uuid import UUID

from sqlalchemy import func, or_, select, text, update
from sqlalchemy.engine import CursorResult
from sqlalchemy.orm import Session, selectinload

from ..authorization.permissions import AuthorizationContext
from ..clinical.engine import run_clinical_orchestration
from ..clinical.evidence import compute_evidence_freshness
from ..db.models import (
    AlertAssignmentRow,
    AlertReviewRow,
    AlertRow,
    AssessmentMedicationSnapshotRow,
    AssessmentRow,
    AuditEventRow,
    ClinicalEvidenceRegistryRow,
    ClinicalEvidenceRow,
    ClinicalObservationRow,
    ClinicalRuleRow,
    MedicationReconciliationSessionRow,
    OrganizationMembershipRow,
    PatientAccessRow,
    PatientAllergyRow,
    PatientCareTeamRow,
    PatientConditionRow,
    PatientEncounterRow,
    PatientIdentifierRow,
    PatientMedicationRow,
    PatientRow,
    ProfileRow,
    PermissionRow,
    RolePermissionRow,
    RoleRow,
)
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
        "display_name": row.display_name,
        "preferred_name": row.preferred_name,
        "date_of_birth": row.date_of_birth.isoformat() if row.date_of_birth else None,
        "status": "archived" if row.archived_at else "active",
        "archived_at": row.archived_at.isoformat() if row.archived_at else None,
        "organization_id": row.organization_id,
        "created_by": row.created_by,
        "age": row.age,
        "weight_kg": row.weight_kg,
        "egfr": row.egfr,
        "pregnant": row.pregnant,
        "pregnancy_status": row.pregnancy_status,
        "diagnoses": json.loads(row.diagnoses_json),
        "identifiers": [
            {"id": item.id, "type": item.identifier_type, "value": item.identifier_value}
            for item in row.identifiers
        ],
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
        "version": getattr(row, "version", 1),
        "assigned_to_user_id": getattr(row, "assigned_to_user_id", None),
        "evidence_records": [
            {
                "id": ev.id,
                "evidence_type": ev.evidence_type,
                "source_name": ev.source_name,
                "source_version": ev.source_version,
                "locator": ev.locator,
                "summary_text": ev.summary_text,
            }
            for ev in getattr(row, "evidence_records", [])
        ],
    }


def _serialize_assessment(row: AssessmentRow) -> dict[str, Any]:
    sorted_alerts = sorted(row.alerts, key=lambda a: a.score, reverse=True)
    summary_obj = json.loads(row.summary_json)
    return {
        "id": row.id,
        "patient_id": row.patient_id,
        "reference_version": row.reference_version,
        "summary": summary_obj,
        "clinical_context": summary_obj.get("clinical_context"),
        "assessment_completeness": summary_obj.get("assessment_completeness", "complete"),
        "incomplete_reasons": summary_obj.get("incomplete_reasons", []),
        "failed_evaluators": summary_obj.get("failed_evaluators", []),
        "unresolved_medications": json.loads(row.unresolved_json),
        "polypharmacy_review": (
            json.loads(row.polypharmacy_json) if row.polypharmacy_json else None
        ),
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "alerts": [_serialize_alert(a) for a in sorted_alerts],
        "disclaimer": row.disclaimer,
        "no_issue_statement": row.no_issue_statement,
    }


def _patient_age(dob: date | None) -> int | None:
    if dob is None:
        return None
    today = datetime.now(UTC).date()
    return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))


def create_patient(
    db: Session, payload: dict[str, Any], context: AuthorizationContext | None = None
) -> dict[str, Any]:
    from fastapi import HTTPException

    if context is None:
        organization_id = None
        actor_id = None
    else:
        from ..authorization.permissions import bind_rls_context
        bind_rls_context(db, context, "patient.create")
        organization_id = str(context.organization_id)
        actor_id = str(context.user_id)

    display_name = str(payload.get("display_name") or "").strip()
    if context is not None and not display_name:
        raise HTTPException(status_code=422, detail="Patient display name is required")
    if len(display_name) > 255:
        raise HTTPException(status_code=422, detail="Patient display name is too long")

    dob = payload.get("date_of_birth")
    if isinstance(dob, str):
        dob = date.fromisoformat(dob)
    if dob and dob > datetime.now(UTC).date():
        raise HTTPException(status_code=422, detail="Date of birth cannot be in the future")

    # Exact normalized name + date of birth is a conservative duplicate signal.
    # It never silently merges records; the clinician must review the possible match.
    if organization_id and display_name and dob and not payload.get("allow_possible_duplicate", False):
        if db.bind is not None and db.bind.dialect.name == "postgresql":
            duplicate_exists = bool(db.execute(
                text("SELECT public.medisentry_has_possible_patient_duplicate(:name, :dob)"),
                {"name": display_name, "dob": dob},
            ).scalar())
        else:
            duplicate_exists = db.scalar(
                select(PatientRow.id).where(
                    PatientRow.organization_id == organization_id,
                    PatientRow.archived_at.is_(None),
                    func.lower(PatientRow.display_name) == display_name.casefold(),
                    PatientRow.date_of_birth == dob,
                ).limit(1)
            ) is not None
        if duplicate_exists:
            raise HTTPException(
                status_code=409,
                detail={"code": "possible_duplicate", "message": "A patient with the same name and date of birth may already exist in this organization. Review the match through authorized access before creating another record.", "possible_match": True},
            )

    patient_row = PatientRow(
        display_name=display_name or None,
        preferred_name=(str(payload.get("preferred_name")).strip() or None) if payload.get("preferred_name") else None,
        date_of_birth=dob,
        age=_patient_age(dob) if dob else payload.get("age"),
        weight_kg=payload.get("weight_kg"),
        egfr=payload.get("egfr"),
        pregnant=bool(payload.get("pregnant", False)) or payload.get("pregnancy_status") == "pregnant",
        pregnancy_status=payload.get("pregnancy_status", "pregnant" if payload.get("pregnant") else "unknown"),
        diagnoses_json=json.dumps(payload.get("diagnoses", [])),
        organization_id=organization_id,
        created_by=actor_id,
    )
    db.add(patient_row)
    db.flush()

    if context is not None:
        db.add(PatientAccessRow(
            organization_id=organization_id, patient_id=patient_row.id,
            user_id=actor_id, granted_by=actor_id, access_level="care_lead",
        ))
        db.add(PatientCareTeamRow(
            organization_id=organization_id, patient_id=patient_row.id,
            user_id=actor_id, role_label="clinician", active=True,
        ))
        db.flush()

    # The explicit patient grant is flushed first so PostgreSQL RLS can
    # authorize every child clinical insert in this same transaction.
    if organization_id is not None:
        for diagnosis in payload.get("diagnoses", []):
            name = str(diagnosis).strip()
            if name:
                db.add(PatientConditionRow(
                    organization_id=organization_id, patient_id=patient_row.id,
                    condition_name=name, clinical_status="active",
                    verification_status="unconfirmed", source="clinician",
                    recorded_by=actor_id,
                ))

    for item in payload.get("identifiers", []):
        identifier_type = str(item.get("type", "local")).strip().lower()
        identifier_value = str(item.get("value", "")).strip().upper()
        if not identifier_type or len(identifier_type) > 64:
            raise HTTPException(status_code=422, detail="Patient identifier type is invalid")
        if not identifier_value:
            raise HTTPException(status_code=422, detail="Patient identifier cannot be empty")
        if organization_id:
            existing = db.scalar(select(PatientIdentifierRow.id).where(
                PatientIdentifierRow.organization_id == organization_id,
                PatientIdentifierRow.identifier_type == identifier_type,
                PatientIdentifierRow.identifier_value == identifier_value,
            ))
            if existing:
                raise HTTPException(status_code=409, detail="This identifier is already assigned within the organization")
        db.add(PatientIdentifierRow(
            organization_id=organization_id or str(payload.get("organization_id") or ""),
            patient_id=patient_row.id,
            identifier_type=identifier_type,
            identifier_value=identifier_value,
        ))

    ref = get_reference()
    resolver = MedicationResolver(ref)
    for idx, med_data in enumerate(payload.get("medications", [])):
        med_input = PatientMedicationInput(**med_data)
        resolved = resolver.resolve(med_input, idx)
        db.add(PatientMedicationRow(
            patient_id=patient_row.id,
            original_name=med_input.original_name,
            strength=med_input.strength,
            dose=med_input.dose,
            route=med_input.route,
            frequency=med_input.frequency,
            status=med_input.status.value,
            source=med_input.source.value,
            verified=med_input.verified,
            medication_kind="prescribed" if med_input.source.value == "clinician" else "reported",
            start_date=med_input.start_date,
            end_date=med_input.end_date,
            effective_at=datetime.now(UTC),
            recorded_by=str(context.user_id) if context is not None else None,
            verification_status="verified" if med_input.verified else "unconfirmed",
            resolved_med_id=resolved.med_id,
            resolution_confidence=resolved.confidence,
            resolution_method=resolved.method,
            resolution_status="ambiguous" if resolved.ambiguity else ("confirmed" if resolved.med_id else "unmatched"),
            resolution_ambiguity=resolved.ambiguity,
        ))

    if context is not None:
        from ..audit.service import record_event
        record_event(
            db, action="create", target_type="patient", target_id=patient_row.id,
            actor_id=actor_id, organization_id=organization_id, patient_id=patient_row.id,
            details={"identity_fields": ["display_name", "date_of_birth"], "identifier_count": len(payload.get("identifiers", []))},
        )
    db.commit()
    db.refresh(patient_row)
    if context is not None:
        from ..authorization.permissions import bind_rls_context
        bind_rls_context(db, context, "patient.read")
    return get_patient(db, patient_row.id, context) or {}


def update_patient(
    db: Session, patient_id: str, payload: dict[str, Any], context: AuthorizationContext
) -> dict[str, Any] | None:
    from fastapi import HTTPException
    from ..authorization.patient_access import require_patient_access
    from ..authorization.permissions import bind_rls_context
    bind_rls_context(db, context, "patient.update")
    row = require_patient_access(db, context, patient_id, "write")
    if row.archived_at is not None:
        raise HTTPException(status_code=409, detail="Archived patient records cannot be edited; restore the record first")
    if payload.get("allergy_status") == "no_known_allergies":
        active_allergy = db.scalar(select(PatientAllergyRow.id).where(
            PatientAllergyRow.patient_id == patient_id,
            PatientAllergyRow.clinical_status == "active",
            PatientAllergyRow.verification_status != "refuted",
        ).limit(1))
        if active_allergy is not None:
            raise HTTPException(status_code=409, detail="Resolve or refute active allergy records before marking no known allergies")
    if "display_name" in payload:
        name = str(payload["display_name"] or "").strip()
        if not name:
            raise HTTPException(status_code=422, detail="Patient display name cannot be empty")
        row.display_name = name
    if "preferred_name" in payload:
        row.preferred_name = str(payload["preferred_name"] or "").strip() or None
    if "date_of_birth" in payload:
        dob = payload["date_of_birth"]
        if isinstance(dob, str):
            dob = date.fromisoformat(dob) if dob else None
        if dob and dob > datetime.now(UTC).date():
            raise HTTPException(status_code=422, detail="Date of birth cannot be in the future")
        row.date_of_birth = dob
        # Age is derived from DOB when available; clearing DOB must not leave a
        # stale derived age that could be mistaken for current demographic data.
        row.age = _patient_age(dob) if dob else None
    for field in ("age", "weight_kg", "egfr", "pregnant", "pregnancy_status", "allergy_status"):
        if field in payload and not (field == "age" and "date_of_birth" in payload and row.date_of_birth):
            setattr(row, field, payload[field])
    if payload.get("pregnancy_status") == "pregnant":
        row.pregnant = True
    elif payload.get("pregnancy_status") in {"not_pregnant", "not_applicable"}:
        row.pregnant = False
    from ..audit.service import record_event
    record_event(db, action="update", target_type="patient", target_id=row.id,
        actor_id=str(context.user_id), organization_id=str(context.organization_id),
        patient_id=row.id, details={"updated_fields": sorted(payload.keys())})
    db.commit()
    bind_rls_context(db, context, "patient.read")
    return get_patient(db, row.id, context)


def archive_patient(db: Session, patient_id: str, context: AuthorizationContext, reason: str | None = None) -> dict[str, Any] | None:
    from fastapi import HTTPException
    from ..authorization.patient_access import require_patient_access
    from ..authorization.permissions import bind_rls_context
    bind_rls_context(db, context, "patient.update")
    row = require_patient_access(db, context, patient_id, "manage")
    if row.archived_at is None:
        row.archived_at = datetime.now(UTC)
        from ..audit.service import record_event
        record_event(db, action="archive", target_type="patient", target_id=row.id,
            actor_id=str(context.user_id), organization_id=str(context.organization_id),
            patient_id=row.id, details={"reason": reason})
        db.commit()
    bind_rls_context(db, context, "patient.read")
    return get_patient(db, row.id, context, include_archived=True)


def restore_patient(db: Session, patient_id: str, context: AuthorizationContext) -> dict[str, Any] | None:
    from ..authorization.patient_access import require_patient_access
    from ..authorization.permissions import bind_rls_context
    bind_rls_context(db, context, "patient.update")
    row = require_patient_access(db, context, patient_id, "manage")
    if row.archived_at is not None:
        row.archived_at = None
        from ..audit.service import record_event
        record_event(db, action="restore", target_type="patient", target_id=row.id,
            actor_id=str(context.user_id), organization_id=str(context.organization_id), patient_id=row.id)
        db.commit()
    bind_rls_context(db, context, "patient.read")
    return get_patient(db, row.id, context)


def get_patient_profile(db: Session, patient_id: str, context: AuthorizationContext) -> dict[str, Any] | None:
    from ..authorization.patient_access import patient_access_exists
    from ..authorization.permissions import bind_rls_context
    bind_rls_context(db, context, "patient.read")
    stmt = (
        select(PatientRow)
        .where(PatientRow.id == patient_id,
               PatientRow.organization_id == str(context.organization_id),
               patient_access_exists(context, patient_id, "read"))
        .options(
            selectinload(PatientRow.medications),
            selectinload(PatientRow.conditions),
            selectinload(PatientRow.allergies),
            selectinload(PatientRow.observations),
            selectinload(PatientRow.identifiers),
            selectinload(PatientRow.encounters),
            selectinload(PatientRow.assessments).selectinload(AssessmentRow.alerts),
        )
    )
    row = db.scalar(stmt)
    if row is None:
        return None
    active_meds = [m for m in row.medications if m.status == "active"]
    active_allergies = [a for a in row.allergies if a.clinical_status == "active"]
    active_conditions = [c for c in row.conditions if c.clinical_status == "active"]
    recent_assessments = sorted(row.assessments, key=lambda a: a.created_at or datetime.min.replace(tzinfo=UTC), reverse=True)[:5]
    recent_activity = [{"type": "patient_registered", "id": row.id, "occurred_at": row.created_at.isoformat() if row.created_at else None, "label": "Patient record registered"}]
    for encounter in sorted(row.encounters, key=lambda e: e.started_at, reverse=True)[:5]:
        recent_activity.append({"type": "encounter", "id": encounter.id, "occurred_at": encounter.started_at.isoformat(), "label": encounter.encounter_type})
    for assessment in recent_assessments[:5]:
        recent_activity.append({"type": "assessment", "id": assessment.id, "occurred_at": assessment.created_at.isoformat() if assessment.created_at else None, "label": "Medication safety assessment"})
    recent_activity.sort(key=lambda x: x["occurred_at"] or "", reverse=True)
    data = _serialize_patient(row)
    data.update({
        "clinical_summary": {
            "active_medications": len(active_meds),
            "discontinued_medications": sum(1 for m in row.medications if m.status == "discontinued"),
            "active_allergies": len(active_allergies),
            "active_diagnoses": len(active_conditions),
            "encounters": len(row.encounters),
            "assessments": len(row.assessments),
            "open_alerts": sum(1 for a in row.assessments for alert in a.alerts if alert.review_status == "open"),
            "allergy_status": row.allergy_status,
        },
        "clinical_context": {
            "conditions": [{"id": c.id, "name": c.condition_name, "status": c.clinical_status, "verification_status": c.verification_status, "recorded_at": c.recorded_at.isoformat() if c.recorded_at else None} for c in sorted(row.conditions, key=lambda x: x.recorded_at or datetime.min.replace(tzinfo=UTC), reverse=True)],
            "allergies": [{"id": a.id, "substance": a.substance, "reaction": a.reaction, "severity": a.severity, "status": a.clinical_status, "verification_status": a.verification_status} for a in active_allergies],
            "observations": [{"id": o.id, "type": o.observation_type, "value_numeric": o.value_numeric, "value_text": o.value_text, "unit": o.unit, "observed_at": o.observed_at.isoformat()} for o in sorted(row.observations, key=lambda x: x.observed_at, reverse=True)[:10]],
        },
        "assessment_history": [{"id": a.id, "created_at": a.created_at.isoformat() if a.created_at else None, "summary": json.loads(a.summary_json), "reference_version": a.reference_version} for a in recent_assessments],
        "recent_activity": recent_activity[:10],
    })
    return data

def list_patients(
    db: Session,
    context: AuthorizationContext | None = None,
    *,
    q: str | None = None,
    record_status: str = "active",
    limit: int = 50,
    offset: int = 0,
) -> list[dict[str, Any]]:
    stmt = (
        select(PatientRow)
        .options(selectinload(PatientRow.medications), selectinload(PatientRow.identifiers))
        .order_by(PatientRow.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    if record_status == "active":
        stmt = stmt.where(PatientRow.archived_at.is_(None))
    elif record_status == "archived":
        stmt = stmt.where(PatientRow.archived_at.is_not(None))
    if context is not None:
        from ..authorization.patient_access import patient_access_exists
        from ..authorization.permissions import bind_rls_context
        bind_rls_context(db, context, "patient.read")
        stmt = stmt.where(PatientRow.organization_id == str(context.organization_id))
        stmt = stmt.where(patient_access_exists(context, PatientRow.id, "read"))
    if q and q.strip():
        term = f"%{q.strip().casefold()}%"
        identifier_match = select(PatientIdentifierRow.id).where(
            PatientIdentifierRow.patient_id == PatientRow.id,
            func.lower(PatientIdentifierRow.identifier_value).like(term),
        ).exists()
        stmt = stmt.where(or_(
            func.lower(PatientRow.display_name).like(term),
            func.lower(PatientRow.preferred_name).like(term),
            PatientRow.id.like(f"{q.strip()}%"),
            identifier_match,
        ))
    rows = db.scalars(stmt).all()
    return [_serialize_patient(r) for r in rows]


def get_patient(db: Session, patient_id: str, context: AuthorizationContext | None = None, include_archived: bool = False) -> dict[str, Any] | None:
    stmt = (
        select(PatientRow)
        .where(PatientRow.id == patient_id)
        .options(selectinload(PatientRow.medications), selectinload(PatientRow.identifiers))
    )
    if not include_archived:
        stmt = stmt.where(PatientRow.archived_at.is_(None))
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
        .where(PatientRow.id == patient_id, PatientRow.archived_at.is_(None))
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

    # Phase 5.1-5.9: Unified deterministic clinical orchestration (context, DDI, duplicates, renal, contraindications, polypharmacy, prioritization)
    orch = run_clinical_orchestration(db, patient_row)
    clinical_ctx = orch.context
    expanded = orch.expanded_medications
    gov_findings = orch.interaction_findings
    existing_by_type_rule_pair = {
        (a.issue_type.value, a.rule_id, frozenset(n.lower() for n in a.med_names))
        for a in result.alerts
    }
    med_rows_by_id = {str(m.id): m for m in patient_row.medications if m.id}
    for exp in expanded:
        src_med = med_rows_by_id.get(exp.patient_medication_id or "")
        db.add(
            AssessmentMedicationSnapshotRow(
                assessment_id=assessment_row.id,
                patient_medication_id=exp.patient_medication_id,
                original_name=exp.original_name,
                resolved_med_id=exp.product_id or exp.concept_id or (src_med.resolved_med_id if src_med else None),
                match_confidence=exp.identity_confidence,
                status=exp.status,
                snapshot_json=json.dumps(
                    {
                        "patient_medication_id": exp.patient_medication_id,
                        "original_name": exp.original_name,
                        "normalized_name": src_med.normalized_name if src_med else None,
                        "ingredients": list(exp.ingredients),
                        "concept_id": exp.concept_id,
                        "product_id": exp.product_id,
                        "resolved_med_id": exp.product_id or exp.concept_id or (src_med.resolved_med_id if src_med else None),
                        "resolution_method": exp.resolution_method,
                        "resolution_confidence": exp.identity_confidence,
                        "is_ambiguous": exp.is_ambiguous,
                        "strength": src_med.strength if src_med else None,
                        "dose": src_med.dose if src_med else None,
                        "frequency": src_med.frequency if src_med else None,
                        "route": src_med.route if src_med else None,
                        "source": src_med.source if src_med else None,
                        "verification_status": src_med.verification_status if src_med else None,
                        "medication_kind": src_med.medication_kind if src_med else None,
                        "status": exp.status,
                        "start_date": src_med.start_date.isoformat() if (src_med and src_med.start_date) else None,
                        "end_date": src_med.end_date.isoformat() if (src_med and src_med.end_date) else None,
                        "discontinued_at": src_med.discontinued_at.isoformat() if (src_med and src_med.discontinued_at) else None,
                        "discontinuation_reason": src_med.discontinuation_reason if src_med else None,
                    }
                ),
            )
        )

    for uf in orch.unified_findings:
        pair_key = frozenset(n.lower() for n in uf.involved_medication_names)
        dedup_key = (uf.issue_type, uf.rule_code, pair_key)
        if dedup_key in existing_by_type_rule_pair:
            continue
        existing_by_type_rule_pair.add(dedup_key)

        dims_dict = (
            {
                "priority_tier": uf.dimensions.priority_tier,
                "urgency": uf.dimensions.urgency,
                "patient_applicability": uf.dimensions.patient_applicability,
                "context_completeness": uf.dimensions.context_completeness,
                "evidence_quality": uf.dimensions.evidence_quality,
                "policy_rationale": uf.dimensions.policy_rationale,
            }
            if uf.dimensions is not None
            else {}
        )
        score = uf.dimensions.priority_score if uf.dimensions is not None else (
            90.0 if uf.severity == "high" else (60.0 if uf.severity == "moderate" else 25.0)
        )
        reasoning_payload = {
            "summary": uf.explanation,
            **uf.metadata,
            **({"priority_dimensions": dims_dict} if dims_dict else {}),
        }
        alert_row = AlertRow(
            assessment_id=assessment_row.id,
            issue_type=uf.issue_type,
            severity=uf.severity,
            rule_id=uf.rule_code,
            reference_version=uf.rule_version,
            med_ids_json=json.dumps(list(uf.involved_medication_ids)),
            med_names_json=json.dumps(list(uf.involved_medication_names)),
            match_confidences_json=json.dumps([uf.identity_confidence]),
            uncertainty=uf.uncertainty,
            patient_context_json=json.dumps(
                {
                    "age": clinical_ctx.demographics.age,
                    "egfr": clinical_ctx.demographics.egfr,
                    "pregnancy_status": clinical_ctx.demographics.pregnancy_status,
                    "allergy_status": clinical_ctx.allergy_status,
                }
            ),
            suggested_action=uf.suggested_action,
            limitations=uf.limitations,
            score=score,
            title=uf.title,
            reasoning_json=json.dumps(reasoning_payload),
        )
        db.add(alert_row)
        db.flush()
        if uf.evidence_records:
            for ev in uf.evidence_records:
                db.add(
                    ClinicalEvidenceRow(
                        assessment_id=assessment_row.id,
                        alert_id=alert_row.id,
                        evidence_type="governed_clinical_evidence",
                        source_name=ev.source_name,
                        source_version=ev.source_version,
                        locator=ev.locator,
                        summary_text=ev.summary_text,
                        payload_json=json.dumps(
                            {
                                "evidence_id": ev.evidence_id,
                                "evidence_code": ev.evidence_code,
                                "evidence_quality": ev.evidence_quality,
                                "review_status": ev.review_status,
                                "rule_id": uf.rule_code,
                                "rule_version": uf.rule_version,
                                "limitations": ev.limitations,
                            }
                        ),
                    )
                )
        else:
            db.add(
                ClinicalEvidenceRow(
                    assessment_id=assessment_row.id,
                    alert_id=alert_row.id,
                    evidence_type="engine_generated_explanation",
                    source_name=f"MediSentry {uf.domain.replace('_', ' ').title()} Engine (Internal Rule Explanation)",
                    source_version=uf.rule_version,
                    locator=uf.rule_code,
                    summary_text=uf.explanation,
                    payload_json=json.dumps({"internal_explanation_only": True, **uf.metadata}),
                )
            )

    db.flush()
    persisted_alerts = list(db.scalars(select(AlertRow).where(AlertRow.assessment_id == assessment_row.id)).all())
    s_dict = json.loads(assessment_row.summary_json)
    s_dict["total_alerts"] = len(persisted_alerts)
    s_dict["high"] = sum(1 for a in persisted_alerts if a.severity == "high")
    s_dict["moderate"] = sum(1 for a in persisted_alerts if a.severity == "moderate")
    s_dict["low"] = sum(1 for a in persisted_alerts if a.severity == "low")
    s_dict["review_recommended"] = sum(1 for a in persisted_alerts if a.uncertainty)
    s_dict["polypharmacy_intelligence"] = {
        "active_medication_count": orch.polypharmacy_report.active_medication_count,
        "therapeutic_class_count": orch.polypharmacy_report.therapeutic_class_count,
        "is_polypharmacy": orch.polypharmacy_report.is_polypharmacy,
        "is_hyper_polypharmacy": orch.polypharmacy_report.is_hyper_polypharmacy,
        "age_at_risk": orch.polypharmacy_report.age_at_risk,
        "monitoring_requirements": [
            {
                "monitoring_focus": m.monitoring_focus,
                "medications": list(m.medications),
                "guidance": m.guidance,
            }
            for m in orch.polypharmacy_report.monitoring_requirements
        ],
        "reasoning_chain": list(orch.polypharmacy_report.reasoning_chain),
        "disclaimer": orch.polypharmacy_report.disclaimer,
    }
    s_dict["rule_traces_count"] = len(orch.traces)
    s_dict["assessment_completeness"] = "partial_incomplete" if orch.is_incomplete else "complete"
    s_dict["incomplete_reasons"] = list(orch.incomplete_reasons)
    s_dict["failed_evaluators"] = [
        {"rule_code": t.rule_code, "domain": t.domain, "error": t.error_message}
        for t in orch.traces
        if t.outcome == "failed"
    ]
    if orch.is_incomplete:
        assessment_row.no_issue_statement = (
            "Assessment incomplete due to partial evaluator failure; cannot establish absence of medication safety risks."
        )
    s_dict["rule_manifest"] = {t.rule_code: t.rule_version for t in orch.traces}
    s_dict["rule_versions"] = sorted({t.rule_version for t in orch.traces})
    evidence_manifest: list[dict[str, Any]] = []
    seen_ev_pairs: set[tuple[str, str]] = set()
    for uf in orch.unified_findings:
        for ev in uf.evidence_records:
            ev_key = (uf.rule_code, ev.evidence_id)
            if ev_key in seen_ev_pairs:
                continue
            seen_ev_pairs.add(ev_key)
            evidence_manifest.append(
                {
                    "evidence_id": ev.evidence_id,
                    "evidence_code": ev.evidence_code,
                    "source_id": ev.source_id,
                    "source_name": ev.source_name,
                    "source_version": ev.source_version,
                    "locator": ev.locator,
                    "review_status": ev.review_status,
                    "evidence_quality": ev.evidence_quality,
                    "rule_id": uf.rule_code,
                    "rule_version": uf.rule_version,
                    "limitations": ev.limitations,
                }
            )
    s_dict["evidence_manifest"] = evidence_manifest
    s_dict["evidence_versions"] = sorted(
        {
            f"{m['source_name']}@{m['source_version'] or 'unversioned'}"
            for m in evidence_manifest
        }
    )
    s_dict["clinical_context"] = {
        "demographics": {
            "age": clinical_ctx.demographics.age,
            "weight_kg": clinical_ctx.demographics.weight_kg,
            "egfr": clinical_ctx.demographics.egfr,
            "pregnant": clinical_ctx.demographics.pregnant,
            "pregnancy_status": clinical_ctx.demographics.pregnancy_status,
        },
        "allergy_status": clinical_ctx.allergy_status,
        "allergies": [
            {
                "substance": al.substance,
                "reaction": al.reaction,
                "severity": al.severity,
                "clinical_status": al.clinical_status,
                "verification_status": al.verification_status,
            }
            for al in (*clinical_ctx.active_allergies, *clinical_ctx.inactive_or_unconfirmed_allergies)
        ],
        "active_diagnoses": [d.condition_name for d in clinical_ctx.active_diagnoses],
        "conditions": [
            {
                "condition_name": d.condition_name,
                "clinical_status": d.clinical_status,
                "verification_status": d.verification_status,
            }
            for d in (*clinical_ctx.active_diagnoses, *clinical_ctx.inactive_or_resolved_diagnoses)
        ],
        "observations": [
            {
                "observation_type": o.observation_type,
                "value_numeric": o.value_numeric,
                "unit": o.unit,
                "observed_at": o.observed_at,
                "is_stale": o.is_stale,
            }
            for o in clinical_ctx.observations
        ],
        "data_quality": {
            "missing_context": list(clinical_ctx.data_quality.missing_context),
            "stale_observations": list(clinical_ctx.data_quality.stale_observations),
            "contradictory_information": list(clinical_ctx.data_quality.contradictory_information),
        },
        "context_built_at": clinical_ctx.context_built_at,
    }
    assessment_row.summary_json = json.dumps(s_dict)

    db.commit()
    if context is not None:
        from ..authorization.permissions import bind_rls_context
        bind_rls_context(db, context, "assessment.run")
    return get_assessment(db, assessment_row.id, context)


def get_assessment(db: Session, assessment_id: str, context: AuthorizationContext | None = None) -> dict[str, Any] | None:
    stmt = (
        select(AssessmentRow)
        .where(AssessmentRow.id == assessment_id)
        .options(selectinload(AssessmentRow.alerts).selectinload(AlertRow.evidence_records))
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


class ReviewConflictError(ValueError):
    """Raised when an alert review collides with a concurrent update."""


_ACTION_STATUS = {
    "acknowledge": "acknowledged",
    "investigate": "under_investigation",
    "escalate": "escalated",
    "dismiss": "dismissed",
    "resolve": "resolved",
    "reopen": "open",
}

_ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "open": {"acknowledge", "investigate", "escalate", "dismiss", "resolve"},
    "under_investigation": {"acknowledge", "escalate", "dismiss", "resolve", "reopen"},
    "acknowledged": {"investigate", "escalate", "resolve", "dismiss", "reopen"},
    "escalated": {"investigate", "acknowledge", "resolve", "dismiss", "reopen"},
    "resolved": {"reopen"},
    "dismissed": {"reopen"},
}


def review_alert(
    db: Session,
    alert_id: str,
    action: str,
    reason: str | None = None,
    context: AuthorizationContext | None = None,
    *,
    note: str | None = None,
    expected_version: int | None = None,
) -> dict[str, Any] | None:
    stmt = select(AlertRow).where(AlertRow.id == alert_id)
    if context is not None:
        from ..authorization.patient_access import patient_access_exists
        stmt = stmt.join(AssessmentRow, AssessmentRow.id == AlertRow.assessment_id).join(
            PatientRow, PatientRow.id == AssessmentRow.patient_id
        ).where(
            PatientRow.organization_id == str(context.organization_id),
            patient_access_exists(context, PatientRow.id, "write"),
        )
    row = db.scalar(stmt)
    if row is None:
        return None
    status = _ACTION_STATUS.get(action)
    if status is None:
        raise ValueError(f"Unsupported review action: {action}")
    prev_status = row.review_status
    allowed = _ALLOWED_TRANSITIONS.get(prev_status, set())
    if action not in allowed:
        raise ValueError(
            f"Invalid review transition: cannot '{action}' an alert in state '{prev_status}'."
        )
    if action == "dismiss" and not (reason and reason.strip()):
        raise ValueError("Reason is required when dismissing an alert.")

    current_version = getattr(row, "version", 1)
    if expected_version is not None and current_version != expected_version:
        raise ReviewConflictError(
            f"Alert was modified concurrently (expected version {expected_version}, current {current_version})."
        )

    clean_reason = reason.strip() if reason and reason.strip() else None
    clean_note = note.strip() if note and note.strip() else None
    now = datetime.now(UTC)

    res = db.execute(
        update(AlertRow)
        .where(AlertRow.id == row.id, AlertRow.version == current_version)
        .values(
            review_status=status,
            review_reason=clean_reason or clean_note,
            reviewed_by=str(context.user_id) if context is not None else None,
            reviewed_at=now,
            closed_at=now if status in ("resolved", "dismissed") else None,
            version=current_version + 1,
        )
    )
    if cast(CursorResult[Any], res).rowcount == 0:
        raise ReviewConflictError("Alert was modified concurrently by another reviewer.")

    reviewer_role = ",".join(sorted(context.role_keys)) if (context is not None and context.role_keys) else None
    if context is not None:
        db.add(AlertReviewRow(
            alert_id=row.id,
            reviewer_id=str(context.user_id),
            decision=action,
            previous_status=prev_status,
            new_status=status,
            reason=clean_reason,
            note=clean_note,
            reviewer_role=reviewer_role,
            occurred_at=now,
        ))
        db.add(AuditEventRow(
            organization_id=str(context.organization_id),
            patient_id=db.scalar(select(AssessmentRow.patient_id).where(AssessmentRow.id == row.assessment_id)),
            actor_user_id=str(context.user_id),
            action="review",
            target_type="alert",
            target_id=row.id,
            details_json=json.dumps(
                {
                    "action": action,
                    "previous_status": prev_status,
                    "new_status": status,
                    "reason": clean_reason,
                    "note": clean_note,
                    "reviewer_role": reviewer_role,
                    "assessment_id": row.assessment_id,
                    "rule_id": row.rule_id,
                    "reference_version": row.reference_version,
                    "version": current_version + 1,
                }
            ),
        ))
    db.commit()
    if context is not None:
        from ..authorization.permissions import bind_rls_context
        bind_rls_context(db, context, "alert.review")
    db.refresh(row)

    return {
        "id": row.id,
        "previous_status": prev_status,
        "review_status": row.review_status,
        "review_reason": row.review_reason,
        "version": row.version,
        "reviewed_at": row.reviewed_at.isoformat() if row.reviewed_at else None,
    }


def _profile_name_map(db: Session, user_ids: set[str]) -> dict[str, str]:
    clean_ids = {uid for uid in user_ids if uid}
    if not clean_ids:
        return {}
    rows = db.scalars(select(ProfileRow).where(ProfileRow.id.in_(clean_ids))).all()
    return {r.id: (r.display_name or r.email or r.id) for r in rows}


def list_assignable_members(
    db: Session,
    context: AuthorizationContext,
) -> list[dict[str, Any]]:
    """Return active organization members eligible to be assigned safety alerts."""
    rows = db.execute(
        select(
            ProfileRow.id,
            ProfileRow.display_name,
            ProfileRow.email,
            RoleRow.name,
        )
        .join(OrganizationMembershipRow, OrganizationMembershipRow.user_id == ProfileRow.id)
        .join(RoleRow, RoleRow.id == OrganizationMembershipRow.role_id)
        .join(RolePermissionRow, RolePermissionRow.role_id == RoleRow.id)
        .join(PermissionRow, PermissionRow.id == RolePermissionRow.permission_id)
        .where(
            OrganizationMembershipRow.organization_id == str(context.organization_id),
            OrganizationMembershipRow.status == "active",
            ProfileRow.status == "active",
            PermissionRow.code == "alert.review",
        )
        .order_by(ProfileRow.display_name.asc(), ProfileRow.email.asc())
    ).all()
    return [
        {
            "user_id": r[0],
            "display_name": r[1] or r[2] or r[0],
            "email": r[2],
            "role": r[3],
        }
        for r in rows
    ]


def assign_alert(
    db: Session,
    alert_id: str,
    assigned_to_user_id: str | None,
    reason: str | None,
    context: AuthorizationContext,
    *,
    expected_version: int | None = None,
) -> dict[str, Any] | None:
    """Assign or reassign an alert to an active organization member with append-only history."""
    from ..authorization.patient_access import patient_access_exists

    stmt = (
        select(AlertRow)
        .join(AssessmentRow, AssessmentRow.id == AlertRow.assessment_id)
        .join(PatientRow, PatientRow.id == AssessmentRow.patient_id)
        .where(
            AlertRow.id == alert_id,
            PatientRow.organization_id == str(context.organization_id),
            patient_access_exists(context, PatientRow.id, "write"),
        )
    )
    row = db.scalar(stmt)
    if row is None:
        return None

    target_user_id = str(assigned_to_user_id).strip() if assigned_to_user_id else None
    if target_user_id:
        member = db.scalar(
            select(OrganizationMembershipRow.id).where(
                OrganizationMembershipRow.user_id == target_user_id,
                OrganizationMembershipRow.organization_id == str(context.organization_id),
                OrganizationMembershipRow.status == "active",
            )
        )
        if member is None:
            raise ValueError("Target assignee is not an active member of this organization.")

    current_version = getattr(row, "version", 1)
    if expected_version is not None and current_version != expected_version:
        raise ReviewConflictError(
            f"Alert was modified concurrently (expected version {expected_version}, current {current_version})."
        )

    previous_assignee_id = getattr(row, "assigned_to_user_id", None)
    clean_reason = reason.strip() if reason and reason.strip() else None
    now = datetime.now(UTC)

    res = db.execute(
        update(AlertRow)
        .where(AlertRow.id == row.id, AlertRow.version == current_version)
        .values(
            assigned_to_user_id=target_user_id,
            version=current_version + 1,
        )
    )
    if cast(CursorResult[Any], res).rowcount == 0:
        raise ReviewConflictError("Alert was modified concurrently by another clinician.")

    db.add(
        AlertAssignmentRow(
            alert_id=row.id,
            assigned_to_user_id=target_user_id,
            assigned_by_user_id=str(context.user_id),
            previous_assignee_id=previous_assignee_id,
            reason=clean_reason,
            assigned_at=now,
        )
    )
    patient_id = db.scalar(
        select(AssessmentRow.patient_id).where(AssessmentRow.id == row.assessment_id)
    )
    db.add(
        AuditEventRow(
            organization_id=str(context.organization_id),
            patient_id=patient_id,
            actor_user_id=str(context.user_id),
            action="assign" if target_user_id else "unassign",
            target_type="alert",
            target_id=row.id,
            details_json=json.dumps(
                {
                    "previous_assignee_id": previous_assignee_id,
                    "assigned_to_user_id": target_user_id,
                    "reason": clean_reason,
                    "assessment_id": row.assessment_id,
                }
            ),
            occurred_at=now,
        )
    )
    db.commit()

    names = _profile_name_map(db, {x for x in (target_user_id, previous_assignee_id) if x})
    return {
        "id": row.id,
        "assigned_to_user_id": target_user_id,
        "assigned_to_name": names.get(target_user_id) if target_user_id else None,
        "previous_assignee_id": previous_assignee_id,
        "version": current_version + 1,
        "assigned_at": now.isoformat(),
    }


def get_alert_timeline(
    db: Session,
    alert_id: str,
    context: AuthorizationContext | None = None,
) -> list[dict[str, Any]] | None:
    """Return combined chronological timeline of reviews, assignments, and audit events for an alert."""
    stmt = select(AlertRow).where(AlertRow.id == alert_id)
    if context is not None:
        from ..authorization.patient_access import patient_access_exists

        stmt = (
            stmt.join(AssessmentRow, AssessmentRow.id == AlertRow.assessment_id)
            .join(PatientRow, PatientRow.id == AssessmentRow.patient_id)
            .where(
                PatientRow.organization_id == str(context.organization_id),
                patient_access_exists(context, PatientRow.id, "read"),
            )
        )
    alert = db.scalar(stmt)
    if alert is None:
        return None

    reviews = list(
        db.scalars(select(AlertReviewRow).where(AlertReviewRow.alert_id == alert_id)).all()
    )
    assignments = list(
        db.scalars(select(AlertAssignmentRow).where(AlertAssignmentRow.alert_id == alert_id)).all()
    )
    audit_stmt = select(AuditEventRow).where(
        AuditEventRow.target_type == "alert",
        AuditEventRow.target_id == alert_id,
    )
    if context is not None:
        audit_stmt = audit_stmt.where(AuditEventRow.organization_id == str(context.organization_id))
    audits = list(db.scalars(audit_stmt).all())

    user_ids: set[str] = set()
    for r in reviews:
        if r.reviewer_id:
            user_ids.add(r.reviewer_id)
    for a in assignments:
        for uid in (a.assigned_to_user_id, a.assigned_by_user_id, a.previous_assignee_id):
            if uid:
                user_ids.add(uid)
    for ev in audits:
        if ev.actor_user_id:
            user_ids.add(ev.actor_user_id)
    names = _profile_name_map(db, user_ids)

    events: list[dict[str, Any]] = []
    for r in reviews:
        events.append(
            {
                "id": f"review:{r.id}",
                "event_type": "review",
                "action": r.decision,
                "actor_id": r.reviewer_id,
                "actor_name": names.get(r.reviewer_id) if r.reviewer_id else None,
                "actor_role": r.reviewer_role,
                "summary": f"{r.decision} ({r.previous_status or '—'} → {r.new_status or '—'})",
                "reason": r.reason,
                "note": r.note,
                "occurred_at": r.occurred_at.isoformat() if r.occurred_at else None,
            }
        )
    for a in assignments:
        target_name = names.get(a.assigned_to_user_id) if a.assigned_to_user_id else "Unassigned"
        events.append(
            {
                "id": f"assignment:{a.id}",
                "event_type": "assignment",
                "action": "assign" if a.assigned_to_user_id else "unassign",
                "actor_id": a.assigned_by_user_id,
                "actor_name": names.get(a.assigned_by_user_id) if a.assigned_by_user_id else None,
                "actor_role": None,
                "summary": f"Assigned to {target_name}",
                "reason": a.reason,
                "note": None,
                "occurred_at": a.assigned_at.isoformat() if a.assigned_at else None,
            }
        )
    for ev in audits:
        if ev.action in ("review", "assign", "unassign"):
            continue
        events.append(
            {
                "id": f"audit:{ev.id}",
                "event_type": "audit",
                "action": ev.action,
                "actor_id": ev.actor_user_id,
                "actor_name": names.get(ev.actor_user_id) if ev.actor_user_id else None,
                "actor_role": None,
                "summary": f"{ev.action} ({ev.outcome})",
                "reason": None,
                "note": None,
                "occurred_at": ev.occurred_at.isoformat() if ev.occurred_at else None,
            }
        )

    events.sort(key=lambda item: item["occurred_at"] or "")
    return events


def get_alert_detail(
    db: Session,
    alert_id: str,
    context: AuthorizationContext | None = None,
) -> dict[str, Any] | None:
    """Return full alert investigation bundle: alert, provenance, rule, evidence freshness, and review history."""
    stmt = (
        select(AlertRow)
        .options(
            selectinload(AlertRow.evidence_records),
            selectinload(AlertRow.reviews),
            selectinload(AlertRow.assessment).selectinload(AssessmentRow.patient),
            selectinload(AlertRow.assessment).selectinload(AssessmentRow.medication_snapshots),
        )
        .where(AlertRow.id == alert_id)
    )
    if context is not None:
        from ..authorization.patient_access import patient_access_exists

        stmt = (
            stmt.join(AssessmentRow, AssessmentRow.id == AlertRow.assessment_id)
            .join(PatientRow, PatientRow.id == AssessmentRow.patient_id)
            .where(
                PatientRow.organization_id == str(context.organization_id),
                patient_access_exists(context, PatientRow.id, "read"),
            )
        )
    alert = db.scalar(stmt)
    if alert is None:
        return None

    assessment = alert.assessment
    patient = assessment.patient if assessment else None
    summary_obj = json.loads(assessment.summary_json) if assessment else {}

    serialized = _serialize_alert(alert)
    med_ids_set = set(serialized["med_ids"])
    med_names_lower = {n.lower() for n in serialized["med_names"]}

    snapshots_payload: list[dict[str, Any]] = []
    if assessment:
        for snap in assessment.medication_snapshots:
            snap_meta = json.loads(snap.snapshot_json or "{}")
            matches_alert = (
                (snap.resolved_med_id and snap.resolved_med_id in med_ids_set)
                or (snap.patient_medication_id and snap.patient_medication_id in med_ids_set)
                or snap.original_name.lower() in med_names_lower
            )
            if not med_ids_set or matches_alert:
                snapshots_payload.append(
                    {
                        "id": snap.id,
                        "patient_medication_id": snap.patient_medication_id,
                        "original_name": snap.original_name,
                        "resolved_med_id": snap.resolved_med_id,
                        "match_confidence": snap.match_confidence,
                        "status": snap.status,
                        "resolution_method": snap_meta.get("resolution_method"),
                        "resolution_status": snap_meta.get("resolution_status"),
                        "resolution_ambiguity": bool(snap_meta.get("resolution_ambiguity", False)),
                        "catalogue_version_id": snap_meta.get("catalogue_version_id"),
                    }
                )

    rule_row = db.scalar(
        select(ClinicalRuleRow)
        .where(ClinicalRuleRow.rule_code == alert.rule_id)
        .order_by(ClinicalRuleRow.created_at.desc())
    )
    rule_intelligence = (
        {
            "rule_id": rule_row.id,
            "rule_code": rule_row.rule_code,
            "version": rule_row.version,
            "rule_type": rule_row.rule_type,
            "title": rule_row.title,
            "status": rule_row.status,
            "clinical_significance": rule_row.clinical_significance,
            "is_retired": rule_row.status == "retired",
            "is_draft": rule_row.status == "draft",
        }
        if rule_row is not None
        else None
    )

    evidence_intelligence: list[dict[str, Any]] = []
    for ev in alert.evidence_records:
        payload = json.loads(ev.payload_json or "{}")
        ev_code = payload.get("evidence_code")
        reg_row = None
        if ev_code:
            reg_row = db.scalar(
                select(ClinicalEvidenceRegistryRow).where(
                    ClinicalEvidenceRegistryRow.evidence_code == str(ev_code)
                )
            )
        freshness_status = (
            compute_evidence_freshness(reg_row.review_status, reg_row.expires_at)
            if reg_row is not None
            else "unverified"
        )
        evidence_intelligence.append(
            {
                "id": ev.id,
                "evidence_type": ev.evidence_type,
                "source_name": ev.source_name,
                "source_version": ev.source_version,
                "locator": ev.locator,
                "summary_text": ev.summary_text,
                "payload": payload,
                "evidence_code": ev_code,
                "evidence_quality": reg_row.evidence_quality if reg_row else payload.get("evidence_quality"),
                "registry_status": reg_row.review_status if reg_row else None,
                "effective_date": reg_row.effective_date.isoformat() if reg_row and reg_row.effective_date else None,
                "expires_at": reg_row.expires_at.isoformat() if reg_row and reg_row.expires_at else None,
                "freshness_status": freshness_status,
                "limitations": reg_row.limitations if reg_row else "",
            }
        )

    ordered_reviews = sorted(
        alert.reviews,
        key=lambda r: r.occurred_at or datetime.min.replace(tzinfo=UTC),
    )
    assigned_id = getattr(alert, "assigned_to_user_id", None)
    assigned_name = _profile_name_map(db, {assigned_id} if assigned_id else set()).get(assigned_id or "")
    timeline = get_alert_timeline(db, alert.id, context) or []

    return {
        **serialized,
        "assigned_to_user_id": assigned_id,
        "assigned_to_name": assigned_name,
        "assessment_id": alert.assessment_id,
        "patient_id": assessment.patient_id if assessment else "",
        "patient_summary": (
            {
                "id": patient.id,
                "display_name": patient.display_name,
                "preferred_name": patient.preferred_name,
                "age": patient.age,
                "egfr": patient.egfr,
                "pregnant": patient.pregnant,
                "pregnancy_status": patient.pregnancy_status,
            }
            if patient is not None
            else None
        ),
        "assessment_summary": (
            {
                "id": assessment.id,
                "created_at": assessment.created_at.isoformat() if assessment.created_at else None,
                "reference_version": assessment.reference_version,
                "assessment_completeness": summary_obj.get("assessment_completeness", "complete"),
                "incomplete_reasons": summary_obj.get("incomplete_reasons", []),
                "failed_evaluators": summary_obj.get("failed_evaluators", []),
                "catalogue_version_id": summary_obj.get("catalogue_version_id"),
            }
            if assessment is not None
            else None
        ),
        "medication_provenance": snapshots_payload,
        "rule_intelligence": rule_intelligence,
        "evidence_intelligence": evidence_intelligence,
        "reviews": [
            {
                "id": r.id,
                "alert_id": r.alert_id,
                "reviewer_id": r.reviewer_id,
                "reviewer_role": r.reviewer_role,
                "decision": r.decision,
                "previous_status": r.previous_status,
                "new_status": r.new_status,
                "reason": r.reason,
                "note": r.note,
                "occurred_at": r.occurred_at.isoformat() if r.occurred_at else None,
            }
            for r in ordered_reviews
        ],
        "timeline": timeline,
    }


def get_alert_review_history(
    db: Session,
    alert_id: str,
    context: AuthorizationContext | None = None,
) -> list[dict[str, Any]] | None:
    stmt = select(AlertRow).where(AlertRow.id == alert_id)
    if context is not None:
        from ..authorization.patient_access import patient_access_exists
        stmt = stmt.join(AssessmentRow, AssessmentRow.id == AlertRow.assessment_id).join(
            PatientRow, PatientRow.id == AssessmentRow.patient_id
        ).where(
            PatientRow.organization_id == str(context.organization_id),
            patient_access_exists(context, PatientRow.id, "read"),
        )
    alert = db.scalar(stmt)
    if alert is None:
        return None
    reviews = list(
        db.scalars(
            select(AlertReviewRow)
            .where(AlertReviewRow.alert_id == alert_id)
            .order_by(AlertReviewRow.occurred_at.asc())
        ).all()
    )
    return [
        {
            "id": r.id,
            "alert_id": r.alert_id,
            "reviewer_id": r.reviewer_id,
            "reviewer_role": r.reviewer_role,
            "decision": r.decision,
            "previous_status": r.previous_status,
            "new_status": r.new_status,
            "reason": r.reason,
            "note": r.note,
            "occurred_at": r.occurred_at.isoformat() if r.occurred_at else None,
        }
        for r in reviews
    ]


def get_assessment_evidence(
    db: Session,
    assessment_id: str,
    context: AuthorizationContext | None = None,
) -> list[dict[str, Any]] | None:
    assessment = get_assessment(db, assessment_id, context)
    if assessment is None:
        return None
    rows = list(
        db.scalars(
            select(ClinicalEvidenceRow)
            .where(ClinicalEvidenceRow.assessment_id == assessment_id)
            .order_by(ClinicalEvidenceRow.created_at.asc())
        ).all()
    )
    return [
        {
            "id": ev.id,
            "assessment_id": ev.assessment_id,
            "alert_id": ev.alert_id,
            "evidence_type": ev.evidence_type,
            "source_name": ev.source_name,
            "source_version": ev.source_version,
            "locator": ev.locator,
            "summary_text": ev.summary_text,
            "payload": json.loads(ev.payload_json or "{}"),
        }
        for ev in rows
    ]


def compare_assessments(
    db: Session,
    baseline_id: str,
    current_id: str,
    context: AuthorizationContext | None = None,
) -> dict[str, Any] | None:
    base = get_assessment(db, baseline_id, context)
    curr = get_assessment(db, current_id, context)
    if base is None or curr is None:
        return None
    if base["patient_id"] != curr["patient_id"]:
        raise ValueError("Cannot compare assessments belonging to different patients.")

    def _base_sig(a: dict[str, Any]) -> tuple[Any, ...]:
        med_ids = tuple(sorted(str(x) for x in a.get("med_ids", [])))
        med_names = tuple(sorted(str(n).lower() for n in a.get("med_names", [])))
        reasoning = a.get("reasoning") or {}
        ingredients = tuple(sorted(str(x).lower() for x in reasoning.get("ingredients", [])))
        ctx_tag = str(
            reasoning.get("matched_diagnosis")
            or reasoning.get("allergy_substance")
            or reasoning.get("renal_category")
            or reasoning.get("duplicate_category")
            or ""
        )
        return (str(a.get("issue_type")), str(a.get("rule_id")), med_ids or med_names, ingredients, ctx_tag)

    def _group_alerts(alerts: list[dict[str, Any]]) -> dict[tuple[Any, ...], list[dict[str, Any]]]:
        grouped: dict[tuple[Any, ...], list[dict[str, Any]]] = {}
        for a in alerts:
            grouped.setdefault(_base_sig(a), []).append(a)
        return grouped

    base_groups = _group_alerts(base["alerts"])
    curr_groups = _group_alerts(curr["alerts"])

    new_findings: list[dict[str, Any]] = []
    resolved_findings: list[dict[str, Any]] = []
    persistent_findings: list[dict[str, Any]] = []
    changed_findings: list[dict[str, Any]] = []
    ambiguous_uncertain: list[dict[str, Any]] = []

    for sig in sorted(set(base_groups.keys()) | set(curr_groups.keys()), key=str):
        b_list = base_groups.get(sig, [])
        c_list = curr_groups.get(sig, [])
        if not b_list:
            new_findings.extend(c_list)
        elif not c_list:
            resolved_findings.extend(b_list)
        elif len(b_list) == 1 and len(c_list) == 1:
            base_a, curr_a = b_list[0], c_list[0]
            persistent_findings.append(curr_a)
            base_ev_sig = sorted(
                (str(e.get("source_name")), str(e.get("source_version")), str(e.get("locator")))
                for e in base_a.get("evidence_records", [])
            )
            curr_ev_sig = sorted(
                (str(e.get("source_name")), str(e.get("source_version")), str(e.get("locator")))
                for e in curr_a.get("evidence_records", [])
            )
            rule_changed = base_a.get("reference_version") != curr_a.get("reference_version")
            ev_changed = base_ev_sig != curr_ev_sig
            if (
                base_a.get("severity") != curr_a.get("severity")
                or base_a.get("uncertainty") != curr_a.get("uncertainty")
                or rule_changed
                or ev_changed
            ):
                changed_findings.append(
                    {
                        "rule_id": curr_a.get("rule_id"),
                        "med_names": curr_a.get("med_names"),
                        "change_type": (
                            "updated_rule_and_evidence"
                            if (rule_changed and ev_changed)
                            else ("updated_rule_version" if rule_changed else ("changed_evidence" if ev_changed else "severity_or_uncertainty_changed"))
                        ),
                        "previous_severity": base_a.get("severity"),
                        "current_severity": curr_a.get("severity"),
                        "previous_version": base_a.get("reference_version"),
                        "current_version": curr_a.get("reference_version"),
                        "previous_evidence_versions": [
                            f"{s}@{v}:{loc}" for s, v, loc in base_ev_sig
                        ],
                        "current_evidence_versions": [
                            f"{s}@{v}:{loc}" for s, v, loc in curr_ev_sig
                        ],
                        "previous_uncertainty": base_a.get("uncertainty"),
                        "current_uncertainty": curr_a.get("uncertainty"),
                    }
                )
        else:
            # Multiplicity mismatch or multiple same-signature findings: classify reliably as uncertain
            paired = min(len(b_list), len(c_list))
            persistent_findings.extend(c_list[:paired])
            ambiguous_uncertain.extend(c_list[paired:])
            ambiguous_uncertain.extend(b_list[paired:])

    uncertain_findings = list(ambiguous_uncertain) + [
        a for a in curr["alerts"] if a.get("uncertainty") and a not in ambiguous_uncertain
    ]

    base_snaps = {
        s.original_name.strip().lower()
        for s in db.scalars(
            select(AssessmentMedicationSnapshotRow).where(AssessmentMedicationSnapshotRow.assessment_id == baseline_id)
        ).all()
    }
    curr_snaps = {
        s.original_name.strip().lower()
        for s in db.scalars(
            select(AssessmentMedicationSnapshotRow).where(AssessmentMedicationSnapshotRow.assessment_id == current_id)
        ).all()
    }

    base_comp = base["summary"].get("assessment_completeness", "complete")
    curr_comp = curr["summary"].get("assessment_completeness", "complete")

    return {
        "baseline_id": baseline_id,
        "current_id": current_id,
        "patient_id": curr["patient_id"],
        "is_incomplete_comparison": base_comp != "complete" or curr_comp != "complete",
        "baseline_completeness": base_comp,
        "current_completeness": curr_comp,
        "new_findings": new_findings,
        "resolved_findings": resolved_findings,
        "persistent_findings": persistent_findings,
        "changed_findings": changed_findings,
        "uncertain_findings": uncertain_findings,
        "version_changes": {
            "baseline_rule_versions": base["summary"].get("rule_versions", []),
            "current_rule_versions": curr["summary"].get("rule_versions", []),
            "baseline_evidence_versions": base["summary"].get("evidence_versions", []),
            "current_evidence_versions": curr["summary"].get("evidence_versions", []),
        },
        "medications_added": sorted(curr_snaps - base_snaps),
        "medications_removed": sorted(base_snaps - curr_snaps),
    }
