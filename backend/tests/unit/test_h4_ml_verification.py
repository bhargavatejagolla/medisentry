"""Verification suite for the HC-04 ML + Deterministic Hybrid Pipeline.

Covers:
1. STOP / discontinued / hold medication exclusion from active safety alerts.
2. Combination-brand & slash/hyphen resolution without over-splitting single brands.
3. Full audit of submission/H4_resolution.csv and submission/H4_predictions.csv.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from app.h4.reference import load_h4_reference
from app.h4.resolver import H4MedicationResolver
from app.h4.safety import evaluate_patient_h4

ROOT_DIR = Path(__file__).resolve().parents[3]
DATA_DIR = ROOT_DIR / "dataset" / "new" / "H4_Medication_Safety_Checker" / "data"
SUB_DIR = ROOT_DIR / "submission"


def test_h4_stopped_medications_excluded_from_active_alerts() -> None:
    ref = load_h4_reference(DATA_DIR)
    resolver = H4MedicationResolver(ref)

    stopped_cases = [
        ("STOP syr Potklor 15 ml 10ml HS", "potassium chloride"),
        ("x Brufen 400 PRN stopped", "ibuprofen"),
        ("Tab Daonil 2.5 mg od (stop)", "glibenclamide"),
        ("T Nucoxia 60 mg SOS -- D/C", "etoricoxib"),
        ("Tab. atenolol od - hold, not taking", "atenolol"),
    ]
    resolved = []
    for raw, expected_gen in stopped_cases:
        r = resolver.resolve_entry(raw)
        assert r.is_stopped is True, f"Expected is_stopped=True for {raw!r}"
        assert expected_gen in r.generics, f"Expected {expected_gen!r} in {r.generics} for {raw!r}"
        resolved.append(r)

    # Combine with active Warfarin: stopped Ibuprofen/Etoricoxib MUST NOT trigger active alerts
    active_warfarin = resolver.resolve_entry("Tab Warfarin 5mg OD")
    alerts = evaluate_patient_h4(
        patient_id="TEST-STOP",
        entries=[active_warfarin, *resolved],
        egfr=25.0,
        is_pregnant=True,
        active_conditions={"peptic_ulcer"},
        ref=ref,
    )
    assert not any("ibuprofen" in a.drugs_involved for a in alerts)
    assert not any("etoricoxib" in a.drugs_involved for a in alerts)


def test_h4_combination_and_hyphenated_brand_resolution() -> None:
    ref = load_h4_reference(DATA_DIR)
    resolver = H4MedicationResolver(ref)

    cases = [
        ("Tab Glycomet-GP 1 OD", ("glimepiride", "metformin")),
        ("MDI budesonide/formoterol BD", ("budesonide", "formoterol")),
        ("tab carbidopa-levodopa 1-0-1", ("carbidopa", "levodopa")),
        ("Tab L-Thyroxine 50mcg OD", ("levothyroxine",)),
        ("T Arikipt OD night", ("donepezil",)),
        ("Plenty of oral fluids", ()),
    ]
    for raw, expected in cases:
        r = resolver.resolve_entry(raw)
        assert tuple(sorted(r.generics)) == tuple(sorted(expected)), f"{raw!r} -> {r.generics}, expected {expected}"


def test_h4_test_submission_schema_and_integrity() -> None:
    pred_path = SUB_DIR / "H4_predictions.csv"
    res_path = SUB_DIR / "H4_resolution.csv"
    test_path = DATA_DIR / "patients_test.csv"
    if not pred_path.exists() or not res_path.exists():
        return

    ref = load_h4_reference(DATA_DIR)
    valid_generics = set(ref.drugs.keys())

    df_test = pd.read_csv(test_path, dtype=str, keep_default_na=False)
    df_res = pd.read_csv(res_path, dtype=str, keep_default_na=False)
    df_pred = pd.read_csv(pred_path, dtype=str, keep_default_na=False)

    assert list(df_res.columns) == ["patient_id", "written_token", "resolved_generic"]
    assert list(df_pred.columns) == [
        "patient_id", "issue_type", "severity", "drugs_involved", "suggested_action", "confidence"
    ]

    # Exact entry count parity with patients_test.csv
    expected_entries = sum(len(H4MedicationResolver.split_entries(m)) for m in df_test["medication_list"])
    assert len(df_res) == expected_entries

    # Every resolved_generic token must be valid or empty
    for g_str in df_res["resolved_generic"]:
        if g_str.strip():
            for g in g_str.split(";"):
                assert g.strip().lower() in valid_generics, f"Invalid generic in submission: {g!r}"

    # No duplicate alerts & valid confidence/severity/actions
    seen_alerts: set[tuple[str, str, frozenset[str]]] = set()
    valid_types = {"interaction", "duplicate_therapy", "renal_dose", "contraindication"}
    valid_sevs = {"contraindicated", "major", "moderate", "minor"}
    for _, row in df_pred.iterrows():
        assert row["issue_type"] in valid_types
        assert row["severity"] in valid_sevs
        assert row["suggested_action"].strip()
        conf = float(row["confidence"])
        assert 0.0 <= conf <= 1.0
        key = (
            row["patient_id"].strip().upper(),
            row["issue_type"],
            frozenset(d.strip().lower() for d in row["drugs_involved"].split(";") if d.strip()),
        )
        assert key not in seen_alerts, f"Duplicate alert in submission: {key}"
        seen_alerts.add(key)
