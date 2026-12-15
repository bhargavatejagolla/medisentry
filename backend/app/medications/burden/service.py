from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.authorization.patient_access import require_patient_access
from app.authorization.permissions import AuthorizationContext, bind_rls_context
from app.db.models import PatientMedicationRow, PatientRow
from app.medications.entities import extract_medication_entity
from app.medications.graph import MedicationKnowledgeGraphStore
from app.medications.shared_contracts import BurdenIndicator

BURDEN_ENGINE_VERSION = "burden-9.3.0"
_BEERS_HIGH_RISK_CLASSES = frozenset({"sulfonylurea", "benzodiazepine", "nsaid", "anticholinergic", "first_gen_antihistamine"})


def analyze_patient_medication_burden(
    db: Session,
    context: AuthorizationContext,
    patient_id: str,
    *,
    graph_store: MedicationKnowledgeGraphStore | None = None,
) -> dict[str, Any]:
    """Analyze longitudinal medication burden, duplication, complexity, and screening indicators (read-only)."""
    bind_rls_context(db, context, "patient.read")
    patient: PatientRow = require_patient_access(db, context, patient_id, "read")

    meds = list(
        db.scalars(
            select(PatientMedicationRow)
            .where(PatientMedicationRow.patient_id == patient_id)
            .order_by(PatientMedicationRow.created_at.asc())
        ).all()
    )

    active_meds = [m for m in meds if m.status == "active"]
    discontinued_meds = [m for m in meds if m.status == "discontinued"]
    unknown_meds = [m for m in meds if m.status not in ("active", "discontinued")]

    missing_patient_ctx: list[str] = []
    patient_ctx_used: list[str] = []
    if patient.age is not None:
        patient_ctx_used.append(f"age:{patient.age}")
    else:
        missing_patient_ctx.append("age")
    if patient.egfr is not None:
        patient_ctx_used.append(f"egfr:{patient.egfr}")
    else:
        missing_patient_ctx.append("egfr")
    if patient.allergy_status == "unknown":
        missing_patient_ctx.append("allergy_status")
    else:
        patient_ctx_used.append(f"allergy_status:{patient.allergy_status}")

    ing_to_meds: dict[str, list[PatientMedicationRow]] = defaultdict(list)
    ing_to_forms: dict[str, set[str]] = defaultdict(set)
    distinct_forms: set[str] = set()
    distinct_routes: set[str] = set()
    distinct_freqs: set[str] = set()
    incomplete_instr_meds: list[str] = []
    unconfirmed_meds: list[str] = []
    timeline: list[dict[str, Any]] = []

    for m in meds:
        timeline.append(
            {
                "medication_id": m.id,
                "name": m.original_name,
                "status": m.status,
                "strength": m.strength,
                "frequency": m.frequency,
                "resolution_status": m.resolution_status,
                "effective_at": m.effective_at.isoformat() if m.effective_at else None,
                "recorded_at": m.created_at.isoformat() if m.created_at else None,
            }
        )

    for m in active_meds:
        entity, _abbrs, _missing = extract_medication_entity(m.original_name)
        ing_names = [i.normalized_name for i in entity.ingredients if not i.normalized_name.startswith("component_")]
        if not ing_names and m.normalized_name:
            ing_names = [m.normalized_name.lower()]
        for ing in ing_names:
            ing_to_meds[ing].append(m)
            if entity.dosage_form:
                ing_to_forms[ing].add(entity.dosage_form)
        if entity.dosage_form:
            distinct_forms.add(entity.dosage_form)
        if m.route or entity.route:
            distinct_routes.add((m.route or entity.route or "").lower())
        if m.frequency:
            distinct_freqs.add(m.frequency.lower())
        else:
            incomplete_instr_meds.append(m.original_name)
        if m.resolution_status != "confirmed":
            unconfirmed_meds.append(m.original_name)

    indicators: list[BurdenIndicator] = []

    # 1. Polypharmacy burden count
    if len(active_meds) >= 5:
        indicators.append(
            BurdenIndicator(
                indicator_id="burden-polypharmacy-count",
                category="polypharmacy_count",
                title=f"Active medication count: {len(active_meds)} ({len(ing_to_meds)} distinct ingredient(s))",
                involved_medications=[m.original_name for m in active_meds],
                reason="Multiple active medications recorded; review for cumulative regimen burden.",
                source_records=[m.id for m in active_meds],
                patient_context_used=patient_ctx_used,
                missing_context=missing_patient_ctx,
                criteria_version=BURDEN_ENGINE_VERSION,
            )
        )

    # 2. Duplicate active ingredient candidates
    for ing, m_list in ing_to_meds.items():
        if len(m_list) >= 2:
            indicators.append(
                BurdenIndicator(
                    indicator_id=f"burden-dup-ing-{ing}",
                    category="duplicate_ingredient",
                    title=f"Possible duplicate active ingredient: {ing}",
                    involved_medications=[m.original_name for m in m_list],
                    reason=f"Ingredient '{ing}' appears across {len(m_list)} active medication records.",
                    source_records=[m.id for m in m_list],
                    patient_context_used=patient_ctx_used,
                    missing_context=missing_patient_ctx,
                    criteria_version=BURDEN_ENGINE_VERSION,
                )
            )
        if len(ing_to_forms.get(ing, set())) >= 2:
            indicators.append(
                BurdenIndicator(
                    indicator_id=f"burden-multi-form-{ing}",
                    category="multiple_formulations",
                    title=f"Multiple formulations for {ing}: {', '.join(sorted(ing_to_forms[ing]))}",
                    involved_medications=[m.original_name for m in m_list],
                    reason="Same active ingredient recorded in multiple dosage forms.",
                    source_records=[m.id for m in m_list],
                    patient_context_used=patient_ctx_used,
                    missing_context=missing_patient_ctx,
                    criteria_version=BURDEN_ENGINE_VERSION,
                )
            )

    # 3. Graph-backed therapeutic class duplication & Beers screening (only when graph edges exist)
    active_snap = graph_store.get_active_snapshot() if graph_store is not None else None
    graph_available = active_snap is not None and len(active_snap.edges) > 0
    if not graph_available:
        missing_patient_ctx.append("graph_catalogue_unavailable")
        if active_meds:
            indicators.append(
                BurdenIndicator(
                    indicator_id="burden-graph-unavailable",
                    category="missing_history",
                    title="Knowledge graph / catalogue unavailable for class & Beers screening",
                    involved_medications=[m.original_name for m in active_meds],
                    reason="No published catalogue graph edges are available; therapeutic class duplication and Beers screening could not be evaluated (absence of findings does not imply safety).",
                    source_records=[m.id for m in active_meds],
                    patient_context_used=patient_ctx_used,
                    missing_context=missing_patient_ctx,
                    criteria_version=BURDEN_ENGINE_VERSION,
                    review_status="needs_clinician_review",
                )
            )
    elif graph_store is not None:
        cls_to_meds: dict[str, list[PatientMedicationRow]] = defaultdict(list)
        for m in active_meds:
            q_term = (m.normalized_name or m.original_name).lower()
            for edge in graph_store.query_by_term(q_term):
                if edge.edge_type == "BELONGS_TO_CLASS":
                    cls_to_meds[edge.target_label].append(m)
        for cls_name, m_list in cls_to_meds.items():
            if len(m_list) >= 2:
                indicators.append(
                    BurdenIndicator(
                        indicator_id=f"burden-dup-class-{cls_name.lower()}",
                        category="therapeutic_class_duplication",
                        title=f"Same therapeutic class ({cls_name}) across {len(m_list)} medications",
                        involved_medications=[m.original_name for m in m_list],
                        reason="Shared therapeutic class detected via governed graph; requires clinician review (not automatic interaction).",
                        source_records=[m.id for m in m_list],
                        patient_context_used=patient_ctx_used,
                        missing_context=missing_patient_ctx,
                        criteria_version=f"{BURDEN_ENGINE_VERSION}+graph:{graph_store.active_version}",
                    )
                )
            if patient.age is not None and patient.age >= 65 and cls_name.lower() in _BEERS_HIGH_RISK_CLASSES:
                indicators.append(
                    BurdenIndicator(
                        indicator_id=f"burden-beers-{cls_name.lower()}",
                        category="pim_screening",
                        title=f"Older-adult PIM screening indicator ({cls_name}, age {patient.age})",
                        involved_medications=[m.original_name for m in m_list],
                        reason="AGS Beers Criteria screening indicator for adults >= 65; review clinical necessity and alternatives.",
                        source_records=[m.id for m in m_list],
                        patient_context_used=patient_ctx_used,
                        missing_context=missing_patient_ctx,
                        criteria_version="ags-beers-2023-screening",
                    )
                )

    # 4. Complexity indicators (verified fields only; missing instructions never estimated)
    if active_meds and (len(distinct_forms) >= 2 or len(distinct_freqs) >= 3 or incomplete_instr_meds):
        indicators.append(
            BurdenIndicator(
                indicator_id="burden-regimen-complexity",
                category="complexity",
                title=f"Regimen complexity: {len(distinct_forms)} form(s), {len(distinct_freqs)} documented schedule(s)",
                involved_medications=[m.original_name for m in active_meds],
                reason=(
                    f"{len(incomplete_instr_meds)} active medication(s) lack documented frequency (left unknown, not estimated)."
                    if incomplete_instr_meds
                    else "Multiple dosage forms or administration schedules recorded."
                ),
                source_records=[m.id for m in active_meds],
                patient_context_used=patient_ctx_used,
                missing_context=missing_patient_ctx + (["missing_dosing_frequency"] if incomplete_instr_meds else []),
                criteria_version=BURDEN_ENGINE_VERSION,
                review_status="needs_clinician_review" if incomplete_instr_meds else "informational",
            )
        )

    # 5. Unconfirmed identity / missing history status
    if unconfirmed_meds or unknown_meds:
        indicators.append(
            BurdenIndicator(
                indicator_id="burden-uncertain-history",
                category="missing_history",
                title=f"Uncertain medication history: {len(unconfirmed_meds)} unconfirmed, {len(unknown_meds)} unknown status",
                involved_medications=list(dict.fromkeys(unconfirmed_meds + [m.original_name for m in unknown_meds])),
                reason="Unconfirmed medication identities or unknown active status require clinician reconciliation.",
                source_records=[m.id for m in active_meds if m.resolution_status != "confirmed"] + [m.id for m in unknown_meds],
                patient_context_used=patient_ctx_used,
                missing_context=missing_patient_ctx,
                criteria_version=BURDEN_ENGINE_VERSION,
            )
        )

    return {
        "patient_id": patient_id,
        "engine_version": BURDEN_ENGINE_VERSION,
        "generated_at": datetime.now(UTC).isoformat(),
        "counts": {
            "active_medications": len(active_meds),
            "discontinued_medications": len(discontinued_meds),
            "unknown_status_medications": len(unknown_meds),
            "distinct_ingredients": len(ing_to_meds),
            "distinct_dosage_forms": len(distinct_forms),
            "distinct_routes": len(distinct_routes),
            "distinct_frequencies": len(distinct_freqs),
        },
        "indicators": [ind.model_dump() for ind in indicators],
        "timeline": timeline,
        "missing_patient_context": missing_patient_ctx,
    }
