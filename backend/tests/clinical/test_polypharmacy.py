from pathlib import Path

import pytest

from app.domain.reference import ReferenceData, load_reference
from app.domain.schemas import Patient, PatientMedicationInput
from app.engine.pipeline import run_assessment


@pytest.fixture(scope="module")
def ref() -> ReferenceData:
    return load_reference(Path(__file__).resolve().parents[2] / "data" / "reference")


def _p(meds: list[str], age: int | None = None, egfr: float | None = None) -> Patient:
    return Patient(
        age=age,
        egfr=egfr,
        medications=[PatientMedicationInput(original_name=m) for m in meds],
    )


def test_not_polypharmacy_below_threshold(ref: ReferenceData) -> None:
    p = _p(["Metformin", "Lisinopril"], age=40)
    r = run_assessment(p, ref)
    assert r.polypharmacy_review is None


def test_polypharmacy_eight_active_meds(ref: ReferenceData) -> None:
    meds = [
        "Metformin",
        "Warfarin",
        "Ibuprofen",
        "Aspirin",
        "Lisinopril",
        "Atorvastatin",
        "Omeprazole",
        "Paracetamol",
    ]
    p = _p(meds, age=40, egfr=80)
    r = run_assessment(p, ref)
    assert r.polypharmacy_review is not None
    assert r.polypharmacy_review.is_polypharmacy
    assert r.polypharmacy_review.active_medication_count == 8
    assert len(r.polypharmacy_review.reasoning_chain) >= 3


def test_elderly_threshold_at_five_meds(ref: ReferenceData) -> None:
    meds = ["Metformin", "Warfarin", "Ibuprofen", "Lisinopril", "Atorvastatin"]
    p = _p(meds, age=68, egfr=80)
    r = run_assessment(p, ref)
    assert r.polypharmacy_review is not None
    assert r.polypharmacy_review.age_at_risk


def test_duplicate_class_surfaces_candidates(ref: ReferenceData) -> None:
    meds = [
        "Metformin",
        "Glucophage",
        "Warfarin",
        "Ibuprofen",
        "Lisinopril",
        "Atorvastatin",
        "Omeprazole",
        "Paracetamol",
    ]
    p = _p(meds, age=70, egfr=80)
    r = run_assessment(p, ref)
    assert r.polypharmacy_review is not None
    assert r.polypharmacy_review.duplicate_class_groups
    cats = {c.category for c in r.polypharmacy_review.deprescribing_candidates}
    assert "duplicate_class" in cats


def test_renal_concern_surfaces_candidate(ref: ReferenceData) -> None:
    meds = [
        "Metformin",
        "Warfarin",
        "Ibuprofen",
        "Aspirin",
        "Lisinopril",
        "Atorvastatin",
        "Omeprazole",
        "Paracetamol",
    ]
    p = _p(meds, age=70, egfr=25)
    r = run_assessment(p, ref)
    assert r.polypharmacy_review is not None
    cats = {c.category for c in r.polypharmacy_review.deprescribing_candidates}
    assert "renal_concern" in cats


def test_disclaimer_is_present(ref: ReferenceData) -> None:
    meds = [
        "Metformin",
        "Warfarin",
        "Ibuprofen",
        "Aspirin",
        "Lisinopril",
        "Atorvastatin",
        "Omeprazole",
        "Paracetamol",
    ]
    p = _p(meds, age=70, egfr=80)
    r = run_assessment(p, ref)
    assert r.polypharmacy_review is not None
    assert "not a deprescribing recommendation" in r.polypharmacy_review.disclaimer


def test_no_specific_medication_is_recommended_for_stopping(
    ref: ReferenceData,
) -> None:
    """Guard against the system ever phrasing a candidate as 'should stop'."""
    meds = [
        "Metformin",
        "Warfarin",
        "Ibuprofen",
        "Aspirin",
        "Lisinopril",
        "Atorvastatin",
        "Omeprazole",
        "Paracetamol",
    ]
    p = _p(meds, age=70, egfr=80)
    r = run_assessment(p, ref)
    assert r.polypharmacy_review is not None
    for c in r.polypharmacy_review.deprescribing_candidates:
        assert "stop" not in c.evidence.lower()
        assert "discontinue" not in c.evidence.lower()
        assert "should" not in c.evidence.lower()
