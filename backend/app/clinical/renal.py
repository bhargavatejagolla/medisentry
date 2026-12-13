"""Phase 5.5 — Renal and Dose Safety Engine."""
from __future__ import annotations

import re
from dataclasses import dataclass

from app.db.models.medication import PatientMedicationRow

from .context import ClinicalPatientContext
from .contracts import ExpandedMedication, RenalDoseFinding

_RULE_VERSION = "5.5.0"

_STRENGTH_MG_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(mg|mcg|g)\b", re.IGNORECASE)
_FREQ_MULTIPLIER: dict[str, float] = {
    "od": 1.0,
    "once daily": 1.0,
    "qd": 1.0,
    "hs": 1.0,
    "bd": 2.0,
    "bid": 2.0,
    "twice daily": 2.0,
    "tds": 3.0,
    "tid": 3.0,
    "thrice daily": 3.0,
    "qid": 4.0,
    "four times daily": 4.0,
}


@dataclass(frozen=True)
class _RenalRuleSpec:
    ingredient: str
    egfr_threshold: float
    severity: str
    category: str
    rule_code: str
    max_daily_mg: float | None
    action: str
    rationale: str


# Ordered from strictest/lowest eGFR threshold first per ingredient
_RENAL_RULES: tuple[_RenalRuleSpec, ...] = (
    _RenalRuleSpec(
        ingredient="metformin",
        egfr_threshold=30.0,
        severity="high",
        category="contraindicated_egfr",
        rule_code="RENAL-METFORMIN-LT30",
        max_daily_mg=0.0,
        action="Discontinue metformin when eGFR < 30 mL/min/1.73m2 due to lactic acidosis risk; select an alternative glycaemic agent.",
        rationale="Metformin is contraindicated at eGFR < 30 mL/min/1.73m2.",
    ),
    _RenalRuleSpec(
        ingredient="metformin",
        egfr_threshold=45.0,
        severity="moderate",
        category="dose_adjustment_required",
        rule_code="RENAL-METFORMIN-LT45",
        max_daily_mg=1000.0,
        action="Do not initiate metformin at eGFR 30–44; if already established, cap total daily dose at 1,000 mg/day and monitor eGFR every 3–6 months.",
        rationale="Reduced renal clearance at eGFR 30–44 mL/min/1.73m2 requires dose reduction.",
    ),
    _RenalRuleSpec(
        ingredient="nitrofurantoin",
        egfr_threshold=30.0,
        severity="high",
        category="contraindicated_egfr",
        rule_code="RENAL-NITROFURANTOIN-LT30",
        max_daily_mg=0.0,
        action="Avoid nitrofurantoin when eGFR < 30 mL/min/1.73m2 (subtherapeutic urinary levels and increased systemic toxicity).",
        rationale="Nitrofurantoin is contraindicated when eGFR < 30 mL/min/1.73m2.",
    ),
    _RenalRuleSpec(
        ingredient="spironolactone",
        egfr_threshold=30.0,
        severity="high",
        category="contraindicated_egfr",
        rule_code="RENAL-SPIRONOLACTONE-LT30",
        max_daily_mg=0.0,
        action="Avoid spironolactone at eGFR < 30 mL/min/1.73m2 unless specialist-supervised with frequent serum potassium checks.",
        rationale="Severe hyperkalaemia risk escalates sharply at eGFR < 30 mL/min/1.73m2.",
    ),
    _RenalRuleSpec(
        ingredient="dabigatran",
        egfr_threshold=30.0,
        severity="high",
        category="contraindicated_egfr",
        rule_code="RENAL-DABIGATRAN-LT30",
        max_daily_mg=0.0,
        action="Avoid dabigatran when eGFR/CrCl < 30 mL/min; consider alternative anticoagulation with renal dosing.",
        rationale="Dabigatran is ~80% renally excreted and contraindicated in severe renal impairment.",
    ),
    _RenalRuleSpec(
        ingredient="ibuprofen",
        egfr_threshold=30.0,
        severity="high",
        category="contraindicated_egfr",
        rule_code="RENAL-NSAID-LT30",
        max_daily_mg=0.0,
        action="Avoid systemic NSAIDs (ibuprofen) at eGFR < 30 mL/min/1.73m2 due to acute kidney injury risk.",
        rationale="NSAIDs reduce renal prostaglandin-mediated perfusion and risk AKI.",
    ),
    _RenalRuleSpec(
        ingredient="ibuprofen",
        egfr_threshold=60.0,
        severity="moderate",
        category="dose_adjustment_required",
        rule_code="RENAL-NSAID-LT60",
        max_daily_mg=None,
        action="Minimize NSAID duration/dose at eGFR 30–59 mL/min/1.73m2 and monitor renal function.",
        rationale="Chronic NSAID exposure can worsen eGFR in stage 3 CKD.",
    ),
    _RenalRuleSpec(
        ingredient="diclofenac",
        egfr_threshold=30.0,
        severity="high",
        category="contraindicated_egfr",
        rule_code="RENAL-NSAID-LT30",
        max_daily_mg=0.0,
        action="Avoid systemic NSAIDs (diclofenac) at eGFR < 30 mL/min/1.73m2 due to acute kidney injury risk.",
        rationale="NSAIDs reduce renal prostaglandin-mediated perfusion and risk AKI.",
    ),
    _RenalRuleSpec(
        ingredient="naproxen",
        egfr_threshold=30.0,
        severity="high",
        category="contraindicated_egfr",
        rule_code="RENAL-NSAID-LT30",
        max_daily_mg=0.0,
        action="Avoid systemic NSAIDs (naproxen) at eGFR < 30 mL/min/1.73m2 due to acute kidney injury risk.",
        rationale="NSAIDs reduce renal prostaglandin-mediated perfusion and risk AKI.",
    ),
    _RenalRuleSpec(
        ingredient="gabapentin",
        egfr_threshold=60.0,
        severity="moderate",
        category="dose_adjustment_required",
        rule_code="RENAL-GABAPENTIN-LT60",
        max_daily_mg=1400.0,
        action="Reduce gabapentin dose for eGFR < 60 mL/min/1.73m2 (e.g., max 600–1,400 mg/day at eGFR 30–59, <=300 mg/day at eGFR 15–29) to prevent sedation/neurotoxicity.",
        rationale="Gabapentin is eliminated exclusively unchanged by the kidneys.",
    ),
    _RenalRuleSpec(
        ingredient="allopurinol",
        egfr_threshold=60.0,
        severity="moderate",
        category="dose_adjustment_required",
        rule_code="RENAL-ALLOPURINOL-LT60",
        max_daily_mg=200.0,
        action="Start allopurinol at <=100 mg/day and titrate conservatively in CKD (eGFR < 60) to reduce hypersensitivity and oxypurinol accumulation.",
        rationale="Active metabolite oxypurinol accumulates in renal impairment.",
    ),
    _RenalRuleSpec(
        ingredient="atenolol",
        egfr_threshold=35.0,
        severity="moderate",
        category="dose_adjustment_required",
        rule_code="RENAL-ATENOLOL-LT35",
        max_daily_mg=50.0,
        action="Reduce atenolol dose (<=50 mg/day at CrCl 15–35 mL/min) or switch to a hepatically cleared beta-blocker.",
        rationale="Atenolol is predominantly renally excreted and accumulates at eGFR < 35.",
    ),
    _RenalRuleSpec(
        ingredient="enalapril",
        egfr_threshold=30.0,
        severity="moderate",
        category="dose_adjustment_required",
        rule_code="RENAL-ACEI-LT30",
        max_daily_mg=None,
        action="Use low initial dose of enalapril at eGFR < 30 mL/min/1.73m2 and recheck serum creatinine and potassium within 1–2 weeks.",
        rationale="ACE inhibitors require close creatinine and potassium monitoring in severe CKD.",
    ),
)

_RULES_BY_INGREDIENT: dict[str, list[_RenalRuleSpec]] = {}
for _r in _RENAL_RULES:
    _RULES_BY_INGREDIENT.setdefault(_r.ingredient, []).append(_r)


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
    if f in _FREQ_MULTIPLIER:
        return _FREQ_MULTIPLIER[f]
    m = re.search(r"(\d+)\s*(?:times|x)\s*(?:a\s*)?day", f)
    if m:
        return float(m.group(1))
    return None


def evaluate_renal_dose_safety(
    context: ClinicalPatientContext,
    expanded_meds: list[ExpandedMedication],
    *,
    med_rows: list[PatientMedicationRow] | None = None,
) -> list[RenalDoseFinding]:
    """Evaluate renal contraindications, dose adjustments, stale/missing eGFR, and renal daily ceilings."""
    rows_by_id: dict[str, PatientMedicationRow] = {}
    if med_rows:
        for r in med_rows:
            if r.id:
                rows_by_id[str(r.id)] = r

    egfr = context.demographics.egfr
    egfr_is_stale = any(s.startswith("egfr ") for s in context.data_quality.stale_observations)
    findings: list[RenalDoseFinding] = []

    for exp in expanded_meds:
        if exp.status in ("discontinued", "historical"):
            continue
        row = rows_by_id.get(exp.patient_medication_id or "")
        single_mg = _extract_mg(row.dose or row.strength if row else None) or _extract_mg(exp.original_name)
        freq = _parse_freq(row.frequency if row else None)
        est_daily_mg = round(single_mg * freq, 2) if (single_mg is not None and freq is not None) else None

        med_id = exp.patient_medication_id or f"entry-{exp.entry_index}"
        base_uncertainty = (
            exp.is_ambiguous
            or exp.identity_confidence < 0.88
            or exp.resolution_method == "user_supplied_unverified"
            or egfr_is_stale
        )

        for ing in exp.ingredients:
            rules = _RULES_BY_INGREDIENT.get(ing)
            if not rules:
                continue

            if egfr is None:
                findings.append(
                    RenalDoseFinding(
                        finding_id=f"RENAL-MISSING:{ing}:{exp.entry_index}",
                        renal_category="missing_renal_context",
                        severity="low",
                        rule_code="RENAL-CONTEXT-MISSING",
                        rule_version=_RULE_VERSION,
                        ingredient=ing,
                        medication_name=exp.original_name,
                        medication_id=med_id,
                        patient_egfr=None,
                        egfr_threshold=max(r.egfr_threshold for r in rules),
                        egfr_is_stale=False,
                        estimated_daily_mg=est_daily_mg,
                        recommended_max_daily_mg=None,
                        identity_confidence=exp.identity_confidence,
                        uncertainty=True,
                        suggested_action=f"Obtain/record recent eGFR before confirming safe dosing for {exp.original_name} ({ing}).",
                        limitations="Patient eGFR is missing; renal safety cannot be verified without current renal function.",
                        explanation=f"{exp.original_name} ({ing}) has renal dosing/contraindication rules, but patient eGFR is missing.",
                    )
                )
                continue

            # Match strictest threshold first
            matched_rule = next((r for r in rules if egfr < r.egfr_threshold), None)
            if matched_rule is None:
                continue

            stale_note = " Note: latest eGFR observation is stale (>90 days); repeat renal function test recommended." if egfr_is_stale else ""
            dose_exceeded = (
                est_daily_mg is not None
                and matched_rule.max_daily_mg is not None
                and matched_rule.max_daily_mg > 0
                and est_daily_mg > matched_rule.max_daily_mg
            )
            category = "daily_dose_exceeded" if dose_exceeded else matched_rule.category
            severity = "high" if dose_exceeded else matched_rule.severity
            dose_note = (
                f" Estimated daily dose {est_daily_mg:g} mg/day exceeds renal ceiling {matched_rule.max_daily_mg:g} mg/day."
                if dose_exceeded
                else ""
            )

            findings.append(
                RenalDoseFinding(
                    finding_id=f"{matched_rule.rule_code}:{ing}:{exp.entry_index}",
                    renal_category=category,
                    severity=severity,
                    rule_code=matched_rule.rule_code,
                    rule_version=_RULE_VERSION,
                    ingredient=ing,
                    medication_name=exp.original_name,
                    medication_id=med_id,
                    patient_egfr=egfr,
                    egfr_threshold=matched_rule.egfr_threshold,
                    egfr_is_stale=egfr_is_stale,
                    estimated_daily_mg=est_daily_mg,
                    recommended_max_daily_mg=matched_rule.max_daily_mg,
                    identity_confidence=exp.identity_confidence,
                    uncertainty=base_uncertainty,
                    suggested_action=matched_rule.action,
                    limitations=(
                        "Renal thresholds are based on adult eGFR guidelines; confirm acute vs chronic renal function and CrCl if extremes of body weight."
                        + stale_note
                    ),
                    explanation=(
                        f"{exp.original_name} ({ing}) with patient eGFR {egfr:g} mL/min/1.73m2 "
                        f"(< {matched_rule.egfr_threshold:g}): {matched_rule.rationale}{dose_note}{stale_note}"
                    ),
                )
            )

    return findings
