from __future__ import annotations

from datetime import date
from typing import Any
from uuid import UUID, uuid4

from pydantic import BaseModel, Field

from .enums import IssueType, MedSource, MedStatus, Severity

# ---------- Reference schemas (loaded from provided data) ----------


class MedicationReference(BaseModel):
    med_id: str
    generic_name: str
    drug_class: str | None = None
    brands: list[str] = Field(default_factory=list)
    renal_adjustment_flag: bool = False
    pregnancy_category: str | None = None


class InteractionRule(BaseModel):
    rule_id: str
    med_a_id: str
    med_b_id: str
    severity: Severity
    reference_version: str = "v1"
    description: str | None = None
    suggested_action: str | None = None


class RenalRule(BaseModel):
    rule_id: str
    med_id: str
    egfr_threshold: float
    severity: Severity
    reference_version: str = "v1"
    suggested_action: str | None = None


class ContraindicationRule(BaseModel):
    rule_id: str
    med_id: str
    condition: str  # e.g. "pregnancy"
    severity: Severity
    reference_version: str = "v1"
    suggested_action: str | None = None


# ---------- Patient input schemas ----------


class PatientMedicationInput(BaseModel):
    original_name: str
    strength: str | None = None
    dose: str | None = None
    route: str | None = None
    frequency: str | None = None
    start_date: date | None = None
    end_date: date | None = None
    status: MedStatus = MedStatus.UNKNOWN
    source: MedSource = MedSource.PATIENT
    verified: bool = False


class Patient(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    age: int | None = None
    weight_kg: float | None = None
    egfr: float | None = None
    pregnant: bool = False
    diagnoses: list[str] = Field(default_factory=list)
    medications: list[PatientMedicationInput] = Field(default_factory=list)


# ---------- Engine output schemas ----------


class Candidate(BaseModel):
    med_id: str
    generic_name: str
    raw_score: float  # 0..100 from RapidFuzz
    confidence: float  # 0..1 computed


class ResolvedMedication(BaseModel):
    input_index: int
    original_name: str
    med_id: str | None = None
    generic_name: str | None = None
    confidence: float = 0.0
    candidates: list[Candidate] = Field(default_factory=list)
    ambiguity: bool = False
    method: str = "unresolved"  # exact_generic | exact_brand | fuzzy | phonetic | unresolved


class Alert(BaseModel):
    alert_id: str = Field(default_factory=lambda: str(uuid4()))
    issue_type: IssueType
    severity: Severity
    rule_id: str
    reference_version: str
    med_ids: list[str]
    med_names: list[str]
    match_confidences: list[float]
    uncertainty: bool = False
    patient_context_used: dict[str, Any] = Field(default_factory=dict)
    suggested_action: str
    limitations: str = ""
    score: float = 0.0

    # Explainability fields (populated by explainer)
    title: str = ""
    reasoning: dict[str, Any] = Field(default_factory=dict)


class AssessmentSummary(BaseModel):
    total_medications: int = 0
    total_alerts: int = 0
    high: int = 0
    moderate: int = 0
    low: int = 0
    review_recommended: int = 0
    unresolved_medications: int = 0


class AssessmentResponse(BaseModel):
    assessment_id: str = Field(default_factory=lambda: str(uuid4()))
    patient_id: str
    reference_version: str
    alerts: list[Alert]
    unresolved_medications: list[ResolvedMedication]
    disclaimer: str = (
        "Decision support only. A qualified clinician must assess every finding."
    )
    no_issue_statement: str = (
        "No issue was found in what this system saw. "
        "The medication list may be incomplete."
    )
    summary: AssessmentSummary
