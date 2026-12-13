from __future__ import annotations

from pathlib import Path

from app.h4.context import extract_active_conditions
from app.h4.reference import (
    ComboBrandEntry,
    ConditionDef,
    ContraindicationEntry,
    DrugRefEntry,
    DuplicateGroupEntry,
    H4Reference,
    InteractionEntry,
    RenalRuleEntry,
)
from app.h4.resolver import H4MedicationResolver
from app.h4.safety import evaluate_patient_h4


def _sample_ref() -> H4Reference:
    ref = H4Reference()
    ref.drugs["paracetamol"] = DrugRefEntry(
        drug_id="D1",
        generic_name="paracetamol",
        drug_class="Analgesic",
        therapeutic_group="Pain",
        duplicate_group="analgesic",
        common_brands=("Dolo", "Crocin"),
        pregnancy_category="B",
    )
    ref.drugs["aceclofenac"] = DrugRefEntry(
        drug_id="D2",
        generic_name="aceclofenac",
        drug_class="NSAID",
        therapeutic_group="Pain",
        duplicate_group="nsaid",
        common_brands=("Hifenac",),
        pregnancy_category="C",
    )
    ref.drugs["ibuprofen"] = DrugRefEntry(
        drug_id="D3",
        generic_name="ibuprofen",
        drug_class="NSAID",
        therapeutic_group="Pain",
        duplicate_group="nsaid",
        common_brands=("Brufen",),
        pregnancy_category="C",
    )
    ref.drugs["metformin"] = DrugRefEntry(
        drug_id="D4",
        generic_name="metformin",
        drug_class="Biguanide",
        therapeutic_group="Diabetes",
        duplicate_group="biguanide",
        common_brands=("Glycomet",),
        pregnancy_category="B",
    )
    ref.drugs["atorvastatin"] = DrugRefEntry(
        drug_id="D5",
        generic_name="atorvastatin",
        drug_class="Statin",
        therapeutic_group="Lipid",
        duplicate_group="statin",
        common_brands=("Atorva",),
        pregnancy_category="X",
    )
    ref.combos.append(
        ComboBrandEntry(
            brand_name="Hifenac-P",
            strength_label="",
            generic_components=("aceclofenac", "paracetamol"),
        )
    )
    ref.interactions[("aceclofenac", "ibuprofen")] = InteractionEntry(
        drug_a="aceclofenac",
        drug_b="ibuprofen",
        severity="minor",
        mechanism_effect="Additive GI irritation",
        recommended_action="Avoid dual NSAIDs.",
    )
    ref.renal_rules["metformin"] = [
        RenalRuleEntry("metformin", 30, "contraindicated", "Stop metformin if eGFR < 30."),
        RenalRuleEntry("metformin", 45, "major", "Reduce metformin if eGFR < 45."),
    ]
    ref.duplicate_groups["nsaid"] = DuplicateGroupEntry(
        duplicate_group="nsaid",
        group_name="NSAIDs",
        severity="major",
        recommended_action="Avoid duplicate NSAIDs.",
        member_generics=("aceclofenac", "ibuprofen"),
    )
    ref.conditions["asthma"] = ConditionDef("asthma", "Asthma", "diagnosis", "Asthma", ("ba",))
    ref.contraindications["ibuprofen"] = [
        ContraindicationEntry("asthma", "Asthma", "ibuprofen", "major", "Bronchospasm risk", "Avoid NSAID.")
    ]
    return ref


def test_h4_resolver_and_context_negation() -> None:
    ref = _sample_ref()
    resolver = H4MedicationResolver(ref)

    assert resolver.resolve_entry("Tab Hifenac-P BD").generics == ("aceclofenac", "paracetamol")
    assert resolver.resolve_entry("T PCM 500 SOS").generics == ("paracetamol",)
    stopped = resolver.resolve_entry("Tab Brufen 400 - stopped")
    assert stopped.generics == ("ibuprofen",)
    assert stopped.is_stopped is True
    assert resolver.resolve_entry("BP charting").generics == ()

    active = extract_active_conditions("HTN; no h/o asthma; CKD ruled out", "NKDA", "Y", ref)
    assert "pregnancy" in active
    assert "asthma" not in active


def test_h4_safety_rules_and_minor_suppression() -> None:
    ref = _sample_ref()
    resolver = H4MedicationResolver(ref)
    entries = [
        resolver.resolve_entry("Tab Hifenac-P 1-0-1"),
        resolver.resolve_entry("Tab Dolo 650 SOS"),
        resolver.resolve_entry("Tab Glycomet 500 BD"),
        resolver.resolve_entry("Tab Atorva 10 HS"),
    ]
    alerts = evaluate_patient_h4(
        patient_id="P1",
        entries=entries,
        egfr=28.0,
        is_pregnant=True,
        active_conditions={"pregnancy"},
        ref=ref,
        suppress_minor=True,
    )
    by_type = {a.issue_type: a for a in alerts}
    assert by_type["duplicate_therapy"].severity == "major"
    assert by_type["duplicate_therapy"].drugs_involved == "paracetamol"
    assert by_type["renal_dose"].severity == "contraindicated"  # lowest threshold < 30 wins over < 45
    assert by_type["contraindication"].severity == "contraindicated"  # atorvastatin cat X in pregnancy


def test_h4_renal_strict_boundary_combo_isolation_and_allergies() -> None:
    ref = _sample_ref()
    ref.drugs["glimepiride"] = DrugRefEntry(
        drug_id="D6",
        generic_name="glimepiride",
        drug_class="Sulfonylurea",
        therapeutic_group="Diabetes",
        duplicate_group="su",
        common_brands=(),
        pregnancy_category="C",
    )
    ref.combos.append(
        ComboBrandEntry(
            brand_name="Glycomet-GP",
            strength_label="1",
            generic_components=("glimepiride", "metformin"),
        )
    )
    resolver = H4MedicationResolver(ref)

    # Glycomet-GP 1 resolves to both components; single combo entry does NOT self-duplicate
    combo_entry = resolver.resolve_entry("Tab Glycomet-GP 1 1-0-1")
    assert combo_entry.generics == ("glimepiride", "metformin")
    alerts_at_30 = evaluate_patient_h4(
        patient_id="P2",
        entries=[combo_entry],
        egfr=30.0,
        is_pregnant=False,
        active_conditions={"ckd"},
        ref=ref,
    )
    # eGFR == 30 is NOT < 30, so it hits the < 45 tier ('major'), never < 30 ('contraindicated')
    renal_30 = [a for a in alerts_at_30 if a.issue_type == "renal_dose"]
    assert len(renal_30) == 1
    assert renal_30[0].severity == "major"

    # Missing eGFR with 'ckd' text never triggers renal_dose
    alerts_missing_egfr = evaluate_patient_h4(
        patient_id="P3",
        entries=[combo_entry],
        egfr=None,
        is_pregnant=False,
        active_conditions={"ckd"},
        ref=ref,
    )
    assert [a for a in alerts_missing_egfr if a.issue_type == "renal_dose"] == []

    # Separate entries from same duplicate_group trigger group duplicate_therapy
    alerts_group_dup = evaluate_patient_h4(
        patient_id="P4",
        entries=[resolver.resolve_entry("Tab Hifenac 100"), resolver.resolve_entry("Tab Brufen 400")],
        egfr=None,
        is_pregnant=False,
        active_conditions=set(),
        ref=ref,
    )
    dups = [a for a in alerts_group_dup if a.issue_type == "duplicate_therapy"]
    assert len(dups) == 1
    assert dups[0].drugs_involved == "aceclofenac;ibuprofen"
    assert dups[0].severity == "major"

