from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

FieldReviewState = Literal[
    "pending",
    "accepted",
    "corrected",
    "unreadable",
    "missing",
    "not_applicable",
    "rejected",
]

REVIEWABLE_FIELDS = frozenset(
    {
        "medication_name",
        "strength",
        "dosage_form",
        "route",
        "dose",
        "frequency",
        "duration",
        "instructions",
    }
)


class FieldReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    state: FieldReviewState
    value: str | None = Field(default=None, max_length=1000)
    reason: str | None = Field(default=None, max_length=1000)
    expected_event_version: int | None = Field(default=None, ge=0)
    expected_extraction_version: int | None = Field(default=None, ge=1)
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=128)


class CandidateReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["select", "reject", "mark_unresolved"]
    target_type: str | None = Field(default=None, max_length=32)
    target_id: str | None = Field(default=None, max_length=64)
    reason: str | None = Field(default=None, max_length=1000)
    expected_event_version: int | None = Field(default=None, ge=0)
    expected_extraction_version: int | None = Field(default=None, ge=1)
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=128)


class DraftDecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["approved", "rejected", "needs_clarification", "unresolved"]
    reason: str | None = Field(default=None, max_length=1000)
    override_incomplete: bool = False
    expected_event_version: int | None = Field(default=None, ge=0)
    expected_extraction_version: int | None = Field(default=None, ge=1)
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=128)


class PrescriptionVerificationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["approved", "rejected", "needs_reupload"]
    patient_identity_confirmed: bool = False
    apply_reconciliation: bool = False
    notes: str | None = Field(default=None, max_length=2000)
    expected_event_version: int | None = Field(default=None, ge=0)
    expected_extraction_version: int | None = Field(default=None, ge=1)
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=128)
