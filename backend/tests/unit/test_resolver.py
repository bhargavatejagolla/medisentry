from pathlib import Path

import pytest

from app.domain.reference import ReferenceData, load_reference
from app.domain.schemas import PatientMedicationInput
from app.engine.resolver import MedicationResolver


@pytest.fixture(scope="module")
def ref() -> ReferenceData:
    return load_reference(Path(__file__).resolve().parents[2] / "data" / "reference")


def test_exact_generic(ref: ReferenceData) -> None:
    r = MedicationResolver(ref).resolve(
        PatientMedicationInput(original_name="Metformin"), 0
    )
    assert r.med_id == "MED001"
    assert r.method == "exact_generic"
    assert r.confidence == 1.0


def test_exact_brand(ref: ReferenceData) -> None:
    r = MedicationResolver(ref).resolve(
        PatientMedicationInput(original_name="Glucophage"), 0
    )
    assert r.med_id == "MED001"
    assert r.method == "exact_brand"


def test_exact_brand_with_strength(ref: ReferenceData) -> None:
    r = MedicationResolver(ref).resolve(
        PatientMedicationInput(original_name="Brufen 400mg"), 0
    )
    assert r.med_id == "MED003"
    assert r.method == "exact_brand"
    assert r.confidence == 1.0


def test_misspelled_generic(ref: ReferenceData) -> None:
    r = MedicationResolver(ref).resolve(
        PatientMedicationInput(original_name="Metfornin 500mg"), 0
    )
    assert r.med_id == "MED001"
    assert r.method in ("fuzzy", "phonetic")


def test_unresolvable(ref: ReferenceData) -> None:
    r = MedicationResolver(ref).resolve(
        PatientMedicationInput(original_name="ZzzUnknown"), 0
    )
    assert r.med_id is None
