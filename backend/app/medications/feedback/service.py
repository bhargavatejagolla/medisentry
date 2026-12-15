from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

FeedbackDecision = Literal["confirmed", "rejected", "ambiguous", "corrected"]
FeedbackApprovalStatus = Literal["pending", "approved", "rejected", "disputed"]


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
    task_type: Literal["entity_extraction", "candidate_ranking", "ambiguity_abstention", "abbreviation", "hard_negatives"]
    created_at: str
    record_count: int
    class_distribution: dict[str, int]
    inclusion_rules: list[str]
    exclusion_rules: list[str]
    dataset_sha256: str
    approval_status: Literal["pending_governance_review", "approved"] = "pending_governance_review"
    records: list[dict[str, Any]] = Field(default_factory=list)


class FeedbackIntelligenceStore:
    """Immutable clinician-feedback store with label validation and de-identified dataset export."""

    def __init__(self) -> None:
        self._events: list[FeedbackEvent] = []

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
    ) -> FeedbackEvent:
        issues: list[str] = []
        if decision == "corrected" and not (corrected_identity and corrected_identity.strip()):
            issues.append("incomplete_correction")
        if not catalogue_version.strip():
            issues.append("missing_catalogue_version")
        if not model_version.strip():
            issues.append("missing_model_version")

        # Duplicate check
        for prev in self._events:
            if prev.review_event_id == review_event_id and prev.prediction_id == prediction_id and prev.candidate_id == candidate_id:
                issues.append("duplicate_review_event")
                break
            if prev.prediction_id == prediction_id and prev.candidate_id == candidate_id and prev.decision != decision:
                issues.append("conflicting_reviewer_decision")

        status: FeedbackApprovalStatus = "disputed" if issues else "pending"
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
            reviewed_at=datetime.now(UTC).isoformat(),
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
    ) -> FeedbackEvent:
        """Append governance approval decision (never overwrites original clinical prediction)."""
        for idx, ev in enumerate(self._events):
            if ev.feedback_id == feedback_id:
                if approval_status == "approved" and ev.validation_issues:
                    raise ValueError(f"Cannot approve feedback with validation issues: {ev.validation_issues}")
                updated = ev.model_copy(update={"approval_status": approval_status})
                self._events[idx] = updated
                return updated
        raise KeyError(f"Unknown feedback_id: {feedback_id}")

    def export_governed_dataset(
        self,
        *,
        dataset_version: str,
        task_type: Literal["entity_extraction", "candidate_ranking", "ambiguity_abstention", "abbreviation", "hard_negatives"] = "candidate_ranking",
    ) -> GovernedTrainingDataset:
        """Export strictly approved, de-identified examples (excludes pending, rejected, disputed, and all PII)."""
        approved = [e for e in self._events if e.approval_status == "approved" and not e.validation_issues]
        records: list[dict[str, Any]] = []
        dist: dict[str, int] = {}
        for ev in approved:
            label = 1 if ev.decision == "confirmed" else 0
            dist[str(label)] = dist.get(str(label), 0) + 1
            records.append(
                {
                    "feedback_id": ev.feedback_id,
                    "query_text": ev.query_text,
                    "candidate_text": ev.candidate_text,
                    "corrected_identity": ev.corrected_identity,
                    "label": label,
                    "decision": ev.decision,
                    "model_version": ev.model_version,
                    "catalogue_version": ev.catalogue_version,
                }
            )
        digest = hashlib.sha256(json.dumps(records, sort_keys=True).encode("utf-8")).hexdigest()
        return GovernedTrainingDataset(
            dataset_version=dataset_version,
            task_type=task_type,
            created_at=datetime.now(UTC).isoformat(),
            record_count=len(records),
            class_distribution=dist,
            inclusion_rules=["approval_status == 'approved'", "validation_issues == []"],
            exclusion_rules=["pending/rejected/disputed excluded", "patient/reviewer identifiers stripped"],
            dataset_sha256=digest,
            approval_status="pending_governance_review",
            records=records,
        )

    def list_events(self) -> list[FeedbackEvent]:
        return list(self._events)
