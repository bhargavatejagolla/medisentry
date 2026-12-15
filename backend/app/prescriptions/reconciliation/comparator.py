from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from app.db.models import (
    PatientMedicationRow,
    PatientRow,
    PrescriptionMedicationDraftRow,
    PrescriptionVerificationRow,
)

from .schemas import ReconciliationFinding, VerificationGateStatus

_RULE_VERSION = "8.5.0"
_CURRENT_MED_STATUSES = frozenset({"active", "on_hold", "unknown"})
_HISTORICAL_MED_STATUSES = frozenset({"discontinued", "historical"})


def _norm(val: str | None) -> str:
    return " ".join((val or "").strip().lower().split())


def evaluate_verification_gate(
    drafts: list[PrescriptionMedicationDraftRow],
    latest_verification: PrescriptionVerificationRow | None,
) -> VerificationGateStatus:
    job_verified = bool(
        latest_verification is not None and latest_verification.decision == "approved"
    )
    identity_confirmed = bool(
        latest_verification is not None and latest_verification.patient_identity_confirmed
    )
    verified_drafts = sum(
        1 for d in drafts if d.review_status in ("confirmed", "edited")
    )
    unverified_drafts = len(drafts) - verified_drafts
    return VerificationGateStatus(
        job_verified=job_verified,
        patient_identity_confirmed=identity_confirmed,
        verification_id=latest_verification.id if latest_verification else None,
        verified_draft_count=verified_drafts,
        unverified_draft_count=unverified_drafts,
        gate_passed=job_verified and identity_confirmed and verified_drafts > 0,
    )


def _matches_patient_med(
    draft: PrescriptionMedicationDraftRow,
    med: PatientMedicationRow,
) -> bool:
    if draft.resolved_concept_id and med.concept_id:
        if draft.resolved_concept_id == med.concept_id:
            return True
    d_name = _norm(draft.final_medication_name or draft.medication_name)
    m_name = _norm(med.normalized_name or med.original_name)
    return bool(d_name and m_name and d_name == m_name)


def compare_against_patient_medications(
    patient: PatientRow,
    drafts: list[PrescriptionMedicationDraftRow],
    patient_meds: list[PatientMedicationRow],
    gate: VerificationGateStatus,
) -> tuple[list[ReconciliationFinding], bool]:
    """Compare prescription drafts against current and historical patient medications.

    Never mutates PatientMedicationRow. Unverified entries produce awaiting_verification
    findings instead of being silently dropped or treated as verified facts.
    """
    now_iso = datetime.now(UTC).isoformat()
    findings: list[ReconciliationFinding] = []

    current_meds = [m for m in patient_meds if m.status in _CURRENT_MED_STATUSES]
    historical_meds = [m for m in patient_meds if m.status in _HISTORICAL_MED_STATUSES]

    # History is considered incomplete if patient has no verified records or unknown allergy/status baseline.
    history_incomplete = (
        patient.allergy_status == "unknown"
        or len(patient_meds) == 0
        or any(m.status == "unknown" or m.verification_status == "unknown" for m in current_meds)
    )

    for draft in drafts:
        if draft.review_status == "rejected":
            continue

        draft_verified = (
            gate.job_verified
            and gate.patient_identity_confirmed
            and draft.review_status in ("confirmed", "edited")
        )
        if not draft_verified:
            missing_reqs: list[str] = []
            if not gate.job_verified:
                missing_reqs.append("prescription_verification_approval")
            if not gate.patient_identity_confirmed:
                missing_reqs.append("patient_identity_confirmation")
            if draft.review_status not in ("confirmed", "edited"):
                missing_reqs.append("clinician_draft_identity_confirmation")
            findings.append(
                ReconciliationFinding(
                    finding_id=str(uuid4()),
                    finding_type="awaiting_verification",
                    evidence_status="unresolved_discrepancy",
                    clinical_significance="unspecified",
                    review_status="awaiting_verification",
                    confidence=None,
                    confidence_meaning="Verification gate blocked definitive reconciliation.",
                    prescription_draft_id=draft.id,
                    supporting_record_ids=[draft.id],
                    missing_information=missing_reqs,
                    comparison_dimensions={"review_status": draft.review_status},
                    rule_id="reconciliation.verification_gate.v1",
                    rule_version=_RULE_VERSION,
                    explanation=(
                        f"Prescription row {draft.line_index + 1} ({draft.raw_line_text!r}) has not passed "
                        f"clinician verification ({', '.join(missing_reqs)}); excluded from verified reconciliation."
                    ),
                    created_at=now_iso,
                )
            )
            continue

        d_name = draft.final_medication_name or draft.medication_name or draft.raw_line_text
        d_str = _norm(draft.final_strength or draft.strength)
        d_dose = _norm(draft.final_dose or draft.dose)
        d_route = _norm(draft.final_route or draft.route)
        d_freq = _norm(draft.final_frequency or draft.frequency)

        matched_current = [m for m in current_meds if _matches_patient_med(draft, m)]
        matched_hist = [m for m in historical_meds if _matches_patient_med(draft, m)]

        if not matched_current:
            if matched_hist:
                for hm in matched_hist:
                    hist_dates = f"start={hm.start_date}, end={hm.end_date}, discontinued_at={hm.discontinued_at}"
                    findings.append(
                        ReconciliationFinding(
                            finding_id=str(uuid4()),
                            finding_type="possible_restart",
                            evidence_status="observed_difference",
                            clinical_significance="moderate",
                            review_status="pending_review",
                            confidence=draft.resolution_confidence,
                            confidence_meaning="Identity match against historical/discontinued patient record.",
                            prescription_draft_id=draft.id,
                            patient_medication_id=hm.id,
                            supporting_record_ids=[draft.id, hm.id],
                            comparison_dimensions={
                                "historical_status": hm.status,
                                "historical_strength": hm.strength or "missing",
                                "prescription_strength": d_str or "missing",
                                "historical_dates": hist_dates,
                            },
                            rule_id="reconciliation.historical_restart.v1",
                            rule_version=_RULE_VERSION,
                            explanation=(
                                f"Verified prescription for {d_name!r} matches historical/discontinued record "
                                f"({hm.original_name!r}, status={hm.status}, {hist_dates}). Possible restart; "
                                "historical record is not treated as currently active."
                            ),
                            created_at=now_iso,
                        )
                    )
            else:
                ftype = (
                    "incomplete_history_possible_new_medication"
                    if history_incomplete
                    else "possible_new_medication"
                )
                expl = (
                    f"Verified prescription for {d_name!r} is absent from current medication records, "
                    "but patient medication history is incomplete; cannot confirm whether previously taken."
                    if history_incomplete
                    else f"Verified prescription for {d_name!r} is not on the patient's current medication list. Possible new prescription."
                )
                findings.append(
                    ReconciliationFinding(
                        finding_id=str(uuid4()),
                        finding_type=ftype,
                        evidence_status="observed_difference",
                        clinical_significance="low",
                        review_status="pending_review",
                        confidence=draft.resolution_confidence,
                        confidence_meaning="Presence comparison against current patient medication list.",
                        prescription_draft_id=draft.id,
                        supporting_record_ids=[draft.id],
                        missing_information=(["complete_medication_history"] if history_incomplete else []),
                        comparison_dimensions={
                            "history_incomplete": str(history_incomplete).lower(),
                            "current_med_count": str(len(current_meds)),
                        },
                        rule_id="reconciliation.new_medication.v1",
                        rule_version=_RULE_VERSION,
                        explanation=expl,
                        created_at=now_iso,
                    )
                )
            continue

        for cm in matched_current:
            m_str = _norm(cm.strength)
            m_dose = _norm(cm.dose)
            m_route = _norm(cm.route)
            m_freq = _norm(cm.frequency)

            diffs_found = False
            for attr_label, p_val, m_val, f_type, rule_id in (
                ("strength", d_str, m_str, "possible_strength_change", "reconciliation.strength_change.v1"),
                ("dose", d_dose, m_dose, "possible_dose_change", "reconciliation.dose_change.v1"),
                ("route", d_route, m_route, "possible_route_change", "reconciliation.route_change.v1"),
                ("frequency", d_freq, m_freq, "possible_frequency_change", "reconciliation.frequency_change.v1"),
            ):
                if p_val and m_val and p_val != m_val:
                    diffs_found = True
                    findings.append(
                        ReconciliationFinding(
                            finding_id=str(uuid4()),
                            finding_type=f_type,
                            evidence_status="possible_discrepancy",
                            clinical_significance="moderate" if attr_label in ("strength", "route") else "low",
                            review_status="pending_review",
                            confidence=draft.resolution_confidence,
                            confidence_meaning="Deterministic attribute comparison between verified prescription and current record.",
                            prescription_draft_id=draft.id,
                            patient_medication_id=cm.id,
                            supporting_record_ids=[draft.id, cm.id],
                            comparison_dimensions={
                                f"prescription_{attr_label}": p_val,
                                f"existing_{attr_label}": m_val,
                                "existing_status": cm.status,
                            },
                            rule_id=rule_id,
                            rule_version=_RULE_VERSION,
                            explanation=(
                                f"Possible intentional prescription change for {d_name!r}: "
                                f"{attr_label} differs (prescription={p_val!r} vs existing={m_val!r}). "
                                "Not a confirmed clinical issue; clinician review required."
                            ),
                            created_at=now_iso,
                        )
                    )

            if not diffs_found:
                findings.append(
                    ReconciliationFinding(
                        finding_id=str(uuid4()),
                        finding_type="possible_existing_medication_overlap",
                        evidence_status="observed_difference",
                        clinical_significance="low",
                        review_status="pending_review",
                        confidence=draft.resolution_confidence,
                        confidence_meaning="Verified prescription matches an existing current medication record.",
                        prescription_draft_id=draft.id,
                        patient_medication_id=cm.id,
                        supporting_record_ids=[draft.id, cm.id],
                        comparison_dimensions={
                            "existing_status": cm.status,
                            "strength": d_str or m_str or "missing",
                        },
                        rule_id="reconciliation.existing_overlap.v1",
                        rule_version=_RULE_VERSION,
                        explanation=(
                            f"Verified prescription for {d_name!r} overlaps with existing {cm.status} "
                            f"medication record ({cm.original_name!r}); verify continuation vs duplicate."
                        ),
                        created_at=now_iso,
                    )
                )

    return findings, history_incomplete
