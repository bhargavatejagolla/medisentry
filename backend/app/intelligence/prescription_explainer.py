from __future__ import annotations

import json
import os
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.authorization.patient_access import require_patient_access
from app.authorization.permissions import AuthorizationContext, bind_rls_context
from app.core.config import get_settings
from app.db.models import (
    PrescriptionExtractionRow,
    PrescriptionMedicationDraftRow,
    PrescriptionProcessingJobRow,
    PrescriptionReconciliationAnalysisRow,
)

from .evidence_pack import build_prescription_evidence_pack
from .fallbacks import build_deterministic_explanation
from .groq_client import GROQ_MODEL, GROQ_TIMEOUT
from .prompt_registry import PROMPT_VERSION, build_prescription_explanation_prompt
from .reference_retriever import retrieve_approved_references
from .safety_validator import validate_ai_explanation
from .schemas import PrescriptionExplanationOutput


def _is_groq_enabled() -> bool:
    env_val = os.getenv("GROQ_ENABLED")
    if env_val is not None:
        return env_val.lower() == "true"
    return bool(get_settings().groq_enabled)


def _get_groq_api_key() -> str:
    return (os.getenv("GROQ_API_KEY") or get_settings().groq_api_key).strip()


def _get_groq_model() -> str:
    return (os.getenv("GROQ_MODEL") or get_settings().groq_model or GROQ_MODEL).strip()


def _call_groq_structured(prompt: str) -> str:
    api_key = _get_groq_api_key()
    if not api_key:
        raise RuntimeError("GROQ_API_KEY is not configured")
    from groq import Groq

    client = Groq(api_key=api_key)
    model = _get_groq_model()
    resp = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.1,
        response_format={"type": "json_object"},
        timeout=GROQ_TIMEOUT,
    )
    content = resp.choices[0].message.content
    return content.strip() if content else ""


def generate_prescription_explanation(
    db: Session,
    context: AuthorizationContext,
    patient_id: str,
    job_id: str,
) -> PrescriptionExplanationOutput:
    """Generate an evidence-grounded AI draft explanation (with deterministic fallback)."""
    bind_rls_context(db, context, "document.read")
    require_patient_access(db, context, patient_id, "read")

    job = db.scalar(
        select(PrescriptionProcessingJobRow).where(
            PrescriptionProcessingJobRow.id == job_id,
            PrescriptionProcessingJobRow.patient_id == patient_id,
            PrescriptionProcessingJobRow.organization_id == str(context.organization_id),
        )
    )
    if job is None:
        from fastapi import HTTPException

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

    analysis = db.scalar(
        select(PrescriptionReconciliationAnalysisRow)
        .where(
            PrescriptionReconciliationAnalysisRow.job_id == job.id,
            PrescriptionReconciliationAnalysisRow.patient_id == patient_id,
        )
        .order_by(PrescriptionReconciliationAnalysisRow.analysis_version.desc())
        .limit(1)
    )

    pack = build_prescription_evidence_pack(job, drafts, analysis)
    references = retrieve_approved_references(pack)

    if not _is_groq_enabled():
        return build_deterministic_explanation(pack, references, fallback_reason="groq_disabled")

    prompt = build_prescription_explanation_prompt(
        pack.model_dump_json(),
        json.dumps([r.model_dump() for r in references]),
    )
    model_id = _get_groq_model()

    try:
        raw_out = _call_groq_structured(prompt)
        validated = validate_ai_explanation(raw_out, pack, references)
    except Exception as exc:
        return build_deterministic_explanation(
            pack,
            references,
            fallback_reason=f"fallback:{type(exc).__name__}",
        )

    deterministic_findings_map = {
        f["finding_id"]: f["explanation"] for f in pack.finding_summaries
    }
    deterministic_findings = [
        item.model_copy(
            update={"explanation": deterministic_findings_map[item.finding_id]}
        )
        for item in validated.established_findings
        if item.finding_id in deterministic_findings_map
    ]
    merged_uncertainties = list(dict.fromkeys(pack.uncertainties + validated.uncertainties))

    return PrescriptionExplanationOutput(
        summary=validated.summary,
        established_findings=deterministic_findings,
        uncertainties=merged_uncertainties,
        supporting_evidence_ids=validated.supporting_evidence_ids,
        clinician_review_questions=validated.clinician_review_questions,
        limitations=validated.limitations or pack.limitations,
        references_used=references,
        generated_at=datetime.now(UTC).isoformat(),
        model_id=model_id,
        prompt_version=PROMPT_VERSION,
        evidence_pack_version=pack.evidence_pack_version,
        generation_mode="groq_ai",
        validation_passed=True,
        fallback_reason=None,
    )
