"""Phase 5.4 — Patient-Specific Clinical Context Engine."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime, timedelta
import json
from typing import Any

from sqlalchemy.orm import Session

from app.db.models.patient import (
    ClinicalObservationRow,
    PatientAllergyRow,
    PatientConditionRow,
    PatientRow,
)

DEFAULT_STALE_OBSERVATION_DAYS = 90


@dataclass(frozen=True, slots=True)
class ContextDemographics:
    patient_id: str
    age: int | None
    weight_kg: float | None
    egfr: float | None
    pregnant: bool
    pregnancy_status: str  # unknown | pregnant | not_pregnant | not_applicable


@dataclass(frozen=True, slots=True)
class ContextAllergy:
    allergy_id: str
    substance: str
    reaction: str | None
    severity: str
    clinical_status: str
    verification_status: str
    source: str


@dataclass(frozen=True, slots=True)
class ContextDiagnosis:
    condition_id: str | None
    condition_name: str
    clinical_status: str
    verification_status: str
    source: str


@dataclass(frozen=True, slots=True)
class ContextObservation:
    observation_id: str
    observation_type: str
    value_numeric: float | None
    value_text: str | None
    unit: str | None
    observed_at: str
    age_days: int
    is_stale: bool
    source: str
    verification_status: str


@dataclass(frozen=True, slots=True)
class ContextMedicationSummary:
    active_count: int
    on_hold_count: int
    unknown_status_count: int
    discontinued_count: int
    historical_count: int


@dataclass(frozen=True, slots=True)
class ContextDataQuality:
    missing_context: tuple[str, ...] = ()
    stale_observations: tuple[str, ...] = ()
    contradictory_information: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ClinicalPatientContext:
    demographics: ContextDemographics
    allergy_status: str  # unknown | no_known_allergies | known_allergies
    active_allergies: tuple[ContextAllergy, ...]
    inactive_or_unconfirmed_allergies: tuple[ContextAllergy, ...]
    active_diagnoses: tuple[ContextDiagnosis, ...]
    unconfirmed_diagnoses: tuple[ContextDiagnosis, ...]
    inactive_or_resolved_diagnoses: tuple[ContextDiagnosis, ...]
    observations: tuple[ContextObservation, ...]
    medications: ContextMedicationSummary
    data_quality: ContextDataQuality
    context_built_at: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _compute_age(dob: date | None, explicit_age: int | None, today: date) -> int | None:
    if explicit_age is not None:
        return explicit_age
    if dob is None:
        return None
    return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def build_clinical_patient_context(
    db: Session,
    patient_row: PatientRow,
    *,
    stale_days: int = DEFAULT_STALE_OBSERVATION_DAYS,
    reference_time: datetime | None = None,
) -> ClinicalPatientContext:
    """Assemble an explicit, uncertainty-aware clinical context for a patient."""
    now = _ensure_utc(reference_time) if reference_time else datetime.now(UTC)
    today = now.date()

    # 1. Observations & staleness
    raw_obs = sorted(
        list(patient_row.observations),
        key=lambda o: _ensure_utc(o.observed_at),
        reverse=True,
    )
    obs_items: list[ContextObservation] = []
    stale_notes: list[str] = []
    latest_obs_by_type: dict[str, ClinicalObservationRow] = {}
    for o in raw_obs:
        otype = o.observation_type.strip().lower()
        obs_dt = _ensure_utc(o.observed_at)
        age_days = max(0, int((now - obs_dt).total_seconds() // 86400))
        is_stale = (now - obs_dt) > timedelta(days=stale_days)
        # Patient-submitted measurements remain visible in the longitudinal
        # record, but are not used as dosing/renal-demographic inputs until a
        # clinician or pharmacist records a clinical measurement.
        if otype not in latest_obs_by_type and (o.source != "patient_reported" or o.verification_status == "confirmed"):
            latest_obs_by_type[otype] = o
            if is_stale:
                stale_notes.append(
                    f"{otype} observed {obs_dt.date().isoformat()} ({age_days}d old; >{stale_days}d threshold)"
                )
        obs_items.append(
            ContextObservation(
                observation_id=str(o.id),
                observation_type=otype,
                value_numeric=o.value_numeric,
                value_text=o.value_text,
                unit=o.unit,
                observed_at=obs_dt.isoformat(),
                age_days=age_days,
                is_stale=is_stale,
                source=o.source,
                verification_status=o.verification_status,
            )
        )

    # 2. Demographics (prefer latest observation for egfr/weight when available)
    age = _compute_age(patient_row.date_of_birth, patient_row.age, today)
    latest_egfr_obs = latest_obs_by_type.get("egfr")
    latest_weight_obs = latest_obs_by_type.get("weight") or latest_obs_by_type.get("weight_kg")

    egfr = (
        latest_egfr_obs.value_numeric
        if latest_egfr_obs is not None and latest_egfr_obs.value_numeric is not None
        else patient_row.egfr
    )
    weight_kg = (
        latest_weight_obs.value_numeric
        if latest_weight_obs is not None and latest_weight_obs.value_numeric is not None
        else patient_row.weight_kg
    )
    pregnancy_status = (patient_row.pregnancy_status or "unknown").strip().lower()
    if pregnancy_status == "unknown" and patient_row.pregnant:
        pregnancy_status = "pregnant"

    demographics = ContextDemographics(
        patient_id=str(patient_row.id),
        age=age,
        weight_kg=weight_kg,
        egfr=egfr,
        pregnant=bool(patient_row.pregnant or pregnancy_status == "pregnant"),
        pregnancy_status=pregnancy_status,
    )

    # 3. Allergies (unknown != no_known_allergies)
    active_allergies: list[ContextAllergy] = []
    inactive_allergies: list[ContextAllergy] = []
    for a in patient_row.allergies:
        item = ContextAllergy(
            allergy_id=str(a.id),
            substance=a.substance,
            reaction=a.reaction,
            severity=a.severity,
            clinical_status=a.clinical_status,
            verification_status=a.verification_status,
            source=a.source,
        )
        if a.clinical_status == "active" and a.verification_status != "refuted":
            active_allergies.append(item)
        else:
            inactive_allergies.append(item)

    allergy_status = (patient_row.allergy_status or "unknown").strip().lower()

    # 4. Diagnoses / conditions (inactive/resolved separated from active)
    active_dx: list[ContextDiagnosis] = []
    unconfirmed_dx: list[ContextDiagnosis] = []
    inactive_dx: list[ContextDiagnosis] = []
    seen_dx_names: set[str] = set()
    for c in patient_row.conditions:
        dx = ContextDiagnosis(
            condition_id=str(c.id),
            condition_name=c.condition_name,
            clinical_status=c.clinical_status,
            verification_status=c.verification_status,
            source=c.source,
        )
        seen_dx_names.add(c.condition_name.strip().lower())
        if c.clinical_status == "active" and c.verification_status == "confirmed":
            active_dx.append(dx)
        elif c.clinical_status == "active" and c.verification_status in ("unconfirmed", "unknown"):
            unconfirmed_dx.append(dx)
        else:
            inactive_dx.append(dx)

    for legacy_name in json.loads(patient_row.diagnoses_json or "[]"):
        if isinstance(legacy_name, str) and legacy_name.strip():
            norm_dx = legacy_name.strip().lower()
            if norm_dx not in seen_dx_names:
                seen_dx_names.add(norm_dx)
                unconfirmed_dx.append(
                    ContextDiagnosis(
                        condition_id=None,
                        condition_name=legacy_name.strip(),
                        clinical_status="active",
                        verification_status="unconfirmed",
                        source="patient_diagnoses_json",
                    )
                )

    # 5. Medication status summary
    meds = list(patient_row.medications)
    med_summary = ContextMedicationSummary(
        active_count=sum(1 for m in meds if m.status == "active"),
        on_hold_count=sum(1 for m in meds if m.status == "on_hold"),
        unknown_status_count=sum(1 for m in meds if m.status == "unknown"),
        discontinued_count=sum(1 for m in meds if m.status == "discontinued"),
        historical_count=sum(1 for m in meds if m.status == "historical"),
    )

    # 6. Data quality: missing, stale, contradictory
    missing: list[str] = []
    if age is None:
        missing.append("age")
    if weight_kg is None:
        missing.append("weight_kg")
    if egfr is None:
        missing.append("egfr")
    if pregnancy_status == "unknown":
        missing.append("pregnancy_status")
    if allergy_status == "unknown":
        missing.append("allergy_status")

    contradictions: list[str] = []
    if allergy_status == "no_known_allergies" and active_allergies:
        contradictions.append(
            "Patient allergy_status is 'no_known_allergies' but active allergy records exist."
        )
    if patient_row.pregnant and patient_row.pregnancy_status in ("not_pregnant", "not_applicable"):
        contradictions.append(
            f"Patient pregnant flag is true while pregnancy_status is '{patient_row.pregnancy_status}'."
        )
    if (
        patient_row.egfr is not None
        and latest_egfr_obs is not None
        and latest_egfr_obs.value_numeric is not None
        and patient_row.egfr > 0
        and abs(patient_row.egfr - latest_egfr_obs.value_numeric) / patient_row.egfr > 0.2
    ):
        contradictions.append(
            f"Patient baseline eGFR ({patient_row.egfr}) differs >20% from latest eGFR observation ({latest_egfr_obs.value_numeric})."
        )

    return ClinicalPatientContext(
        demographics=demographics,
        allergy_status=allergy_status,
        active_allergies=tuple(active_allergies),
        inactive_or_unconfirmed_allergies=tuple(inactive_allergies),
        active_diagnoses=tuple(active_dx),
        unconfirmed_diagnoses=tuple(unconfirmed_dx),
        inactive_or_resolved_diagnoses=tuple(inactive_dx),
        observations=tuple(obs_items),
        medications=med_summary,
        data_quality=ContextDataQuality(
            missing_context=tuple(missing),
            stale_observations=tuple(stale_notes),
            contradictory_information=tuple(contradictions),
        ),
        context_built_at=now.isoformat(),
    )
