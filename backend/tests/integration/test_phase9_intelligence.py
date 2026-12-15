from __future__ import annotations

from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.authorization.permissions import AuthorizationContext
from app.db.models import (
    Base,
    MedicationConceptIngredientRow,
    MedicationConceptRow,
    MedicationIngredientRow,
    MedicationProductRow,
    OrganizationMembershipRow,
    OrganizationRow,
    PatientAccessRow,
    PatientMedicationRow,
    PatientRow,
    ProfileRow,
    RoleRow,
)
from app.medications.burden import analyze_patient_medication_burden
from app.medications.entities import (
    detect_identity_conflicts,
    extract_medication_entity,
    resolve_abbreviation,
)
from app.medications.graph import GraphEdge, MedicationKnowledgeGraphStore
from app.medications.intelligence import rank_candidates_ml, train_and_evaluate_rankers
from app.medications.orchestrator import analyze_medication_intelligence


def _mem_db() -> Session:
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)()


def test_9_1_entity_combination_abbreviations_and_no_route_inference() -> None:
    # 1. Combination product preserves separate ingredient amounts and never infers route from tablet
    ident, _abbrs, missing = extract_medication_entity(
        "BrandX 500 mg/125 mg tablet",
        known_ingredients=["Amoxicillin", "Clavulanate"],
    )
    assert ident.dosage_form == "tablet"
    assert ident.route is None
    assert "route" in missing
    assert len(ident.ingredients) == 2
    assert ident.ingredients[0].amount == 500.0 and ident.ingredients[0].unit == "mg"
    assert ident.ingredients[1].amount == 125.0 and ident.ingredients[1].unit == "mg"

    # 2. Context-aware OD abbreviation
    od_eye = resolve_abbreviation("OD", context_text="Eye drops OD")
    assert od_eye is not None and od_eye.ambiguous is True and od_eye.normalized_value is None

    od_tab = resolve_abbreviation("OD", context_text="Tab Metformin 500 mg OD")
    assert od_tab is not None and od_tab.ambiguous is False and od_tab.normalized_value == "once_daily"

    # 3. Conflict detection: single vs combo & strength mismatch
    id_a, _, _ = extract_medication_entity("BrandX 500 mg/125 mg tablet", known_ingredients=["Amoxicillin", "Clavulanate"])
    id_b, _, _ = extract_medication_entity("Amoxicillin 500 mg capsule", known_ingredients=["Amoxicillin"])
    conflicts = detect_identity_conflicts(id_a, id_b)
    c_types = {c.conflict_type for c in conflicts}
    assert "ingredient_conflict" in c_types
    assert "dosage_form_conflict" in c_types


def test_9_2_ml_training_calibration_and_contradiction_abstention() -> None:
    report = train_and_evaluate_rankers()
    lgbm_m = report["experiments"]["lightgbm_isotonic"]
    heur_m = report["experiments"]["heuristic_baseline"]
    assert lgbm_m["recall_at_1"] == 1.0
    assert lgbm_m["brier_score"] < heur_m["brier_score"]

    # Hard contradiction guard prevents auto-confirmation even if text is nearly identical
    cands = [
        {
            "target_id": "c-850",
            "target_type": "concept",
            "canonical_name": "Metformin 850 mg Tablet",
            "concept_id": "c-850",
            "ingredients": ["metformin"],
            "strength_text": "850 mg",
            "dosage_form": "tablet",
            "route": "oral",
        }
    ]
    ranked, status, reason = rank_candidates_ml(
        "Metformin 500 mg Tablet oral",
        cands,
        query_ingredients=["metformin"],
    )
    assert status == "hard_contradiction"
    assert reason is not None
    assert "strength_conflict" in ranked[0].contradiction_flags

    # Empty candidates -> no_candidate
    ranked_empty, status_empty, _ = rank_candidates_ml("UnknownMed", [])
    assert ranked_empty == []
    assert status_empty == "no_candidate"


def test_9_3_9_4_graph_provenance_rollback_burden_and_orchestrator() -> None:
    db = _mem_db()
    org_id, role_id, patient_id = str(uuid4()), str(uuid4()), str(uuid4())
    user_a, user_b = uuid4(), uuid4()
    db.add(OrganizationRow(id=org_id, name="Phase9 Clinic", slug=f"p9-{org_id[:8]}", status="active"))
    db.add(RoleRow(id=role_id, name="clinician", description="Clinician"))
    db.add(ProfileRow(id=str(user_a), email="p9a@clinic.org", display_name="Dr 9A", status="active"))
    db.add(ProfileRow(id=str(user_b), email="p9b@clinic.org", display_name="Dr 9B", status="active"))
    db.add(OrganizationMembershipRow(id=str(uuid4()), organization_id=org_id, user_id=str(user_a), role_id=role_id, status="active"))
    db.add(OrganizationMembershipRow(id=str(uuid4()), organization_id=org_id, user_id=str(user_b), role_id=role_id, status="active"))
    db.add(PatientRow(id=patient_id, organization_id=org_id, created_by=str(user_a), display_name="Elder Patient", age=72))
    db.add(PatientAccessRow(id=str(uuid4()), organization_id=org_id, patient_id=patient_id, user_id=str(user_a), access_level="read", granted_by=str(user_a)))

    # Catalogue + Graph seed
    ing_glip = MedicationIngredientRow(id=str(uuid4()), canonical_name="Glipizide", normalized_name="glipizide", drug_class="Sulfonylurea", is_active=True)
    ing_glim = MedicationIngredientRow(id=str(uuid4()), canonical_name="Glimepiride", normalized_name="glimepiride", drug_class="Sulfonylurea", is_active=True)
    c_glip = MedicationConceptRow(id=str(uuid4()), concept_name="Glipizide 5 mg Tablet", normalized_name="glipizide 5 mg tablet", strength_text="5 mg", dosage_form="tablet", route="oral", concept_type="clinical_drug", is_active=True)
    db.add_all([ing_glip, ing_glim, c_glip])
    db.flush()
    db.add(MedicationConceptIngredientRow(concept_id=c_glip.id, ingredient_id=ing_glip.id, ingredient_role="active", is_active_ingredient=True))
    db.add(MedicationProductRow(id=str(uuid4()), product_name="Glytop 5", normalized_product_name="glytop 5", concept_id=c_glip.id))

    # Patient meds: duplicate sulfonylurea class + missing frequency
    db.add(PatientMedicationRow(id=str(uuid4()), patient_id=patient_id, original_name="Glipizide 5 mg Tablet", normalized_name="glipizide", strength="5 mg", dose="1 tablet", frequency="OD", route="oral", status="active", resolution_status="confirmed"))
    db.add(PatientMedicationRow(id=str(uuid4()), patient_id=patient_id, original_name="Glimepiride 1 mg Tablet", normalized_name="glimepiride", strength="1 mg", dose="1 tablet", frequency=None, route="oral", status="active", resolution_status="confirmed"))
    db.commit()

    perms = frozenset({"patient.read"})
    ctx_a = AuthorizationContext(user_id=user_a, organization_id=UUID(org_id), membership_id=uuid4(), permissions=perms, role_keys=frozenset({"clinician"}))
    ctx_b = AuthorizationContext(user_id=user_b, organization_id=UUID(org_id), membership_id=uuid4(), permissions=perms, role_keys=frozenset({"clinician"}))

    # Graph build + expired edge rejection + rollback
    store = MedicationKnowledgeGraphStore()
    snap1 = store.build_from_catalogue(db, graph_version="kg-v1")
    assert len(snap1.edges) >= 3

    expired_edge = GraphEdge(
        relationship_id="exp-1",
        edge_type="INTERACTION_EVIDENCE_FOR",
        source_node_id=f"ing:{ing_glip.id}",
        target_node_id=f"ing:{ing_glim.id}",
        source_id="src-1",
        source_name="Old Ref",
        source_location="ref#1",
        source_version="1.0",
        publication_date="2020-01-01",
        review_date="2020-01-01",
        evidence_type="interaction",
        review_status="approved",
        effective_until="2021-01-01",
    )
    snap2 = store.publish_snapshot(graph_version="kg-v2", nodes=snap1.nodes, candidate_edges=[expired_edge])
    assert len(snap2.edges) == 0
    assert snap2.rejected_edges[0]["reason"] == "expired_evidence"

    rolled = store.rollback_to("kg-v1")
    assert rolled.graph_version == "kg-v1" and store.active_version == "kg-v1"

    # Burden analysis detects duplicate Sulfonylurea class, Beers screening (age 72), and missing frequency
    burden = analyze_patient_medication_burden(db, ctx_a, patient_id, graph_store=store)
    cats = {i["category"] for i in burden["indicators"]}
    assert "therapeutic_class_duplication" in cats
    assert "pim_screening" in cats
    assert "complexity" in cats
    # Patient medications never mutated
    assert len(db.scalars(select(PatientMedicationRow).where(PatientMedicationRow.patient_id == patient_id)).all()) == 2

    # Unauthorized user blocked
    with pytest.raises(HTTPException) as exc_unauth:
        analyze_patient_medication_burden(db, ctx_b, patient_id, graph_store=store)
    assert exc_unauth.value.status_code == 404

    # Unified orchestrator
    unified = analyze_medication_intelligence(
        db,
        ctx_a,
        "Glipizide 5 mg Tablet oral",
        patient_id=patient_id,
        known_ingredients=["glipizide"],
        graph_store=store,
    )
    assert unified.graph_version == "kg-v1"
    assert len(unified.graph_relationships) > 0
    assert len(unified.burden_indicators) > 0
