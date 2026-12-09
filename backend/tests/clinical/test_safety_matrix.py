from pathlib import Path
from typing import Any

import pytest

from app.domain.enums import MedStatus, Severity
from app.domain.reference import ReferenceData, load_reference
from app.domain.schemas import Patient, PatientMedicationInput
from app.engine.pipeline import run_assessment


@pytest.fixture(scope="module")
def ref() -> ReferenceData:
    return load_reference(Path(__file__).resolve().parents[2] / "data" / "reference")


def _patient(**kwargs: Any) -> Patient:
    return Patient(**kwargs)


def _med(
    name: str,
    status: MedStatus = MedStatus.ACTIVE,
    strength: str | None = None,
) -> PatientMedicationInput:
    return PatientMedicationInput(
        original_name=name, status=status, strength=strength
    )


def test_unresolved_identity_does_not_disappear(ref: ReferenceData) -> None:
    p = _patient(medications=[_med("ZzzUnknown"), _med("Warf"), _med("Brufen")])
    resp = run_assessment(p, ref)
    assert resp.summary.unresolved_medications >= 1
    assert any(a.issue_type.value == "interaction" for a in resp.alerts)


def test_incorrect_brand_does_not_create_false_alert(ref: ReferenceData) -> None:
    p = _patient(medications=[_med("Warf"), _med("Brufen")])
    resp = run_assessment(p, ref)
    ints = [a for a in resp.alerts if a.issue_type.value == "interaction"]
    assert any(a.rule_id == "INT001" for a in ints)


def test_missing_egfr_does_not_crash_renal_check(ref: ReferenceData) -> None:
    p = _patient(egfr=None, medications=[_med("Metformin")])
    resp = run_assessment(p, ref)
    assert resp.summary.total_medications == 1


def test_missing_medication_status_defaults_safely(ref: ReferenceData) -> None:
    p = _patient(medications=[PatientMedicationInput(original_name="Metformin")])
    resp = run_assessment(p, ref)
    assert resp.summary.total_medications == 1


def test_conflicting_strengths_flagged(ref: ReferenceData) -> None:
    p = _patient(
        medications=[
            _med("Metformin", strength="500mg"),
            _med("Glucophage", strength="1000mg"),
        ]
    )
    resp = run_assessment(p, ref)
    assert any(a.rule_id == "conflicting_strengths" for a in resp.alerts)


def test_serious_alert_with_uncertain_match_is_visible(ref: ReferenceData) -> None:
    p = _patient(medications=[_med("Warfarin"), _med("Brufen 400mg")])
    resp = run_assessment(p, ref)
    high = [a for a in resp.alerts if a.severity == Severity.HIGH]
    assert len(high) >= 1


def test_no_issue_message_never_claims_safe(ref: ReferenceData) -> None:
    p = _patient(medications=[_med("Paracetamol")])
    resp = run_assessment(p, ref)
    assert "No issue was found" in resp.no_issue_statement
    assert "safe" not in resp.no_issue_statement.lower()


def test_pregnancy_contraindication_fires(ref: ReferenceData) -> None:
    p = _patient(pregnant=True, medications=[_med("Warfarin")])
    resp = run_assessment(p, ref)
    assert any(a.issue_type.value == "contraindication" for a in resp.alerts)


def test_renal_flag_without_rule_is_review_recommended(ref: ReferenceData) -> None:
    # Ibuprofen has renal_adjustment_flag=true but no explicit renal_rules.csv row
    p = _patient(egfr=45, medications=[_med("Ibuprofen")])
    resp = run_assessment(p, ref)
    renal = [a for a in resp.alerts if a.issue_type.value == "renal"]
    assert len(renal) >= 1
    assert renal[0].severity == Severity.REVIEW_RECOMMENDED
