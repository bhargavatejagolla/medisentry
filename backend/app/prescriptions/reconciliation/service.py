from __future__ import annotations

import json
from datetime import UTC, datetime
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.audit.service import record_event
from app.authorization.patient_access import require_patient_access
from app.authorization.permissions import AuthorizationContext, bind_rls_context
from app.db.models import (
    PatientMedicationRow,
    PrescriptionExtractionRow,
    PrescriptionMedicationDraftRow,
    PrescriptionProcessingJobRow,
    PrescriptionReconciliationAnalysisRow,
    PrescriptionVerificationRow,
)

from .comparator import compare_against_patient_medications, evaluate_verification_gate
from .completeness import evaluate_draft_completeness
from .contradictions import detect_prescription_contradictions
from .duplicates import detect_duplicate_drafts
from .schemas import (
    ReconciliationAnalysisReport,
    ReconciliationFinding,
    ReconciliationSummary,
)


def run_prescription_reconciliation_analysis(
    db: Session,
    context: AuthorizationContext,
    patient_id: str,
    job_id: str,
    *,
    request_id: str | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> ReconciliationAnalysisReport:
    """Run deterministic Phase 8.5 prescription analysis & reconciliation (non-destructive)."""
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

    latest_ver = db.scalar(
        select(func.max(PrescriptionExtractionRow.extraction_version)).where(
            PrescriptionExtractionRow.job_id == job.id
        )
    )
    drafts: list[PrescriptionMedicationDraftRow] = []
    if latest_ver is not None:
        ext_ids = list(
            db.scalars(
                select(PrescriptionExtractionRow.id).where(
                    PrescriptionExtractionRow.job_id == job.id,
                    PrescriptionExtractionRow.extraction_version == latest_ver,
                )
            ).all()
        )
        if ext_ids:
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

    latest_verification = db.scalar(
        select(PrescriptionVerificationRow)
        .where(PrescriptionVerificationRow.job_id == job.id)
        .order_by(PrescriptionVerificationRow.verified_at.desc())
        .limit(1)
    )
    patient_meds = list(
        db.scalars(
            select(PatientMedicationRow).where(PatientMedicationRow.patient_id == patient_id)
        ).all()
    )

    completeness_findings: list[ReconciliationFinding] = []
    for d in drafts:
        completeness_findings.extend(evaluate_draft_completeness(d))

    contradiction_findings = detect_prescription_contradictions(drafts)
    duplicate_findings = detect_duplicate_drafts(drafts)
    gate = evaluate_verification_gate(drafts, latest_verification)
    recon_findings, history_incomplete = compare_against_patient_medications(
        patient, drafts, patient_meds, gate
    )

    current_findings = [
        f for f in recon_findings if f.finding_type != "possible_restart"
    ]
    historical_findings = [
        f for f in recon_findings if f.finding_type == "possible_restart"
    ]
    all_findings = (
        completeness_findings
        + contradiction_findings
        + duplicate_findings
        + recon_findings
    )

    summary = ReconciliationSummary(
        total_drafts=len(drafts),
        total_findings=len(all_findings),
        completeness_findings=len(completeness_findings),
        contradiction_findings=len(contradiction_findings),
        duplicate_findings=len(duplicate_findings),
        current_medication_findings=len(current_findings),
        historical_medication_findings=len(historical_findings),
        verification_gate=gate,
        patient_history_incomplete=history_incomplete,
    )

    max_analysis_ver = db.scalar(
        select(func.max(PrescriptionReconciliationAnalysisRow.analysis_version)).where(
            PrescriptionReconciliationAnalysisRow.job_id == job.id
        )
    )
    next_ver = int(max_analysis_ver or 0) + 1
    now_iso = datetime.now(UTC).isoformat()

    row = PrescriptionReconciliationAnalysisRow(
        id=str(uuid4()),
        organization_id=str(context.organization_id),
        patient_id=patient_id,
        job_id=job.id,
        requested_by=str(context.user_id),
        analysis_version=next_ver,
        verification_gate_passed=gate.gate_passed,
        patient_history_incomplete=history_incomplete,
        summary_json=summary.model_dump_json(),
        findings_json=json.dumps([f.model_dump() for f in all_findings]),
    )
    db.add(row)
    record_event(
        db,
        action="create",
        target_type="prescription_reconciliation_analysis",
        target_id=row.id,
        actor_id=str(context.user_id),
        organization_id=str(context.organization_id),
        patient_id=patient_id,
        request_id=request_id,
        ip_address=ip_address,
        user_agent=user_agent,
        details={
            "job_id": job.id,
            "analysis_version": next_ver,
            "total_findings": len(all_findings),
            "verification_gate_passed": gate.gate_passed,
        },
    )
    db.commit()

    return ReconciliationAnalysisReport(
        job_id=job.id,
        patient_id=patient_id,
        analysis_version=next_ver,
        summary=summary,
        findings=all_findings,
        created_at=now_iso,
    )


def list_reconciliation_analyses(
    db: Session,
    context: AuthorizationContext,
    patient_id: str,
    job_id: str,
) -> list[ReconciliationAnalysisReport]:
    bind_rls_context(db, context, "document.read")
    require_patient_access(db, context, patient_id, "read")
    rows = db.scalars(
        select(PrescriptionReconciliationAnalysisRow)
        .where(
            PrescriptionReconciliationAnalysisRow.job_id == job_id,
            PrescriptionReconciliationAnalysisRow.patient_id == patient_id,
            PrescriptionReconciliationAnalysisRow.organization_id == str(context.organization_id),
        )
        .order_by(PrescriptionReconciliationAnalysisRow.analysis_version.desc())
    ).all()
    reports: list[ReconciliationAnalysisReport] = []
    for r in rows:
        summary = ReconciliationSummary.model_validate_json(r.summary_json)
        raw_findings = json.loads(r.findings_json)
        findings = [ReconciliationFinding.model_validate(item) for item in raw_findings]
        reports.append(
            ReconciliationAnalysisReport(
                job_id=r.job_id,
                patient_id=r.patient_id,
                analysis_version=r.analysis_version,
                summary=summary,
                findings=findings,
                created_at=r.created_at.isoformat() if r.created_at else "",
            )
        )
    return reports
