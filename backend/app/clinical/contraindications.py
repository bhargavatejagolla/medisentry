"""Phase 5.6 — Patient-Specific Contraindication Intelligence (Allergy, Pregnancy, Age/Weight, Condition)."""
from __future__ import annotations

import re
from dataclasses import dataclass

from app.db.models.medication import PatientMedicationRow

from .context import ClinicalPatientContext
from .contracts import ExpandedMedication, UnifiedClinicalFinding

_RULE_VERSION = "5.6.0"
_STRENGTH_MG_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(mg|mcg|g)\b", re.IGNORECASE)
_FREQ_MULTIPLIER: dict[str, float] = {
    "od": 1.0, "once daily": 1.0, "qd": 1.0, "hs": 1.0,
    "bd": 2.0, "bid": 2.0, "twice daily": 2.0,
    "tds": 3.0, "tid": 3.0, "thrice daily": 3.0,
    "qid": 4.0, "four times daily": 4.0,
}

# Explicit class/cross-reactivity maps (only clinically established relationships)
_ALLERGY_CLASS_MEMBERS: dict[str, tuple[str, ...]] = {
    "penicillin": ("penicillin", "amoxicillin", "ampicillin", "piperacillin", "cloxacillin"),
}
_CROSS_REACTIVITY: dict[str, tuple[tuple[str, ...], str]] = {
    "penicillin": (
        ("cephalexin", "cefixime", "ceftriaxone", "cefuroxime"),
        "Beta-lactam cross-reactivity risk with penicillin allergy (low for 3rd-gen cephalosporins; avoid if history of severe anaphylaxis/SJS).",
    ),
    "amoxicillin": (
        ("cephalexin", "cefixime", "ceftriaxone", "cefuroxime"),
        "Beta-lactam cross-reactivity risk with aminopenicillin allergy; verify reaction severity before use.",
    ),
    "aspirin": (
        ("ibuprofen", "diclofenac", "naproxen", "ketorolac"),
        "Potential COX-1 NSAID cross-sensitivity in patients with aspirin-exacerbated respiratory disease or urticaria; verify reaction phenotype.",
    ),
}

# Pregnancy teratogenicity / fetal risk rules
_PREGNANCY_RISK: dict[str, tuple[str, str, bool]] = {
    "warfarin": ("high", "Crosses placenta; teratogenic (warfarin embryopathy) and fetal haemorrhage risk.", True),
    "methotrexate": ("high", "Potent teratogen and abortifacient; strictly contraindicated in pregnancy.", True),
    "isotretinoin": ("high", "Severe teratogen; strictly contraindicated in pregnancy.", True),
    "valproate": ("high", "High risk of neural tube defects and neurodevelopmental impairment.", True),
    "atorvastatin": ("high", "Statins are generally contraindicated/avoided in pregnancy due to fetal cholesterol synthesis effects.", False),
    "simvastatin": ("high", "Statins are generally contraindicated/avoided in pregnancy.", False),
    "rosuvastatin": ("high", "Statins are generally contraindicated/avoided in pregnancy.", False),
    "enalapril": ("high", "ACE inhibitors cause fetal renal dysplasia, oligohydramnios, and neonatal anuria (2nd/3rd trimester).", False),
    "ramipril": ("high", "ACE inhibitors are contraindicated in pregnancy.", False),
    "losartan": ("high", "ARBs cause fetal renal toxicity and oligohydramnios in pregnancy.", False),
    "telmisartan": ("high", "ARBs are contraindicated in pregnancy.", False),
    "ibuprofen": ("moderate", "Avoid NSAIDs from 20 weeks gestation (fetal renal dysfunction) and 3rd trimester (premature ductus arteriosus closure).", False),
}

# Drug-condition contraindications (matched against active_diagnoses substrings)
_CONDITION_RULES: tuple[tuple[str, tuple[str, ...], str, str, str], ...] = (
    ("ibuprofen", ("peptic ulcer", "gi bleed", "gastrointestinal bleed", "heart failure"), "high", "COND-NSAID-GI-HF", "Avoid systemic NSAIDs in active peptic ulcer/GI bleeding or decompensated heart failure."),
    ("diclofenac", ("peptic ulcer", "gi bleed", "gastrointestinal bleed", "heart failure"), "high", "COND-NSAID-GI-HF", "Avoid systemic NSAIDs in active peptic ulcer/GI bleeding or heart failure."),
    ("naproxen", ("peptic ulcer", "gi bleed", "gastrointestinal bleed", "heart failure"), "high", "COND-NSAID-GI-HF", "Avoid systemic NSAIDs in active peptic ulcer/GI bleeding or heart failure."),
    ("propranolol", ("asthma", "bronchospasm"), "high", "COND-NONSEL-BB-ASTHMA", "Non-selective beta-blockers (propranolol) can precipitate severe bronchospasm in active asthma."),
    ("atenolol", ("asthma", "bradycardia", "heart block"), "moderate", "COND-BB-ASTHMA-CONDUCTION", "Beta-blockers require caution in active asthma and are contraindicated in severe bradycardia/heart block."),
    ("metformin", ("metabolic acidosis", "lactic acidosis", "hepatic failure"), "high", "COND-METFORMIN-ACIDOSIS", "Metformin is contraindicated in active metabolic/lactic acidosis or severe hepatic failure."),
    ("spironolactone", ("hyperkalaemia", "hyperkalemia", "addison"), "high", "COND-SPIRO-HYPERK", "Spironolactone is contraindicated in active hyperkalaemia."),
)

# Age rules
_PEDIATRIC_RULES: dict[str, tuple[int, str, str, str]] = {
    "aspirin": (16, "high", "AGE-PED-ASPIRIN-REYE", "Avoid aspirin in children/adolescents <16 years due to Reye's syndrome risk (unless Kawasaki disease)."),
    "ciprofloxacin": (18, "moderate", "AGE-PED-FQ", "Fluoroquinolones are generally avoided in <18 years due to arthropathy/tendon risk unless no alternative."),
    "codeine": (12, "high", "AGE-PED-CODEINE", "Codeine is contraindicated in children <12 years due to ultra-rapid CYP2D6 respiratory depression risk."),
}
_GERIATRIC_BEERS: dict[str, tuple[str, str]] = {
    "amitriptyline": ("AGE-GER-BEERS-TCA", "Strong anticholinergic/sedative burden in adults >=65 years (falls, delirium, urinary retention); consider safer alternatives."),
    "diazepam": ("AGE-GER-BEERS-BENZO", "Long-acting benzodiazepine in adults >=65 years increases fall, fracture, and cognitive impairment risk."),
    "diphenhydramine": ("AGE-GER-BEERS-ANTIHIST", "First-generation antihistamine in adults >=65 years carries high anticholinergic/delirium risk."),
}


def _extract_mg(text: str | None) -> float | None:
    if not text:
        return None
    m = _STRENGTH_MG_RE.search(text)
    if not m:
        return None
    val = float(m.group(1))
    unit = m.group(2).lower()
    if unit == "g":
        return val * 1000.0
    if unit == "mcg":
        return val / 1000.0
    return val


def _parse_freq(freq: str | None) -> float | None:
    if not freq:
        return None
    f = " ".join(freq.strip().lower().split())
    return _FREQ_MULTIPLIER.get(f)


def evaluate_patient_contraindications(
    context: ClinicalPatientContext,
    expanded_meds: list[ExpandedMedication],
    *,
    med_rows: list[PatientMedicationRow] | None = None,
) -> list[UnifiedClinicalFinding]:
    """Evaluate allergy, cross-reactivity, pregnancy, age/weight, and active-condition contraindications."""
    rows_by_id = {str(r.id): r for r in (med_rows or []) if r.id}
    findings: list[UnifiedClinicalFinding] = []

    active_dx_lower = [d.condition_name.strip().lower() for d in context.active_diagnoses]
    unconfirmed_dx_lower = [d.condition_name.strip().lower() for d in context.unconfirmed_diagnoses]
    preg_status = context.demographics.pregnancy_status
    age = context.demographics.age
    weight_kg = context.demographics.weight_kg

    for exp in expanded_meds:
        if exp.status in ("discontinued", "historical"):
            continue
        med_id = exp.patient_medication_id or f"entry-{exp.entry_index}"
        row = rows_by_id.get(exp.patient_medication_id or "")
        single_mg = _extract_mg(row.dose or row.strength if row else None) or _extract_mg(exp.original_name)
        freq = _parse_freq(row.frequency if row else None)
        est_daily_mg = round(single_mg * freq, 2) if (single_mg is not None and freq is not None) else None

        for ing in exp.ingredients:
            # 1. Allergy & explicit cross-reactivity (active allergies only; unverified stays explicit)
            for al in context.active_allergies:
                sub = " ".join(al.substance.strip().lower().split())
                is_unverified = al.verification_status in ("unconfirmed", "unknown")
                uncertainty = exp.is_ambiguous or exp.identity_confidence < 0.88 or is_unverified

                direct_match = sub == ing or ing in _ALLERGY_CLASS_MEMBERS.get(sub, ())
                if direct_match:
                    findings.append(
                        UnifiedClinicalFinding(
                            finding_id=f"ALLERGY:{sub}:{ing}:{exp.entry_index}",
                            domain="allergy",
                            issue_type="allergy",
                            severity="high" if not is_unverified else "moderate",
                            rule_code="ALLERGY-UNVERIFIED-MATCH" if is_unverified else "ALLERGY-CONFIRMED-MATCH",
                            rule_version=_RULE_VERSION,
                            title=f"{'Unverified ' if is_unverified else ''}Allergy match: {exp.original_name} ({ing})",
                            explanation=(
                                f"Patient has {'an unverified ' if is_unverified else 'a recorded '}allergy to '{al.substance}' "
                                f"(severity: {al.severity}, verification: {al.verification_status}), matching active ingredient '{ing}'."
                            ),
                            suggested_action=(
                                f"Verify allergy history for '{al.substance}' before administering {exp.original_name}."
                                if is_unverified
                                else f"Avoid {exp.original_name} ({ing}) due to documented '{al.substance}' allergy; select a non-cross-reactive alternative."
                            ),
                            limitations="Allergy matching depends on recorded verification status and resolved product ingredients.",
                            involved_medication_names=(exp.original_name,),
                            involved_medication_ids=(med_id,),
                            identity_confidence=exp.identity_confidence,
                            uncertainty=uncertainty,
                            metadata={"allergy_substance": al.substance, "verification_status": al.verification_status, "match_type": "direct_or_class"},
                        )
                    )
                    continue

                cross = _CROSS_REACTIVITY.get(sub)
                if cross and ing in cross[0]:
                    findings.append(
                        UnifiedClinicalFinding(
                            finding_id=f"ALLERGY-XREACT:{sub}:{ing}:{exp.entry_index}",
                            domain="allergy",
                            issue_type="allergy",
                            severity="moderate",
                            rule_code="ALLERGY-CROSS-REACTIVITY",
                            rule_version=_RULE_VERSION,
                            title=f"Allergy cross-reactivity caution: {exp.original_name} ({ing})",
                            explanation=f"Recorded '{al.substance}' allergy ({al.verification_status}) has supported cross-reactivity caution with '{ing}'. {cross[1]}",
                            suggested_action=f"Assess reaction history for '{al.substance}' (e.g., anaphylaxis vs mild rash) before prescribing {exp.original_name}.",
                            limitations="Cross-reactivity risk varies by side-chain similarity and original reaction severity.",
                            involved_medication_names=(exp.original_name,),
                            involved_medication_ids=(med_id,),
                            identity_confidence=exp.identity_confidence,
                            uncertainty=True,
                            metadata={"allergy_substance": al.substance, "verification_status": al.verification_status, "match_type": "cross_reactivity"},
                        )
                    )

            # 2. Pregnancy safety with explicit knowledge states
            if ing in _PREGNANCY_RISK:
                sev, rationale, high_teratogen = _PREGNANCY_RISK[ing]
                if preg_status == "pregnant":
                    findings.append(
                        UnifiedClinicalFinding(
                            finding_id=f"PREG:{ing}:{exp.entry_index}",
                            domain="pregnancy",
                            issue_type="pregnancy",
                            severity=sev,
                            rule_code="PREG-CONTRAINDICATED",
                            rule_version=_RULE_VERSION,
                            title=f"Pregnancy risk: {exp.original_name} ({ing})",
                            explanation=f"Patient pregnancy status is confirmed 'pregnant'. {rationale}",
                            suggested_action=f"Avoid/discontinue {exp.original_name} ({ing}) in pregnancy and consult obstetrics for a pregnancy-safe alternative.",
                            limitations="Fetal risk varies by trimester and dose.",
                            involved_medication_names=(exp.original_name,),
                            involved_medication_ids=(med_id,),
                            identity_confidence=exp.identity_confidence,
                            uncertainty=exp.is_ambiguous or exp.identity_confidence < 0.88,
                            metadata={"pregnancy_status": preg_status, "ingredient": ing},
                        )
                    )
                elif preg_status == "unknown" and high_teratogen:
                    findings.append(
                        UnifiedClinicalFinding(
                            finding_id=f"PREG-UNK:{ing}:{exp.entry_index}",
                            domain="pregnancy",
                            issue_type="pregnancy",
                            severity="low",
                            rule_code="PREG-CONTEXT-UNKNOWN",
                            rule_version=_RULE_VERSION,
                            title=f"Verify pregnancy status before {exp.original_name} ({ing})",
                            explanation=f"Pregnancy status is 'unknown' and {ing} carries major teratogenic risk: {rationale}",
                            suggested_action=f"Confirm pregnancy status / contraception before continuing {exp.original_name} ({ing}).",
                            limitations="Absent pregnancy record is not proof that pregnancy is impossible.",
                            involved_medication_names=(exp.original_name,),
                            involved_medication_ids=(med_id,),
                            identity_confidence=exp.identity_confidence,
                            uncertainty=True,
                            metadata={"pregnancy_status": preg_status, "ingredient": ing, "context_missing": True},
                        )
                    )

            # 3. Age & weight rules
            if age is not None:
                ped = _PEDIATRIC_RULES.get(ing)
                if ped and age < ped[0]:
                    findings.append(
                        UnifiedClinicalFinding(
                            finding_id=f"AGE-PED:{ing}:{exp.entry_index}",
                            domain="age_weight",
                            issue_type="contraindication",
                            severity=ped[1],
                            rule_code=ped[2],
                            rule_version=_RULE_VERSION,
                            title=f"Pediatric age restriction: {exp.original_name} ({ing})",
                            explanation=f"Patient age is {age}y (<{ped[0]}y threshold). {ped[3]}",
                            suggested_action=ped[3],
                            limitations="Pediatric exceptions require specialist indication.",
                            involved_medication_names=(exp.original_name,),
                            involved_medication_ids=(med_id,),
                            identity_confidence=exp.identity_confidence,
                            uncertainty=exp.is_ambiguous or exp.identity_confidence < 0.88,
                            metadata={"age": age, "threshold_age": ped[0]},
                        )
                    )
                ger = _GERIATRIC_BEERS.get(ing)
                if ger and age >= 65:
                    findings.append(
                        UnifiedClinicalFinding(
                            finding_id=f"AGE-GER:{ing}:{exp.entry_index}",
                            domain="age_weight",
                            issue_type="contraindication",
                            severity="moderate",
                            rule_code=ger[0],
                            rule_version=_RULE_VERSION,
                            title=f"Geriatric caution (>=65y): {exp.original_name} ({ing})",
                            explanation=f"Patient age is {age}y (>=65y). {ger[1]}",
                            suggested_action="Review necessity and consider lower-risk alternatives or deprescribing.",
                            limitations="Beers Criteria cautions must be weighed against individual clinical response.",
                            involved_medication_names=(exp.original_name,),
                            involved_medication_ids=(med_id,),
                            identity_confidence=exp.identity_confidence,
                            uncertainty=exp.is_ambiguous or exp.identity_confidence < 0.88,
                            metadata={"age": age},
                        )
                    )

            if weight_kg is not None and weight_kg > 0 and ing in ("paracetamol", "acetaminophen") and est_daily_mg is not None:
                # Low-weight adult/pediatric ceiling: 60 mg/kg/day (capped at 4000 mg/day)
                wt_limit = min(4000.0, round(weight_kg * 60.0, 1))
                if est_daily_mg > wt_limit:
                    findings.append(
                        UnifiedClinicalFinding(
                            finding_id=f"WT-DOSE:{ing}:{exp.entry_index}",
                            domain="age_weight",
                            issue_type="renal",
                            severity="high",
                            rule_code="WT-PARACETAMOL-CEILING",
                            rule_version=_RULE_VERSION,
                            title=f"Weight-adjusted daily dose exceeded: {exp.original_name}",
                            explanation=f"At weight {weight_kg:g} kg, conservative 60 mg/kg/day paracetamol limit is {wt_limit:g} mg/day, but estimated daily dose is {est_daily_mg:g} mg/day.",
                            suggested_action=f"Reduce {exp.original_name} total daily dose to <= {wt_limit:g} mg/day.",
                            limitations="Weight-based threshold applies when weight and dosing schedule are accurately recorded.",
                            involved_medication_names=(exp.original_name,),
                            involved_medication_ids=(med_id,),
                            identity_confidence=exp.identity_confidence,
                            uncertainty=exp.is_ambiguous or exp.identity_confidence < 0.88,
                            metadata={"weight_kg": weight_kg, "estimated_daily_mg": est_daily_mg, "weight_limit_mg": wt_limit},
                        )
                    )

            # 4. Drug-condition contraindications (active diagnoses ONLY)
            for cond_ing, keywords, sev, rcode, rationale in _CONDITION_RULES:
                if ing != cond_ing:
                    continue
                matched_dx = next((dx for dx in active_dx_lower if any(kw in dx for kw in keywords)), None)
                if matched_dx is not None:
                    findings.append(
                        UnifiedClinicalFinding(
                            finding_id=f"COND:{rcode}:{ing}:{exp.entry_index}",
                            domain="condition",
                            issue_type="contraindication",
                            severity=sev,
                            rule_code=rcode,
                            rule_version=_RULE_VERSION,
                            title=f"Drug–condition contraindication: {exp.original_name} in {matched_dx}",
                            explanation=f"Clinically verified active diagnosis '{matched_dx}' conflicts with '{ing}': {rationale}",
                            suggested_action=f"Review active diagnosis '{matched_dx}' and consider an alternative to {exp.original_name}.",
                            limitations="Evaluated against clinically verified active diagnoses.",
                            involved_medication_names=(exp.original_name,),
                            involved_medication_ids=(med_id,),
                            identity_confidence=exp.identity_confidence,
                            uncertainty=exp.is_ambiguous or exp.identity_confidence < 0.88,
                            metadata={"matched_diagnosis": matched_dx, "ingredient": ing, "verification_status": "confirmed"},
                        )
                    )
                reported_dx = next((dx for dx in unconfirmed_dx_lower if any(kw in dx for kw in keywords)), None)
                if reported_dx is not None:
                    findings.append(
                        UnifiedClinicalFinding(
                            finding_id=f"COND-UNVERIFIED:{rcode}:{ing}:{exp.entry_index}",
                            domain="condition",
                            issue_type="clinical_review",
                            severity="low",
                            rule_code="COND-UNVERIFIED-CONTEXT",
                            rule_version=_RULE_VERSION,
                            title=f"Verify reported condition before relying on it: {reported_dx}",
                            explanation=f"A patient-reported or otherwise unconfirmed condition ('{reported_dx}') may be relevant to {ing}. It is not treated as a verified contraindication.",
                            suggested_action=f"Confirm whether '{reported_dx}' is current with the patient and care team before making a clinical decision about {exp.original_name}.",
                            limitations="Patient-reported conditions are retained for review but do not trigger verified-condition contraindication rules.",
                            involved_medication_names=(exp.original_name,),
                            involved_medication_ids=(med_id,),
                            identity_confidence=exp.identity_confidence,
                            uncertainty=True,
                            metadata={"matched_diagnosis": reported_dx, "ingredient": ing, "verification_status": "unconfirmed"},
                        )
                    )

    return findings
