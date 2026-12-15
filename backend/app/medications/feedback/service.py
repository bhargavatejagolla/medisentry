from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import FeedbackApprovalAuditRow, FeedbackEventRow

FeedbackDecision = Literal["confirmed", "rejected", "ambiguous", "corrected"]
FeedbackApprovalStatus = Literal["pending", "approved", "rejected", "disputed"]
FeedbackTaskType = Literal[
    "entity_extraction",
    "candidate_ranking",
    "ambiguity_abstention",
    "abbreviation",
    "hard_negatives",
]

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(r"(?:\+?\d{1,3}[\s-]?)?(?:\(?\d{3,5}\)?[\s-]?)?\d{3,5}[\s-]?\d{4,5}\b")
_DATE_RE = re.compile(r"\b(?:\d{4}-\d{2}-\d{2}|\d{1,2}[/-]\d{1,2}[/-]\d{2,4})\b")
_MRN_RE = re.compile(r"\b(?:MRN|UHID|Patient\s*ID|DOB|ID)\s*[:=#-]?\s*[A-Za-z0-9-]{3,}\b", re.IGNORECASE)
_NAME_PREFIX_RE = re.compile(
    r"\b(?:Patient(?:\s+Name)?|Name|Address)\s*[:=-]\s*[^,;\n]+",
    re.IGNORECASE,
)
_HONORIFIC_NAME_RE = re.compile(
    r"\b(?:Mr|Mrs|Ms|Dr|Sri|Smt)\.?\s+[A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2}\b"
)
_AADHAAR_RE = re.compile(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b")
_PAN_RE = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")
_RESIDUAL_DIGITS_RE = re.compile(r"\b\d{6,}\b")
_RESIDUAL_PERSON_CUE_RE = re.compile(
    r"\b(?:Mr|Mrs|Ms|Dr|Sri|Smt|Caregiver|Relative|Guardian|Father|Mother|Spouse)\b",
    re.IGNORECASE,
)


def scrub_free_text_pii(text: str | None) -> str | None:
    """Best-effort regex redaction of common PII patterns from free text (not HIPAA-certified)."""
    if text is None:
        return None
    out = _EMAIL_RE.sub("[REDACTED_EMAIL]", text)
    out = _NAME_PREFIX_RE.sub("[REDACTED_PII]", out)
    out = _HONORIFIC_NAME_RE.sub("[REDACTED_PERSON]", out)
    out = _MRN_RE.sub("[REDACTED_ID]", out)
    out = _PAN_RE.sub("[REDACTED_ID]", out)
    out = _AADHAAR_RE.sub("[REDACTED_ID]", out)
    out = _DATE_RE.sub("[REDACTED_DATE]", out)
    out = _PHONE_RE.sub("[REDACTED_PHONE]", out)
    return out


def assess_deidentification_risk(text: str | None) -> tuple[str | None, list[str]]:
    """Scrub text and flag uncertain residual PII so ambiguous records can be quarantined."""
    scrubbed = scrub_free_text_pii(text)
    if scrubbed is None:
        return None, []
    flags: list[str] = []
    if "@" in scrubbed:
        flags.append("uncertain_email_or_handle")
    if _RESIDUAL_DIGITS_RE.search(scrubbed):
        flags.append("uncertain_long_numeric_identifier")
    if _RESIDUAL_PERSON_CUE_RE.search(scrubbed):
        flags.append("uncertain_person_reference")
    return scrubbed, flags


class FeedbackEvent(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    feedback_id: str
    review_event_id: str
    prediction_id: str
    candidate_id: str | None = None
    reviewer_id: str
    decision: FeedbackDecision
    query_text: str
    candidate_text: str | None = None
    corrected_identity: str | None = None
    reason_code: str
    evidence_refs: list[str] = Field(default_factory=list)
    model_version: str
    catalogue_version: str
    reviewed_at: str
    approval_status: FeedbackApprovalStatus = "pending"
    validation_issues: list[str] = Field(default_factory=list)


class GovernedTrainingDataset(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dataset_version: str
    task_type: FeedbackTaskType
    created_at: str
    record_count: int
    class_distribution: dict[str, int]
    inclusion_rules: list[str]
    exclusion_rules: list[str]
    dataset_sha256: str
    approval_status: Literal["pending_governance_review", "approved"] = "pending_governance_review"
    deidentification_method: str = "regex_scrub_with_uncertainty_quarantine_not_hipaa_certified"
    quarantined_count: int = 0
    quarantined_feedback_ids: list[str] = Field(default_factory=list)
    records: list[dict[str, Any]] = Field(default_factory=list)


class FeedbackIntelligenceStore:
    """Persistent, append-only clinician feedback store with task-specific labels & PII scrubbing."""

    def __init__(self, db: Session | None = None, *, organization_id: str | None = None) -> None:
        self._db = db
        self._org_id = organization_id
        self._events: list[FeedbackEvent] = []

    @staticmethod
    def _row_to_event(r: FeedbackEventRow) -> FeedbackEvent:
        return FeedbackEvent(
            feedback_id=r.id,
            review_event_id=r.review_event_id,
            prediction_id=r.prediction_id,
            candidate_id=r.candidate_id,
            reviewer_id=r.reviewer_id,
            decision=r.decision,  # type: ignore[arg-type]
            query_text=r.query_text,
            candidate_text=r.candidate_text,
            corrected_identity=r.corrected_identity,
            reason_code=r.reason_code,
            evidence_refs=json.loads(r.evidence_refs_json or "[]"),
            model_version=r.model_version,
            catalogue_version=r.catalogue_version,
            reviewed_at=r.reviewed_at,
            approval_status=r.approval_status,  # type: ignore[arg-type]
            validation_issues=json.loads(r.validation_issues_json or "[]"),
        )

    def record_feedback(
        self,
        *,
        review_event_id: str,
        prediction_id: str,
        reviewer_id: str,
        decision: FeedbackDecision,
        query_text: str,
        reason_code: str,
        model_version: str,
        catalogue_version: str,
        candidate_id: str | None = None,
        candidate_text: str | None = None,
        corrected_identity: str | None = None,
        evidence_refs: list[str] | None = None,
        organization_id: str | None = None,
    ) -> FeedbackEvent:
        issues: list[str] = []
        if decision == "corrected" and not (corrected_identity and corrected_identity.strip()):
            issues.append("incomplete_correction")
        if not catalogue_version.strip():
            issues.append("missing_catalogue_version")
        if not model_version.strip():
            issues.append("missing_model_version")

        existing_events = self.list_events(organization_id=organization_id or self._org_id)
        for prev in existing_events:
            if prev.review_event_id == review_event_id and prev.prediction_id == prediction_id and prev.candidate_id == candidate_id:
                issues.append("duplicate_review_event")
                break
            if prev.prediction_id == prediction_id and prev.candidate_id == candidate_id and prev.decision != decision:
                issues.append("conflicting_reviewer_decision")

        status: FeedbackApprovalStatus = "disputed" if issues else "pending"
        now_iso = datetime.now(UTC).isoformat()

        if self._db is not None:
            org = organization_id or self._org_id
            if not org:
                raise ValueError("organization_id is required for persistent feedback storage")
            row = FeedbackEventRow(
                id=str(uuid4()),
                organization_id=org,
                review_event_id=review_event_id,
                prediction_id=prediction_id,
                candidate_id=candidate_id,
                reviewer_id=reviewer_id,
                decision=decision,
                query_text=query_text,
                candidate_text=candidate_text,
                corrected_identity=corrected_identity,
                reason_code=reason_code,
                evidence_refs_json=json.dumps(list(evidence_refs or [])),
                model_version=model_version,
                catalogue_version=catalogue_version,
                reviewed_at=now_iso,
                approval_status=status,
                validation_issues_json=json.dumps(issues),
            )
            self._db.add(row)
            self._db.commit()
            self._db.refresh(row)
            return self._row_to_event(row)

        ev = FeedbackEvent(
            feedback_id=str(uuid4()),
            review_event_id=review_event_id,
            prediction_id=prediction_id,
            candidate_id=candidate_id,
            reviewer_id=reviewer_id,
            decision=decision,
            query_text=query_text,
            candidate_text=candidate_text,
            corrected_identity=corrected_identity,
            reason_code=reason_code,
            evidence_refs=list(evidence_refs or []),
            model_version=model_version,
            catalogue_version=catalogue_version,
            reviewed_at=now_iso,
            approval_status=status,
            validation_issues=issues,
        )
        self._events.append(ev)
        return ev

    def review_feedback_approval(
        self,
        feedback_id: str,
        *,
        approval_status: FeedbackApprovalStatus,
        reviewer_id: str = "system_governance",
        reason: str = "Governance review",
        organization_id: str | None = None,
    ) -> FeedbackEvent:
        """Record an append-only governance approval/rejection decision."""
        if self._db is not None:
            stmt = select(FeedbackEventRow).where(FeedbackEventRow.id == feedback_id)
            org = organization_id or self._org_id
            if org:
                stmt = stmt.where(FeedbackEventRow.organization_id == org)
            row = self._db.scalar(stmt)
            if row is None:
                raise KeyError(f"Unknown feedback_id: {feedback_id}")
            issues = json.loads(row.validation_issues_json or "[]")
            if approval_status == "approved" and issues:
                raise ValueError(f"Cannot approve feedback with validation issues: {issues}")
            row.approval_status = approval_status
            self._db.add(
                FeedbackApprovalAuditRow(
                    id=str(uuid4()),
                    feedback_id=row.id,
                    organization_id=row.organization_id,
                    reviewer_id=reviewer_id,
                    decision=approval_status,
                    reason=reason,
                )
            )
            self._db.commit()
            self._db.refresh(row)
            return self._row_to_event(row)

        for idx, ev in enumerate(self._events):
            if ev.feedback_id == feedback_id:
                if approval_status == "approved" and ev.validation_issues:
                    raise ValueError(f"Cannot approve feedback with validation issues: {ev.validation_issues}")
                updated = ev.model_copy(update={"approval_status": approval_status})
                self._events[idx] = updated
                return updated
        raise KeyError(f"Unknown feedback_id: {feedback_id}")

    @staticmethod
    def _label_for_task(ev: FeedbackEvent, task_type: FeedbackTaskType) -> int | None:
        if task_type == "candidate_ranking":
            if ev.decision == "confirmed":
                return 1
            if ev.decision == "rejected":
                return 0
            return None  # exclude ambiguous/unresolved corrections
        if task_type == "ambiguity_abstention":
            if ev.decision == "ambiguous":
                return 1
            if ev.decision in ("confirmed", "rejected"):
                return 0
            return None
        if task_type == "hard_negatives":
            return 0 if ev.decision == "rejected" else None
        # entity_extraction / abbreviation
        if ev.decision == "confirmed":
            return 1
        if ev.decision == "corrected" and ev.corrected_identity and ev.corrected_identity.strip():
            return 1
        return None

    def export_governed_dataset(
        self,
        *,
        dataset_version: str,
        task_type: FeedbackTaskType = "candidate_ranking",
        organization_id: str | None = None,
        quarantine_uncertain_pii: bool = True,
    ) -> GovernedTrainingDataset:
        """Export strictly approved, task-filtered, PII-scrubbed training examples, quarantining uncertain PII."""
        events = self.list_events(organization_id=organization_id or self._org_id)
        approved = [e for e in events if e.approval_status == "approved" and not e.validation_issues]
        records: list[dict[str, Any]] = []
        quarantined_ids: list[str] = []
        dist: dict[str, int] = {}
        for ev in approved:
            label = self._label_for_task(ev, task_type)
            if label is None:
                continue
            q_scrub, q_flags = assess_deidentification_risk(ev.query_text)
            c_scrub, c_flags = assess_deidentification_risk(ev.candidate_text)
            ci_scrub, ci_flags = assess_deidentification_risk(ev.corrected_identity)
            all_flags = q_flags + c_flags + ci_flags
            if quarantine_uncertain_pii and all_flags:
                quarantined_ids.append(ev.feedback_id)
                continue
            dist[str(label)] = dist.get(str(label), 0) + 1
            records.append(
                {
                    "feedback_id": ev.feedback_id,
                    "query_text": q_scrub,
                    "candidate_text": c_scrub,
                    "corrected_identity": ci_scrub,
                    "label": label,
                    "decision": ev.decision,
                    "model_version": ev.model_version,
                    "catalogue_version": ev.catalogue_version,
                    "deidentification_status": "verified_scrubbed" if not all_flags else "uncertain_unquarantined",
                }
            )
        digest = hashlib.sha256(json.dumps(records, sort_keys=True).encode("utf-8")).hexdigest()
        return GovernedTrainingDataset(
            dataset_version=dataset_version,
            task_type=task_type,
            created_at=datetime.now(UTC).isoformat(),
            record_count=len(records),
            class_distribution=dist,
            inclusion_rules=[
                "approval_status == 'approved'",
                "validation_issues == []",
                f"task_type == '{task_type}'",
            ],
            exclusion_rules=[
                "pending/rejected/disputed excluded",
                "ambiguous & unresolved corrections excluded from candidate_ranking",
                "free-text PII scrubbed & user/patient IDs stripped; uncertain de-identification quarantined",
            ],
            dataset_sha256=digest,
            approval_status="pending_governance_review",
            quarantined_count=len(quarantined_ids),
            quarantined_feedback_ids=quarantined_ids,
            records=records,
        )

    def list_events(self, *, organization_id: str | None = None) -> list[FeedbackEvent]:
        if self._db is not None:
            stmt = select(FeedbackEventRow)
            org = organization_id or self._org_id
            if org:
                stmt = stmt.where(FeedbackEventRow.organization_id == org)
            rows = list(self._db.scalars(stmt.order_by(FeedbackEventRow.created_at.asc())).all())
            return [self._row_to_event(r) for r in rows]
        return list(self._events)
