from __future__ import annotations

import pickle
from pathlib import Path
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.dependencies import get_current_user
from app.auth.schemas import AuthenticatedUser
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
    PermissionRow,
    ProfileRow,
    RolePermissionRow,
    RoleRow,
)
from app.db.session import get_db
from app.main import app
from app.medications.burden import analyze_patient_medication_burden
from app.medications.graph import MedicationKnowledgeGraphStore
from app.medications.intelligence import rank_candidates_ml
from app.medications.intelligence.trainer import train_and_evaluate_rankers


def _mem_db() -> Session:
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)()


def test_phase9_empty_catalogue_burden_and_artifact_version_fallback(tmp_path: Path) -> None:
    db = _mem_db()
    org_id, role_id, patient_id = str(uuid4()), str(uuid4()), str(uuid4())
    user_a = uuid4()
    db.add(OrganizationRow(id=org_id, name="Empty Cat Clinic", slug=f"ec-{org_id[:8]}", status="active"))
    db.add(RoleRow(id=role_id, name="clinician", description="Clinician"))
    db.add(ProfileRow(id=str(user_a), email="ec@clinic.org", display_name="Dr EC", status="active"))
    db.add(OrganizationMembershipRow(id=str(uuid4()), organization_id=org_id, user_id=str(user_a), role_id=role_id, status="active"))
    db.add(PatientRow(id=patient_id, organization_id=org_id, created_by=str(user_a), display_name="EC Patient", age=70))
    db.add(PatientAccessRow(id=str(uuid4()), organization_id=org_id, patient_id=patient_id, user_id=str(user_a), access_level="read", granted_by=str(user_a)))
    db.add(PatientMedicationRow(id=str(uuid4()), patient_id=patient_id, original_name="Metformin 500 mg Tablet", normalized_name="metformin", strength="500 mg", dose="1 tablet", frequency="BD", route="oral", status="active", resolution_status="confirmed"))
    db.commit()

    ctx_a = AuthorizationContext(user_id=user_a, organization_id=UUID(org_id), membership_id=uuid4(), permissions=frozenset({"patient.read"}), role_keys=frozenset({"clinician"}))
    empty_store = MedicationKnowledgeGraphStore()
    empty_store.build_from_catalogue(db)

    burden = analyze_patient_medication_burden(db, ctx_a, patient_id, graph_store=empty_store)
    assert "graph_catalogue_unavailable" in burden["missing_patient_context"]
    assert any(i["indicator_id"] == "burden-graph-unavailable" for i in burden["indicators"])

    # Mismatched feature_version artifact must fall back safely to heuristic
    bad_pkl = tmp_path / "ranker_model.pkl"
    with bad_pkl.open("wb") as f:
        pickle.dump({"feature_version": "stale-v0", "model_version": "old", "estimator": object()}, f)
    ranked, _status, _reason = rank_candidates_ml(
        "Metformin 500 mg Tablet",
        [{"target_id": "1", "canonical_name": "Metformin 500 mg Tablet", "ingredients": ["metformin"]}],
        artifact_dir=tmp_path,
    )
    assert "heuristic-fallback" in ranked[0].model_version

    # Training report must NOT auto-approve
    rep = train_and_evaluate_rankers(artifact_dir=tmp_path / "train_out")
    assert rep["approval_status"] == "pending_governance_review"
    assert rep["experiments"]["lightgbm_isotonic"]["queries"] >= 15


def test_phase9_http_endpoints_and_graph_provenance_dates() -> None:
    db = _mem_db()
    org_id, role_id, patient_id = str(uuid4()), str(uuid4()), str(uuid4())
    user_a, user_b = uuid4(), uuid4()
    perm_id = str(uuid4())
    db.add(OrganizationRow(id=org_id, name="API9 Clinic", slug=f"a9-{org_id[:8]}", status="active"))
    db.add(RoleRow(id=role_id, name="clinician", description="Clinician"))
    db.add(PermissionRow(id=perm_id, code="patient.read"))
    db.flush()
    db.add(RolePermissionRow(role_id=role_id, permission_id=perm_id))
    db.add(ProfileRow(id=str(user_a), email="a9@clinic.org", display_name="Dr A9", status="active"))
    db.add(ProfileRow(id=str(user_b), email="b9@clinic.org", display_name="Dr B9", status="active"))
    db.add(OrganizationMembershipRow(id=str(uuid4()), organization_id=org_id, user_id=str(user_a), role_id=role_id, status="active"))
    db.add(OrganizationMembershipRow(id=str(uuid4()), organization_id=org_id, user_id=str(user_b), role_id=role_id, status="active"))
    db.add(PatientRow(id=patient_id, organization_id=org_id, created_by=str(user_a), display_name="API9 Patient", age=68))
    db.add(PatientAccessRow(id=str(uuid4()), organization_id=org_id, patient_id=patient_id, user_id=str(user_a), access_level="read", granted_by=str(user_a)))

    ing = MedicationIngredientRow(id=str(uuid4()), canonical_name="Metformin", normalized_name="metformin", drug_class="Biguanide", is_active=True)
    con = MedicationConceptRow(id=str(uuid4()), concept_name="Metformin 500 mg Tablet", normalized_name="metformin 500 mg tablet", strength_text="500 mg", dosage_form="tablet", route="oral", concept_type="clinical_drug", is_active=True)
    db.add_all([ing, con])
    db.flush()
    db.add(MedicationConceptIngredientRow(concept_id=con.id, ingredient_id=ing.id, ingredient_role="active", is_active_ingredient=True))
    db.add(MedicationProductRow(id=str(uuid4()), product_name="Glycomet 500", normalized_product_name="glycomet 500", concept_id=con.id))
    db.add(PatientMedicationRow(id=str(uuid4()), patient_id=patient_id, original_name="Metformin 500 mg Tablet", normalized_name="metformin", strength="500 mg", dose="1 tablet", frequency="BD", route="oral", status="active", resolution_status="confirmed"))
    db.commit()

    store = MedicationKnowledgeGraphStore()
    snap = store.build_from_catalogue(db)
    assert all(e.review_date is None for e in snap.edges)

    current_user_id = {"uid": user_a}
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(id=current_user_id["uid"], email="a9@clinic.org", role="authenticated")
    headers = {"X-Organization-Id": org_id}

    try:
        client = TestClient(app)

        r1 = client.post("/medications/intelligence/entities/extract", json={"raw_text": "BrandX 500 mg/125 mg tablet"}, headers=headers)
        assert r1.status_code == 200
        assert r1.json()["identity"]["route"] is None

        r2 = client.post(
            "/medications/intelligence/entities/compare",
            json={"left_text": "Metformin 500 mg tablet", "right_text": "Metformin 850 mg tablet"},
            headers=headers,
        )
        assert r2.status_code == 200
        assert any(c["conflict_type"] == "strength_conflict" for c in r2.json()["conflicts"])

        r3 = client.get("/medications/intelligence/graph/query", params={"q": "metformin"}, headers=headers)
        assert r3.status_code == 200
        assert len(r3.json()["matches"]) > 0

        r4 = client.post(
            "/medications/intelligence/analyze",
            json={"raw_text": "Metformin 500 mg Tablet oral", "patient_id": patient_id, "known_ingredients": ["metformin"]},
            headers=headers,
        )
        assert r4.status_code == 200
        assert r4.json()["entity_model_version"] == "entity-9.1.0"

        r5 = client.get(f"/patients/{patient_id}/burden", headers=headers)
        assert r5.status_code == 200
        assert r5.json()["counts"]["active_medications"] == 1

        # Cross-user without patient access -> 404
        current_user_id["uid"] = user_b
        r_denied = client.get(f"/patients/{patient_id}/burden", headers=headers)
        assert r_denied.status_code == 404

        # Malformed request -> 422
        r_bad = client.post("/medications/intelligence/entities/extract", json={"raw_text": ""}, headers=headers)
        assert r_bad.status_code == 422
    finally:
        app.dependency_overrides.clear()
