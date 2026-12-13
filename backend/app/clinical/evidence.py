from __future__ import annotations

from datetime import UTC, date, datetime
import json
from typing import Any
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.audit.service import record_event
from app.db.models.safety import (
    ClinicalEvidenceRegistryRow,
    ClinicalRuleEvidenceRow,
    ClinicalRuleRow,
    ClinicalSourceRow,
    DrugInteractionRuleRow,
)

from .contracts import ClinicalEvidenceSpec, ClinicalSourceSpec


class ClinicalEvidenceError(ValueError):
    """Raised when clinical source/evidence governance rules are violated."""


def _to_source_spec(row: ClinicalSourceRow) -> ClinicalSourceSpec:
    return ClinicalSourceSpec(
        source_id=row.id,
        source_code=row.source_code,
        organization=row.organization,
        source_name=row.source_name,
        source_type=row.source_type,
        source_url=row.source_url,
        publication_version=row.publication_version,
        license_name=row.license_name,
        review_status=row.review_status,
    )


def compute_evidence_freshness(
    review_status: str,
    expires_at: date | None,
    today: date | None = None,
    effective_date: date | None = None,
) -> str:
    """Compute evidence governance/freshness without implying clinical validity."""
    if review_status == "retired":
        return "retired"
    if review_status != "approved":
        return "unverified"

    ref = today or datetime.now(UTC).date()
    if effective_date is not None and effective_date > ref:
        return "not_yet_effective"
    if expires_at is not None:
        if expires_at < ref:
            return "expired"
        if (expires_at - ref).days <= 30:
            return "expiring_soon"
    return "current"


def _to_evidence_spec(row: ClinicalEvidenceRegistryRow) -> ClinicalEvidenceSpec:
    return ClinicalEvidenceSpec(
        evidence_id=row.id,
        evidence_code=row.evidence_code,
        source_id=row.source_id,
        source_name=row.source.source_name if row.source else row.source_id,
        locator=row.locator,
        summary_text=row.summary_text,
        evidence_quality=row.evidence_quality,
        applicable_concepts=json.loads(row.applicable_concepts_json or "[]"),
        limitations=row.limitations,
        effective_date=row.effective_date,
        review_status=row.review_status,
        source_version=row.source.publication_version if row.source else None,
        expires_at=row.expires_at,
        freshness_status=compute_evidence_freshness(
            row.review_status, row.expires_at, effective_date=row.effective_date
        ),
    )


def list_clinical_sources(db: Session) -> list[ClinicalSourceSpec]:
    rows = list(db.scalars(select(ClinicalSourceRow).order_by(ClinicalSourceRow.source_name)).all())
    return [_to_source_spec(r) for r in rows]


def list_evidence_records(
    db: Session,
    *,
    review_status: str | None = None,
    query: str | None = None,
    limit: int = 50,
) -> list[ClinicalEvidenceSpec]:
    stmt = (
        select(ClinicalEvidenceRegistryRow)
        .options(joinedload(ClinicalEvidenceRegistryRow.source))
        .order_by(ClinicalEvidenceRegistryRow.created_at.desc())
    )
    if review_status:
        stmt = stmt.where(ClinicalEvidenceRegistryRow.review_status == review_status)
    rows = list(db.scalars(stmt.limit(limit)).all())
    specs = [_to_evidence_spec(r) for r in rows]
    if query and query.strip():
        q = query.strip().lower()
        specs = [
            s
            for s in specs
            if q in s.summary_text.lower()
            or q in s.evidence_code.lower()
            or q in s.source_name.lower()
            or any(q in c.lower() for c in s.applicable_concepts)
        ]
    return specs


def get_evidence_detail(db: Session, evidence_id: str) -> ClinicalEvidenceSpec | None:
    row = db.scalar(
        select(ClinicalEvidenceRegistryRow)
        .options(joinedload(ClinicalEvidenceRegistryRow.source))
        .where(ClinicalEvidenceRegistryRow.id == evidence_id)
    )
    return _to_evidence_spec(row) if row else None


def approve_evidence_record(
    db: Session,
    evidence_id: str,
    *,
    reviewed_by: str,
    organization_id: str | None = None,
) -> ClinicalEvidenceSpec:
    row = db.scalar(
        select(ClinicalEvidenceRegistryRow)
        .options(joinedload(ClinicalEvidenceRegistryRow.source))
        .where(ClinicalEvidenceRegistryRow.id == evidence_id)
    )
    if row is None:
        raise ClinicalEvidenceError(f"Evidence record not found: {evidence_id}")
    if row.review_status == "retired":
        raise ClinicalEvidenceError("Cannot approve a retired evidence record.")
    if row.source is None or row.source.review_status != "approved":
        raise ClinicalEvidenceError("Cannot approve evidence whose clinical source is not approved.")
    if not (row.source.publication_version or "").strip():
        raise ClinicalEvidenceError("Cannot approve evidence without a source publication_version.")
    if not (row.source.permitted_use or "").strip():
        raise ClinicalEvidenceError("Cannot approve evidence without source permitted_use metadata.")
    if not (row.locator or "").strip():
        raise ClinicalEvidenceError("Cannot approve evidence without an exact source locator.")
    concepts = json.loads(row.applicable_concepts_json or "[]")
    if not isinstance(concepts, list) or not concepts:
        raise ClinicalEvidenceError("Cannot approve evidence without applicable_concepts.")

    row.review_status = "approved"
    row.reviewed_by = reviewed_by
    row.reviewed_at = datetime.now(UTC)
    db.flush()

    record_event(
        db,
        action="clinical_evidence.approved",
        target_type="clinical_evidence",
        target_id=row.id,
        actor_id=reviewed_by,
        organization_id=organization_id,
        details={"evidence_code": row.evidence_code},
    )
    return _to_evidence_spec(row)


def retire_evidence_record(
    db: Session,
    evidence_id: str,
    *,
    reviewed_by: str,
    organization_id: str | None = None,
) -> ClinicalEvidenceSpec:
    row = db.scalar(
        select(ClinicalEvidenceRegistryRow)
        .options(joinedload(ClinicalEvidenceRegistryRow.source))
        .where(ClinicalEvidenceRegistryRow.id == evidence_id)
    )
    if row is None:
        raise ClinicalEvidenceError(f"Evidence record not found: {evidence_id}")
    row.review_status = "retired"
    row.reviewed_by = reviewed_by
    row.reviewed_at = datetime.now(UTC)
    db.flush()

    record_event(
        db,
        action="clinical_evidence.retired",
        target_type="clinical_evidence",
        target_id=row.id,
        actor_id=reviewed_by,
        organization_id=organization_id,
        details={"evidence_code": row.evidence_code},
    )
    return _to_evidence_spec(row)


def get_rule_evidence(db: Session, rule_id: str) -> list[ClinicalEvidenceSpec]:
    stmt = (
        select(ClinicalEvidenceRegistryRow)
        .join(ClinicalRuleEvidenceRow, ClinicalRuleEvidenceRow.evidence_id == ClinicalEvidenceRegistryRow.id)
        .options(joinedload(ClinicalEvidenceRegistryRow.source))
        .where(ClinicalRuleEvidenceRow.rule_id == rule_id)
    )
    return [_to_evidence_spec(r) for r in db.scalars(stmt).all()]


_DEFAULT_SOURCES: tuple[dict[str, str], ...] = (
    {
        "source_code": "fda_dailymed_labels",
        "organization": "US FDA / NLM DailyMed",
        "source_name": "FDA Structured Product Labeling (DailyMed)",
        "source_type": "regulatory_label",
        "source_url": "https://dailymed.nlm.nih.gov",
        "publication_version": "2026-Q4",
        "license_name": "Public Domain",
        "permitted_use": "Clinical decision support reference; clinician review required.",
        "review_status": "approved",
    },
    {
        "source_code": "medisentry_curated_ddi",
        "organization": "MediSentry Clinical Editorial",
        "source_name": "MediSentry Curated Ingredient Interaction Compendium",
        "source_type": "curated_compendium",
        "source_url": "internal://medisentry/ddi-compendium",
        "publication_version": "1.0.0",
        "license_name": "Internal Clinical Governance",
        "permitted_use": "Governed deterministic DDI evaluation.",
        "review_status": "approved",
    },
)

_DEFAULT_INTERACTIONS: tuple[dict[str, Any], ...] = (
    {
        "rule_code": "DDI-WARFARIN-NSAID",
        "ingredient_a": "ibuprofen",
        "ingredient_b": "warfarin",
        "severity": "high",
        "clinical_significance": "major",
        "mechanism": "Additive gastrointestinal mucosal injury and antiplatelet/anticoagulant bleeding synergy.",
        "suggested_action": "Avoid concurrent NSAID with warfarin; consider paracetamol if analgesia is needed and monitor INR closely.",
        "limitations": "Bleeding risk depends on dose, duration, and baseline GI/INR status.",
        "evidence_code": "EV-DDI-WARF-NSAID-01",
        "source_code": "fda_dailymed_labels",
        "locator": "Warfarin SPL Section 7 (Drug Interactions - NSAIDs)",
        "summary_text": "Concurrent NSAIDs (including ibuprofen) and warfarin increase serious GI and systemic bleeding risk.",
        "evidence_quality": "high",
    },
    {
        "rule_code": "DDI-WARFARIN-ASPIRIN",
        "ingredient_a": "aspirin",
        "ingredient_b": "warfarin",
        "severity": "high",
        "clinical_significance": "major",
        "mechanism": "Combined platelet inhibition and vitamin K antagonism substantially elevate haemorrhage risk.",
        "suggested_action": "Verify whether dual antithrombotic therapy is cardiology-indicated; monitor INR and bleeding signs.",
        "limitations": "Low-dose aspirin may be intentional in mechanical valve or recent ACS; do not stop without prescriber confirmation.",
        "evidence_code": "EV-DDI-WARF-ASA-01",
        "source_code": "fda_dailymed_labels",
        "locator": "Warfarin SPL Section 7 (Antiplatelet Agents)",
        "summary_text": "Aspirin co-administered with warfarin significantly increases major bleeding risk.",
        "evidence_quality": "high",
    },
    {
        "rule_code": "DDI-ACEI-SPIRONOLACTONE",
        "ingredient_a": "enalapril",
        "ingredient_b": "spironolactone",
        "severity": "moderate",
        "clinical_significance": "major",
        "mechanism": "Dual RAAS blockade impairs renal potassium excretion, risking hyperkalaemia.",
        "suggested_action": "Intended heart-failure combination requires baseline and serial serum potassium and renal function monitoring.",
        "limitations": "Risk escalates markedly when eGFR < 45 mL/min/1.73m2 or with potassium supplements.",
        "evidence_code": "EV-DDI-ACEI-SPIRO-01",
        "source_code": "medisentry_curated_ddi",
        "locator": "Section 4.2 Hyperkalaemia Risk Pairs",
        "summary_text": "ACE inhibitors with potassium-sparing diuretics (spironolactone) increase hyperkalaemia risk.",
        "evidence_quality": "high",
    },
    {
        "rule_code": "DDI-STATIN-MACROLIDE",
        "ingredient_a": "clarithromycin",
        "ingredient_b": "simvastatin",
        "severity": "high",
        "clinical_significance": "contraindicated",
        "mechanism": "Strong CYP3A4 inhibition by clarithromycin markedly raises simvastatin plasma levels and myopathy/rhabdomyolysis risk.",
        "suggested_action": "Avoid co-administration; hold simvastatin during clarithromycin course or use azithromycin if clinically appropriate.",
        "limitations": "Interaction applies specifically to CYP3A4-metabolized statins (simvastatin, atorvastatin).",
        "evidence_code": "EV-DDI-SIMVA-CLARI-01",
        "source_code": "fda_dailymed_labels",
        "locator": "Simvastatin SPL Section 4 & 7 (Strong CYP3A4 Inhibitors)",
        "summary_text": "Clarithromycin inhibits CYP3A4 metabolism of simvastatin, risking severe myopathy and rhabdomyolysis.",
        "evidence_quality": "high",
    },
)


def seed_default_clinical_evidence_and_interactions(
    db: Session,
    *,
    auto_approve: bool = False,
) -> None:
    """Idempotently seed demo clinical sources, evidence, and DDI rules (draft by default)."""
    target_status = "approved" if auto_approve else "draft"
    sources_by_code = {r.source_code: r for r in db.scalars(select(ClinicalSourceRow)).all()}
    for s in _DEFAULT_SOURCES:
        if s["source_code"] not in sources_by_code:
            row = ClinicalSourceRow(id=str(uuid4()), **s)
            db.add(row)
            sources_by_code[s["source_code"]] = row
    db.flush()

    ev_by_code = {r.evidence_code: r for r in db.scalars(select(ClinicalEvidenceRegistryRow)).all()}
    rule_by_code = {r.rule_code: r for r in db.scalars(select(ClinicalRuleRow)).all()}
    existing_ddi_rules = {r.rule_id: r for r in db.scalars(select(DrugInteractionRuleRow)).all()}

    for item in _DEFAULT_INTERACTIONS:
        src = sources_by_code[item["source_code"]]
        ev = ev_by_code.get(item["evidence_code"])
        if ev is None:
            ev = ClinicalEvidenceRegistryRow(
                id=str(uuid4()),
                evidence_code=item["evidence_code"],
                source_id=src.id,
                locator=item["locator"],
                summary_text=item["summary_text"],
                evidence_quality=item["evidence_quality"],
                applicable_concepts_json=json.dumps([item["ingredient_a"], item["ingredient_b"]]),
                limitations=item["limitations"],
                effective_date=date(2026, 1, 1),
                review_status=target_status,
            )
            db.add(ev)
            db.flush()
            ev_by_code[ev.evidence_code] = ev

        rule = rule_by_code.get(item["rule_code"])
        if rule is None:
            rule = ClinicalRuleRow(
                id=str(uuid4()),
                rule_code=item["rule_code"],
                version="1.0.0",
                rule_type="interaction",
                title=f"{item['ingredient_a'].title()} + {item['ingredient_b'].title()} Interaction",
                description=item["mechanism"],
                severity=item["severity"],
                clinical_significance=item["clinical_significance"],
                suggested_action=item["suggested_action"],
                status=target_status,
            )
            db.add(rule)
            db.flush()
            rule_by_code[rule.rule_code] = rule

            db.add(ClinicalRuleEvidenceRow(rule_id=rule.id, evidence_id=ev.id))

        if rule.id not in existing_ddi_rules:
            a_key, b_key = sorted((item["ingredient_a"].lower(), item["ingredient_b"].lower()))
            db.add(
                DrugInteractionRuleRow(
                    id=str(uuid4()),
                    rule_id=rule.id,
                    ingredient_a_key=a_key,
                    ingredient_b_key=b_key,
                    severity=item["severity"],
                    clinical_significance=item["clinical_significance"],
                    mechanism=item["mechanism"],
                    suggested_action=item["suggested_action"],
                    limitations=item["limitations"],
                    evidence_status=target_status,
                )
            )
    db.flush()


seed_demo_clinical_evidence_and_interactions = seed_default_clinical_evidence_and_interactions
