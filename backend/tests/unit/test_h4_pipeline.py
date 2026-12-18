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


def test_h4_error_audit_regressions_context_and_resolver(monkeypatch: pytest.MonkeyPatch) -> None:
    """Regression suite for 5-seed error-audit fixes: context synonyms, ML arbitration, combos, devices."""
    from types import SimpleNamespace
    import app.h4.resolver as res_mod

    ref = _sample_ref()
    for gname, brands in [
        ("naproxen", ("Naprosyn",)),
        ("eplerenone", ("Eptus",)),
        ("dabigatran", ("Pradaxa",)),
        ("montelukast", ("Montair",)),
        ("levocetirizine", ("Levocet",)),
        ("insulin isophane", ("Huminsulin",)),
        ("insulin regular", ("Actrapid",)),
    ]:
        ref.drugs[gname] = DrugRefEntry(
            drug_id=f"DG-{gname}",
            generic_name=gname,
            drug_class="Test",
            therapeutic_group="Test",
            duplicate_group="",
            common_brands=brands,
            pregnancy_category="C",
        )

    # Simulate an overconfident-on-wrong-drug ML fallback (0.72) trying to overwrite valid skeleton/fuzzy matches
    fake_ml = SimpleNamespace(
        predict=lambda _tok: SimpleNamespace(is_non_drug=False, generics=("pregabalin",), confidence=0.72)
    )
    monkeypatch.setattr(res_mod, "load_h4_ml_resolver", lambda artifact_path=None: fake_ml)

    resolver = H4MedicationResolver(ref)

    # 1. Unambiguous skeleton (T. Eptos -> eplerenone) and fuzzy (niroxen -> naproxen, Pracaa -> dabigatran)
    #    must NOT be overwritten by lower-confidence ML predictions.
    assert resolver.resolve_entry("T. Eptos 25 mg 0-0-1").generics == ("eplerenone",)
    assert resolver.resolve_entry("tab niroxen 500 sos").generics == ("naproxen",)
    assert resolver.resolve_entry("C. Pracaa 150 1-0-1 after food").generics == ("dabigatran",)

    # 2. Hyphenated combo with LC suffix must resolve to both montelukast + levocetirizine
    combo = resolver.resolve_entry("tab monteleukast-LC HS")
    assert combo.generics == ("levocetirizine", "montelukast")

    # 3. Medical consumables/devices must be treated as non-drug
    needle = resolver.resolve_entry("Insulin pen needles")
    assert needle.generics == ()
    assert needle.method == "non_drug"

    # 4. Clinical context extraction: heart failure, cirrhotic CLD, hypertension, dementia, allergy-linked asthma
    conds_hf = extract_active_conditions(
        "caridac failure; LVEF 30%; chronic hepatitis - cirrhotic; hypertensive; demntia",
        "ASA sensitive asthma",
        "N",
        ref,
    )
    assert {"heart_failure", "chronic_liver_disease", "hypertension", "dementia", "asthma", "nsaid_hypersensitivity"} <= conds_hf

    # Normal LVEF >= 45% must NOT falsely trigger heart_failure
    conds_normal_ef = extract_active_conditions("LVEF 60%; reactive airway disease", "NKDA", "N", ref)
    assert "heart_failure" not in conds_normal_ef
    assert "asthma" in conds_normal_ef


def test_h4_adversarial_edge_cases(monkeypatch: pytest.MonkeyPatch) -> None:
    """Group D adversarial regression: LASA, unsupported drugs, empty/malformed inputs, negation, uncertain identity."""
    from types import SimpleNamespace
    import app.h4.resolver as res_mod

    ref = _sample_ref()
    for gname, brands in [
        ("metoprolol", ("Betaloc",)),
        ("losartan", ("Losar",)),
        ("telmisartan", ("Telma",)),
        ("glimepiride", ("Amaryl",)),
        ("glibenclamide", ("Daonil",)),
    ]:
        ref.drugs[gname] = DrugRefEntry(
            drug_id=f"ADV-{gname}",
            generic_name=gname,
            drug_class="Test",
            therapeutic_group="Test",
            duplicate_group="",
            common_brands=brands,
            pregnancy_category="C",
        )

    # Low-confidence / uncertain ML prediction must NOT force a match on unknown tokens
    uncertain_ml = SimpleNamespace(
        predict=lambda _tok: SimpleNamespace(is_non_drug=False, generics=(), confidence=0.31)
    )
    monkeypatch.setattr(res_mod, "load_h4_ml_resolver", lambda artifact_path=None: uncertain_ml)
    resolver = H4MedicationResolver(ref)

    # Unsupported / uncertain / malformed inputs stay unresolved with empty generics
    for bad in ("UnknownMysteryDrug 500mg", "XYZ-999", "12345", "---", "Tab. (cont.)"):
        r = resolver.resolve_entry(bad)
        assert r.generics == ()
        assert r.method == "unresolved"

    # Empty medication lists produce zero entries and zero alerts
    assert resolver.split_entries("") == []
    assert resolver.split_entries("  ; ; \n ") == []
    assert evaluate_patient_h4(
        patient_id="ADV-EMPTY",
        entries=[],
        egfr=None,
        is_pregnant=False,
        active_conditions=set(),
        ref=ref,
    ) == []

    # LASA (look-alike, sound-alike) drugs resolve strictly to their own generic
    assert resolver.resolve_entry("Tab Metformin").generics == ("metformin",)
    assert resolver.resolve_entry("Tab Metoprolol").generics == ("metoprolol",)
    assert resolver.resolve_entry("Tab Losartan").generics == ("losartan",)
    assert resolver.resolve_entry("Tab Telmisartan").generics == ("telmisartan",)
    assert resolver.resolve_entry("Tab Glimepiride").generics == ("glimepiride",)
    assert resolver.resolve_entry("Tab Glibenclamide").generics == ("glibenclamide",)

    # Device consumables never resolve to active drugs
    for dev in ("Insulin pen needles", "5ml syringe", "Glucometer strips", "Lancet box"):
        d_res = resolver.resolve_entry(dev)
        assert d_res.generics == ()
        assert d_res.method == "non_drug"

    # Negated / missing allergies & negated diagnoses must not trigger false conditions
    conds_neg = extract_active_conditions(
        "No history of heart failure; ruled out asthma; negative for CKD",
        "NKDA; no known drug allergy",
        "N",
        ref,
    )
    assert conds_neg == set()

    # Duplicate ingredients across separate entries trigger duplicate_therapy; missing strength still works
    alerts_dup = evaluate_patient_h4(
        patient_id="ADV-DUP",
        entries=[resolver.resolve_entry("Tab Metformin"), resolver.resolve_entry("Glycomet OD")],
        egfr=None,
        is_pregnant=False,
        active_conditions=set(),
        ref=ref,
    )
    assert any(a.issue_type == "duplicate_therapy" and a.drugs_involved == "metformin" for a in alerts_dup)

    # Stop markers ([discont.], (withdrawn), omit) mark entry stopped while preserving resolved identity
    for stopped_tok in ("Tab Metformin 500 [discont.]", "Tab Metformin (withdrawn)", "omit Tab Metformin"):
        st = resolver.resolve_entry(stopped_tok)
        assert st.is_stopped is True
        assert st.generics == ("metformin",)

    # DCMP maps to heart_failure
    assert "heart_failure" in extract_active_conditions("DCMP; HTN", "NKDA", "N", ref)



