"""Phase 7.3–7.4: Dedicated deterministic Risk Diff Engine for longitudinal assessment comparison."""
from __future__ import annotations

from typing import Any


def _base_sig(a: dict[str, Any]) -> tuple[Any, ...]:
    med_ids = tuple(sorted(str(x) for x in a.get("med_ids", [])))
    med_names = tuple(sorted(str(n).lower() for n in a.get("med_names", [])))
    reasoning = a.get("reasoning") or {}
    ingredients = tuple(sorted(str(x).lower() for x in reasoning.get("ingredients", [])))
    ctx_tag = str(
        reasoning.get("matched_diagnosis")
        or reasoning.get("allergy_substance")
        or reasoning.get("renal_category")
        or reasoning.get("duplicate_category")
        or ""
    )
    return (str(a.get("issue_type")), str(a.get("rule_id")), med_ids or med_names, ingredients, ctx_tag)


def _group_alerts(alerts: list[dict[str, Any]]) -> dict[tuple[Any, ...], list[dict[str, Any]]]:
    grouped: dict[tuple[Any, ...], list[dict[str, Any]]] = {}
    for a in alerts:
        grouped.setdefault(_base_sig(a), []).append(a)
    return grouped


def _extract_flat_context(ctx: dict[str, Any] | None) -> dict[str, Any]:
    raw: dict[str, Any] = ctx or {}
    raw_demo = raw.get("demographics")
    demo: dict[str, Any] = raw_demo if isinstance(raw_demo, dict) else raw
    return {
        "age": demo.get("age"),
        "weight_kg": demo.get("weight_kg"),
        "egfr": demo.get("egfr"),
        "pregnant": demo.get("pregnant"),
        "pregnancy_status": demo.get("pregnancy_status"),
        "diagnoses": raw.get("active_diagnoses") if "active_diagnoses" in raw else raw.get("diagnoses"),
    }


def _compute_context_diff(
    base_ctx: dict[str, Any] | None,
    curr_ctx: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    b = _extract_flat_context(base_ctx)
    c = _extract_flat_context(curr_ctx)
    diffs: list[dict[str, Any]] = []
    for field in ("age", "weight_kg", "egfr", "pregnant", "pregnancy_status", "diagnoses"):
        bv = b.get(field)
        cv = c.get(field)
        if bv != cv:
            diffs.append({"field": field, "baseline_value": bv, "current_value": cv})
    return diffs


def build_risk_diff(
    base: dict[str, Any],
    curr: dict[str, Any],
    base_snapshots: list[Any],
    curr_snapshots: list[Any],
) -> dict[str, Any]:
    """Compare two assessments of the same patient without false resolution claims."""
    base_groups = _group_alerts(base["alerts"])
    curr_groups = _group_alerts(curr["alerts"])

    base_comp = base["summary"].get("assessment_completeness", "complete")
    curr_comp = curr["summary"].get("assessment_completeness", "complete")
    curr_failed = set(curr["summary"].get("failed_evaluators", []) or [])
    curr_ctx = curr["summary"].get("clinical_context") or {}
    curr_flat_ctx = _extract_flat_context(curr_ctx)
    base_ctx = base["summary"].get("clinical_context") or {}

    base_med_map = {s.original_name.strip().lower(): s for s in base_snapshots}
    curr_med_map = {s.original_name.strip().lower(): s for s in curr_snapshots}
    base_names = set(base_med_map.keys())
    curr_names = set(curr_med_map.keys())
    removed_names = base_names - curr_names
    inactive_now = {
        name
        for name, snap in curr_med_map.items()
        if getattr(snap, "status", "active") in ("discontinued", "on_hold", "historical")
    }

    base_rule_versions = base["summary"].get("rule_versions", [])
    curr_rule_versions = curr["summary"].get("rule_versions", [])
    version_shifted = (
        base.get("reference_version") != curr.get("reference_version")
        or base_rule_versions != curr_rule_versions
    )

    new_findings: list[dict[str, Any]] = []
    resolved_findings: list[dict[str, Any]] = []
    disappeared_findings: list[dict[str, Any]] = []
    persistent_findings: list[dict[str, Any]] = []
    changed_findings: list[dict[str, Any]] = []
    ambiguous_uncertain: list[dict[str, Any]] = []

    for sig in sorted(set(base_groups.keys()) | set(curr_groups.keys()), key=str):
        b_list = base_groups.get(sig, [])
        c_list = curr_groups.get(sig, [])
        if not b_list:
            new_findings.extend(c_list)
        elif not c_list:
            for item in b_list:
                item_meds = {str(m).strip().lower() for m in item.get("med_names", [])}
                med_removed_or_stopped = bool(item_meds & (removed_names | inactive_now))
                issue_type = str(item.get("issue_type", ""))
                missing_renal_ctx = issue_type == "renal" and curr_flat_ctx.get("egfr") is None
                if curr_comp != "complete" or issue_type in curr_failed or missing_renal_ctx:
                    classification = "indeterminate_incomplete_context"
                    reason = (
                        "Current assessment context is incomplete; disappeared alert cannot be confirmed as clinically resolved."
                    )
                elif med_removed_or_stopped:
                    classification = "mitigated_by_med_change"
                    reason = "Potential mitigation: at least one involved medication was removed, discontinued, or placed on hold."
                elif version_shifted:
                    classification = "superseded_by_rule_or_evidence_change"
                    reason = "Reference, clinical rule, or evidence version changed between assessments; requires clinician confirmation."
                elif str(item.get("review_status", "")) == "resolved":
                    classification = "confirmed_clinical_resolution"
                    reason = "Clinician previously marked this finding resolved and it did not re-trigger."
                else:
                    classification = "no_longer_triggered_pending_confirmation"
                    reason = "Alert did not re-trigger under current inputs; pending clinical confirmation before treating as resolved."

                disappeared_findings.append(
                    {
                        "alert": item,
                        "resolution_classification": classification,
                        "reason": reason,
                    }
                )
                if classification in ("confirmed_clinical_resolution", "mitigated_by_med_change"):
                    resolved_findings.append(item)
        elif len(b_list) == 1 and len(c_list) == 1:
            base_a, curr_a = b_list[0], c_list[0]
            persistent_findings.append(curr_a)
            base_ev_sig = sorted(
                (str(e.get("source_name")), str(e.get("source_version")), str(e.get("locator")))
                for e in base_a.get("evidence_records", [])
            )
            curr_ev_sig = sorted(
                (str(e.get("source_name")), str(e.get("source_version")), str(e.get("locator")))
                for e in curr_a.get("evidence_records", [])
            )
            rule_changed = base_a.get("reference_version") != curr_a.get("reference_version")
            ev_changed = base_ev_sig != curr_ev_sig
            if (
                base_a.get("severity") != curr_a.get("severity")
                or base_a.get("uncertainty") != curr_a.get("uncertainty")
                or rule_changed
                or ev_changed
            ):
                changed_findings.append(
                    {
                        "rule_id": curr_a.get("rule_id"),
                        "med_names": curr_a.get("med_names"),
                        "change_type": (
                            "updated_rule_and_evidence"
                            if (rule_changed and ev_changed)
                            else (
                                "updated_rule_version"
                                if rule_changed
                                else (
                                    "changed_evidence"
                                    if ev_changed
                                    else "severity_or_uncertainty_changed"
                                )
                            )
                        ),
                        "previous_severity": base_a.get("severity"),
                        "current_severity": curr_a.get("severity"),
                        "previous_version": base_a.get("reference_version"),
                        "current_version": curr_a.get("reference_version"),
                        "previous_evidence_versions": [
                            f"{s}@{v}:{loc}" for s, v, loc in base_ev_sig
                        ],
                        "current_evidence_versions": [
                            f"{s}@{v}:{loc}" for s, v, loc in curr_ev_sig
                        ],
                        "previous_uncertainty": base_a.get("uncertainty"),
                        "current_uncertainty": curr_a.get("uncertainty"),
                    }
                )
        else:
            paired = min(len(b_list), len(c_list))
            persistent_findings.extend(c_list[:paired])
            ambiguous_uncertain.extend(c_list[paired:])
            ambiguous_uncertain.extend(b_list[paired:])

    uncertain_findings = list(ambiguous_uncertain) + [
        a for a in curr["alerts"] if a.get("uncertainty") and a not in ambiguous_uncertain
    ]

    medications_changed: list[dict[str, Any]] = []
    for name in sorted(base_names & curr_names):
        b_snap = base_med_map[name]
        c_snap = curr_med_map[name]
        if (
            b_snap.status != c_snap.status
            or b_snap.resolved_med_id != c_snap.resolved_med_id
        ):
            medications_changed.append(
                {
                    "name": c_snap.original_name,
                    "baseline_status": b_snap.status,
                    "current_status": c_snap.status,
                    "baseline_resolved_id": b_snap.resolved_med_id,
                    "current_resolved_id": c_snap.resolved_med_id,
                }
            )

    return {
        "baseline_id": base["id"],
        "current_id": curr["id"],
        "patient_id": curr["patient_id"],
        "is_incomplete_comparison": base_comp != "complete" or curr_comp != "complete",
        "baseline_completeness": base_comp,
        "current_completeness": curr_comp,
        "new_findings": new_findings,
        "resolved_findings": resolved_findings,
        "disappeared_findings": disappeared_findings,
        "persistent_findings": persistent_findings,
        "changed_findings": changed_findings,
        "uncertain_findings": uncertain_findings,
        "context_diff": _compute_context_diff(base_ctx, curr_ctx),
        "medications_changed": medications_changed,
        "version_changes": {
            "baseline_rule_versions": base_rule_versions,
            "current_rule_versions": curr_rule_versions,
            "baseline_evidence_versions": base["summary"].get("evidence_versions", []),
            "current_evidence_versions": curr["summary"].get("evidence_versions", []),
        },
        "medications_added": sorted(curr_names - base_names),
        "medications_removed": sorted(removed_names),
    }
