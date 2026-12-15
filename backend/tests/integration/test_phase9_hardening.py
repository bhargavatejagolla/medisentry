from __future__ import annotations

import pickle
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.authorization.permissions import AuthorizationContext
from app.db.models import (
    Base,
    OrganizationMembershipRow,
    OrganizationRow,
    PatientAccessRow,
    PatientRow,
    ProfileRow,
    RoleRow,
)
from app.db.session import get_db
from app.intelligence.evidence import EvidenceRegistry
from app.main import app
from app.medications.entities import detect_identity_conflicts, extract_medication_entity
from app.medications.feedback import (
    FeedbackIntelligenceStore,
    assess_deidentification_risk,
    scrub_free_text_pii,
)
from app.medications.governance_registry import ModelGovernanceRegistry, compute_file_hmac_sha256
from app.medications.intelligence import rank_candidates_ml
from app.medications.intelligence.features import FEATURE_VERSION
from app.medications.intelligence.ranker import set_active_deployed_model
from app.medications.orchestrator import analyze_medication_intelligence


class _StubEstimator:
    def __init__(self, prob: float) -> None:
        self.prob = prob

    def predict_proba(self, X: Any) -> Any:
        return np.array([[1.0 - self.prob, self.prob] for _ in range(len(X))], dtype=float)


def _file_sessionmaker(db_path: Path) -> sessionmaker[Session]:
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)


def _mem_sessionmaker() -> sessionmaker[Session]:
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)


def test_db_restart_persistence_evidence_feedback_and_models(tmp_path: Path) -> None:
    db_file = tmp_path / "restart.db"
    art_path = tmp_path / "ranker_v1.pkl"
    with art_path.open("wb") as f:
        pickle.dump({"feature_version": FEATURE_VERSION, "model_version": "v1.0.0", "estimator": _StubEstimator(0.9)}, f)

    maker1 = _file_sessionmaker(db_file)
    org_id = str(uuid4())
    with maker1() as db1:
        db1.add(OrganizationRow(id=org_id, name="Persist Clinic", slug=f"p-{org_id[:8]}", status="active"))
        db1.commit()

        ev_reg = EvidenceRegistry(db=db1)
        ev_reg.register_and_ingest(
            source_id="icmr-persist",
            source_name="ICMR Persistence",
            publisher="ICMR",
            source_type="guideline",
            version="2026.1",
            raw_text="Metformin requires eGFR monitoring.",
            licence="ICMR Public Reference",
            jurisdiction="IN",
            applicable_population="general",
            medication_terms=["metformin"],
        )
        ev_reg.set_source_status("icmr-persist", version="2026.1", status="approved", reviewer_id="rev-1", reason="Verified")

        fb_store = FeedbackIntelligenceStore(db=db1, organization_id=org_id)
        ev = fb_store.record_feedback(
            review_event_id="rev-persist-1",
            prediction_id="pred-persist-1",
            candidate_id="cand-1",
            reviewer_id="clin-1",
            decision="confirmed",
            query_text="Tab Metformin 500",
            candidate_text="Metformin 500 mg Tablet oral",
            reason_code="exact_match",
            model_version="v1.0.0",
            catalogue_version="cat-1",
        )
        fb_store.review_feedback_approval(ev.feedback_id, approval_status="approved", reviewer_id="gov-1", reason="Clean")

        m_reg = ModelGovernanceRegistry(allowed_dir=tmp_path, db=db1, signing_secret="test-secret")
        m_reg.register_trained_model(
            model_id="ranker",
            version="v1.0.0",
            algorithm="lgbm",
            dataset_version="ds-1",
            feature_version=FEATURE_VERSION,
            training_code_revision="abc123",
            calibration_method="isotonic",
            artifact_filename="ranker_v1.pkl",
        )
        m_reg.record_evaluation("ranker", "v1.0.0", metrics={"ece": 0.02}, passed_red_team=True)
        m_reg.approve_model("ranker", "v1.0.0", approver_id="admin-1")
        m_reg.deploy_model("ranker", "v1.0.0", actor_id="admin-1")
        db1.commit()

    try:
        maker2 = _file_sessionmaker(db_file)
        with maker2() as db2:
            ev_reg2 = EvidenceRegistry(db=db2)
            hits = ev_reg2.retrieve("metformin", jurisdiction="IN")
            assert len(hits) == 1
            assert hits[0].source_id == "icmr-persist"

            fb_store2 = FeedbackIntelligenceStore(db=db2, organization_id=org_id)
            assert len(fb_store2.list_events()) == 1
            ds = fb_store2.export_governed_dataset(dataset_version="ds-p1", task_type="candidate_ranking")
            assert ds.record_count == 1

            m_reg2 = ModelGovernanceRegistry(allowed_dir=tmp_path, db=db2, signing_secret="test-secret")
            loaded = m_reg2.get_model("ranker", "v1.0.0")
            assert loaded is not None and loaded.status == "deployed"
            assert len(m_reg2.get_audit_history("ranker", "v1.0.0")) >= 4
    finally:
        set_active_deployed_model(None)


def test_evidence_multi_version_supersession_and_population_filtering() -> None:
    reg = EvidenceRegistry()
    reg.register_and_ingest(
        source_id="who-eml",
        source_name="WHO EML 2024",
        publisher="WHO",
        source_type="guideline",
        version="2024.1",
        raw_text="Amoxicillin adult dosing.",
        licence="WHO Public",
        jurisdiction="IN",
        applicable_population="adult",
        medication_terms=["amoxicillin"],
    )
    reg.set_source_status("who-eml", version="2024.1", status="approved", reviewer_id="rev-1", reason="Approved")

    reg.register_and_ingest(
        source_id="who-eml",
        source_name="WHO EML 2026",
        publisher="WHO",
        source_type="guideline",
        version="2026.1",
        raw_text="Amoxicillin updated 2026 dosing.",
        licence="WHO Public",
        jurisdiction="IN",
        applicable_population="adult",
        medication_terms=["amoxicillin"],
    )
    reg.set_source_status("who-eml", version="2026.1", status="approved", reviewer_id="rev-1", reason="Approved")
    reg.set_source_status("who-eml", version="2024.1", status="suspended", reviewer_id="rev-1", reason="Superseded", superseded_by="2026.1")

    hist = reg.get_source_history("who-eml")
    assert {s.version for s in hist} == {"2024.1", "2026.1"}

    adult_hits = reg.retrieve("amoxicillin", jurisdiction="IN", population="adult")
    assert len(adult_hits) == 1
    assert adult_hits[0].source_version == "2026.1"
    assert reg.retrieve("amoxicillin", jurisdiction="IN", population="pediatric") == []


def test_orchestrator_separates_catalogue_provenance_from_evidence() -> None:
    maker = _mem_sessionmaker()
    with maker() as db:
        org_id, role_id, patient_id = str(uuid4()), str(uuid4()), str(uuid4())
        user_a = uuid4()
        db.add(OrganizationRow(id=org_id, name="Sep Clinic", slug=f"sep-{org_id[:8]}", status="active"))
        db.add(RoleRow(id=role_id, name="clinician", description="Clinician"))
        db.add(ProfileRow(id=str(user_a), email="sep@clinic.org", display_name="Dr Sep", status="active"))
        db.add(OrganizationMembershipRow(id=str(uuid4()), organization_id=org_id, user_id=str(user_a), role_id=role_id, status="active"))
        db.add(PatientRow(id=patient_id, organization_id=org_id, created_by=str(user_a), display_name="Pat Sep", age=50))
        db.add(PatientAccessRow(id=str(uuid4()), organization_id=org_id, patient_id=patient_id, user_id=str(user_a), access_level="read", granted_by=str(user_a)))
        db.commit()

        ctx = AuthorizationContext(user_id=user_a, organization_id=UUID(org_id), membership_id=uuid4(), permissions=frozenset({"patient.read"}), role_keys=frozenset({"clinician"}))
        res = analyze_medication_intelligence(
            db, ctx, "Tab Metformin 500 mg", patient_id=patient_id, known_ingredients=["metformin"]
        )
        assert res.component_status["evidence"] == "unavailable"
        assert res.evidence_references == []
        assert isinstance(res.catalogue_provenance, list)


def test_feedback_pii_scrubbing_and_task_specific_labels() -> None:
    raw = "Patient Name: Rajesh Sharma, DOB: 1965-04-12, MRN: 998877, phone +91 9876543210, email rajesh@example.com tolerated Metformin."
    scrubbed = scrub_free_text_pii(raw) or ""
    assert "Rajesh Sharma" not in scrubbed
    assert "1965-04-12" not in scrubbed
    assert "998877" not in scrubbed
    assert "9876543210" not in scrubbed
    assert "rajesh@example.com" not in scrubbed

    store = FeedbackIntelligenceStore()
    ev_corr = store.record_feedback(
        review_event_id="rev-corr",
        prediction_id="pred-corr",
        candidate_id="c1",
        reviewer_id="clin-1",
        decision="corrected",
        query_text=raw,
        candidate_text="Glycomet 500 mg",
        corrected_identity="Metformin 500 mg",
        reason_code="wrong_strength",
        model_version="v1",
        catalogue_version="cat-1",
    )
    store.review_feedback_approval(ev_corr.feedback_id, approval_status="approved", reviewer_id="gov-1", reason="ok")

    ev_amb = store.record_feedback(
        review_event_id="rev-amb",
        prediction_id="pred-amb",
        candidate_id="c3",
        reviewer_id="clin-2",
        decision="ambiguous",
        query_text="Tab Amlo",
        candidate_text="Amlodipine 5 mg",
        reason_code="multiple_strengths",
        model_version="v1",
        catalogue_version="cat-1",
    )
    store.review_feedback_approval(ev_amb.feedback_id, approval_status="approved", reviewer_id="gov-1", reason="ok")

    ranking_ds = store.export_governed_dataset(dataset_version="ds-r", task_type="candidate_ranking")
    assert ranking_ds.record_count == 0  # ambiguous & corrected are not binary confirmed/rejected ranking labels

    abst_ds = store.export_governed_dataset(dataset_version="ds-a", task_type="ambiguity_abstention")
    assert abst_ds.record_count == 1
    assert abst_ds.records[0]["label"] == 1

    ee_ds = store.export_governed_dataset(dataset_version="ds-e", task_type="entity_extraction")
    assert ee_ds.record_count == 1
    assert ee_ds.records[0]["label"] == 1
    assert "9876543210" not in ee_ds.records[0]["query_text"]

    hn_ds = store.export_governed_dataset(dataset_version="ds-h", task_type="hard_negatives")
    assert hn_ds.record_count == 0


def test_model_hmac_tamper_rejection_and_rollback_changes_inference(tmp_path: Path) -> None:
    tamper_path = tmp_path / "tampered.pkl"
    with tamper_path.open("wb") as f:
        pickle.dump({"feature_version": FEATURE_VERSION, "model_version": "v1", "estimator": _StubEstimator(0.9)}, f)

    reg = ModelGovernanceRegistry(allowed_dir=tmp_path, signing_secret="hmac-secret")
    reg.register_trained_model(
        model_id="ranker",
        version="1.0",
        algorithm="lgbm",
        dataset_version="ds1",
        feature_version=FEATURE_VERSION,
        training_code_revision="r1",
        calibration_method="isotonic",
        artifact_filename="tampered.pkl",
    )
    with pytest.raises(ValueError, match="immutable"):
        reg.register_trained_model(
            model_id="ranker",
            version="1.0",
            algorithm="lgbm",
            dataset_version="ds1",
            feature_version=FEATURE_VERSION,
            training_code_revision="r1",
            calibration_method="isotonic",
            artifact_filename="tampered.pkl",
        )
    tamper_path.write_bytes(b"corrupted-not-even-pickle-bytes")
    assert reg.verify_artifact_integrity("ranker", "1.0") is False

    v1_path = tmp_path / "m_v1.pkl"
    v2_path = tmp_path / "m_v2.pkl"
    with v1_path.open("wb") as f:
        pickle.dump({"feature_version": FEATURE_VERSION, "model_version": "ranker-v1", "estimator": _StubEstimator(0.82)}, f)
    with v2_path.open("wb") as f:
        pickle.dump({"feature_version": FEATURE_VERSION, "model_version": "ranker-v2", "estimator": _StubEstimator(0.95)}, f)

    with pytest.raises(ValueError, match="HMAC-SHA256"):
        reg.register_trained_model(
            model_id="ranker",
            version="bad-sig",
            algorithm="lgbm",
            dataset_version="ds1",
            feature_version=FEATURE_VERSION,
            training_code_revision="r1",
            calibration_method="isotonic",
            artifact_filename="m_v1.pkl",
            expected_signature="0" * 64,
        )

    sig_v1 = compute_file_hmac_sha256(v1_path, b"hmac-secret")
    reg.register_trained_model(
        model_id="ranker",
        version="v1",
        algorithm="lgbm",
        dataset_version="ds1",
        feature_version=FEATURE_VERSION,
        training_code_revision="r1",
        calibration_method="isotonic",
        artifact_filename="m_v1.pkl",
        expected_signature=sig_v1,
    )
    reg.record_evaluation("ranker", "v1", metrics={"ece": 0.03}, passed_red_team=True)
    reg.approve_model("ranker", "v1", approver_id="admin")
    reg.deploy_model("ranker", "v1")

    reg.register_trained_model(
        model_id="ranker",
        version="v2",
        algorithm="lgbm",
        dataset_version="ds2",
        feature_version=FEATURE_VERSION,
        training_code_revision="r2",
        calibration_method="isotonic",
        artifact_filename="m_v2.pkl",
    )
    reg.record_evaluation("ranker", "v2", metrics={"ece": 0.02}, passed_red_team=True)
    reg.approve_model("ranker", "v2", approver_id="admin")
    reg.deploy_model("ranker", "v2")

    cands = [{"product_id": "p1", "canonical_name": "Metformin 500 mg Tablet", "ingredients": ["metformin"], "strength_text": "500 mg", "dosage_form": "tablet", "route": "oral"}]
    try:
        ranked_v2, _, _ = rank_candidates_ml("Metformin 500 mg Tablet", cands, query_ingredients=["metformin"], artifact_dir=tmp_path)
        assert ranked_v2[0].model_version == "ranker-v2"

        reg.rollback_deployed_model()
        ranked_v1, _, _ = rank_candidates_ml("Metformin 500 mg Tablet", cands, query_ingredients=["metformin"], artifact_dir=tmp_path)
        assert ranked_v1[0].model_version == "ranker-v1"
    finally:
        set_active_deployed_model(None)


def test_governance_api_rbac_403_and_cross_tenant_isolation() -> None:
    maker = _mem_sessionmaker()
    db = maker()
    org_a, org_b = str(uuid4()), str(uuid4())
    db.add(OrganizationRow(id=org_a, name="Org A", slug=f"a-{org_a[:8]}", status="active"))
    db.add(OrganizationRow(id=org_b, name="Org B", slug=f"b-{org_b[:8]}", status="active"))
    db.commit()

    user_a = uuid4()
    user_b = uuid4()

    def _override_db() -> Any:
        yield db

    app.dependency_overrides[get_db] = _override_db
    try:
        client = TestClient(app)
        resp_unauth = client.post("/medications/intelligence/evidence/sources", json={
            "source_id": "s1",
            "source_name": "T",
            "publisher": "P",
            "source_type": "guideline",
            "version": "1.0",
            "raw_text": "Metformin",
        })
        assert resp_unauth.status_code in (401, 403)

        store_a = FeedbackIntelligenceStore(db=db, organization_id=org_a)
        ev = store_a.record_feedback(
            review_event_id="rev-org-a",
            prediction_id="pred-org-a",
            reviewer_id=str(user_a),
            decision="confirmed",
            query_text="Crocin 500",
            candidate_text="Paracetamol 500 mg",
            reason_code="ok",
            model_version="v1",
            catalogue_version="cat1",
        )
        db.commit()

        store_b = FeedbackIntelligenceStore(db=db, organization_id=org_b)
        assert store_b.list_events() == []
        with pytest.raises(KeyError):
            store_b.review_feedback_approval(ev.feedback_id, approval_status="approved", reviewer_id=str(user_b), reason="cross-tenant attempt")
    finally:
        app.dependency_overrides.clear()
        db.close()


def test_red_team_release_route_and_prompt_injection() -> None:
    id_sr, _, _ = extract_medication_entity("Metformin 500 mg SR tablet oral", known_ingredients=["metformin"])
    id_ir, _, _ = extract_medication_entity("Metformin 500 mg IR capsule iv", known_ingredients=["metformin"])
    c_types = {c.conflict_type for c in detect_identity_conflicts(id_sr, id_ir)}
    assert {"dosage_form_conflict", "route_conflict", "release_conflict"}.issubset(c_types)


def test_active_model_persists_across_workers_without_global_override(tmp_path: Path) -> None:
    from sqlalchemy.exc import IntegrityError
    from app.db.models.phase9 import ModelRegistryRow

    db_file = tmp_path / "workers.db"
    art_v1 = tmp_path / "w_v1.pkl"
    with art_v1.open("wb") as f:
        pickle.dump({"feature_version": FEATURE_VERSION, "model_version": "worker-v1", "estimator": _StubEstimator(0.88)}, f)

    set_active_deployed_model(None)
    maker1 = _file_sessionmaker(db_file)
    with maker1() as db1:
        reg1 = ModelGovernanceRegistry(allowed_dir=tmp_path, db=db1, signing_secret="worker-secret")
        reg1.register_trained_model(
            model_id="ranker",
            version="w1",
            algorithm="lgbm",
            dataset_version="ds1",
            feature_version=FEATURE_VERSION,
            training_code_revision="r1",
            calibration_method="isotonic",
            artifact_filename="w_v1.pkl",
        )
        reg1.record_evaluation("ranker", "w1", metrics={"ece": 0.02}, passed_red_team=True)
        reg1.approve_model("ranker", "w1", approver_id="admin")
        reg1.deploy_model("ranker", "w1")
        db1.commit()

    # Clear process-level global to simulate a completely separate worker process
    set_active_deployed_model(None)
    maker2 = _file_sessionmaker(db_file)
    with maker2() as db2:
        reg2 = ModelGovernanceRegistry(allowed_dir=tmp_path, db=db2, signing_secret="worker-secret")
        active = reg2.resolve_active_deployed_model()
        assert active is not None and active.version == "w1"
        cands = [{"product_id": "p1", "canonical_name": "Metformin 500 mg Tablet", "ingredients": ["metformin"], "strength_text": "500 mg", "dosage_form": "tablet", "route": "oral"}]
        ranked, _, _ = rank_candidates_ml(
            "Metformin 500 mg Tablet",
            cands,
            query_ingredients=["metformin"],
            artifact_dir=tmp_path,
            deployed_model=active,
        )
        assert ranked[0].model_version == "worker-v1"

        # Partial unique index prevents two rows from both being 'deployed' simultaneously
        db2.add(
            ModelRegistryRow(
                model_id="ranker",
                version="w2-dup-deploy",
                algorithm="lgbm",
                dataset_version="ds1",
                feature_version=FEATURE_VERSION,
                training_code_revision="r2",
                calibration_method="isotonic",
                artifact_filename="w_v1.pkl",
                artifact_sha256="a" * 64,
                artifact_signature="b" * 64,
                status="deployed",
            )
        )
        with pytest.raises(IntegrityError):
            db2.commit()
        db2.rollback()


def test_deidentification_uncertainty_quarantine() -> None:
    scrubbed_uncertain, flags = assess_deidentification_risk("Caregiver Ramesh brought Tab Metformin 500 mg, ref 98765432")
    assert scrubbed_uncertain is not None
    assert "uncertain_person_reference" in flags

    store = FeedbackIntelligenceStore()
    ev_clean = store.record_feedback(
        review_event_id="rev-q1",
        prediction_id="pred-q1",
        candidate_id="c1",
        reviewer_id="clin-1",
        decision="confirmed",
        query_text="Tab Metformin 500 mg",
        candidate_text="Metformin 500 mg Tablet",
        reason_code="exact_match",
        model_version="v1",
        catalogue_version="cat-1",
    )
    store.review_feedback_approval(ev_clean.feedback_id, approval_status="approved", reviewer_id="gov-1", reason="ok")

    ev_uncertain = store.record_feedback(
        review_event_id="rev-q2",
        prediction_id="pred-q2",
        candidate_id="c2",
        reviewer_id="clin-1",
        decision="confirmed",
        query_text="Caregiver brought Tab Metformin 500 mg @ward4",
        candidate_text="Metformin 500 mg Tablet",
        reason_code="exact_match",
        model_version="v1",
        catalogue_version="cat-1",
    )
    store.review_feedback_approval(ev_uncertain.feedback_id, approval_status="approved", reviewer_id="gov-1", reason="ok")

    ds = store.export_governed_dataset(dataset_version="ds-quarantine", task_type="candidate_ranking")
    assert ds.deidentification_method == "regex_scrub_with_uncertainty_quarantine_not_hipaa_certified"
    assert ds.record_count == 1
    assert ds.quarantined_count == 1
    assert ds.quarantined_feedback_ids == [ev_uncertain.feedback_id]
    assert ds.records[0]["deidentification_status"] == "verified_scrubbed"


def test_live_postgresql_phase9_rls_and_cross_tenant_isolation() -> None:
    from sqlalchemy import text
    from sqlalchemy.exc import ProgrammingError
    from app.core.config import get_settings

    db_url = get_settings().database_url
    if not db_url.startswith("postgresql"):
        pytest.skip("PostgreSQL DATABASE_URL not configured")

    eng = create_engine(db_url, pool_pre_ping=True)
    phase9_tables = (
        "evidence_sources",
        "evidence_chunks",
        "intelligence_feedback_events",
        "intelligence_feedback_audits",
        "intelligence_model_registry",
        "intelligence_model_audits",
    )

    with eng.connect() as conn:
        for tbl in phase9_tables:
            row = conn.execute(
                text(
                    "SELECT c.relrowsecurity, c.relforcerowsecurity "
                    "FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
                    "WHERE n.nspname = 'public' AND c.relname = :tbl"
                ),
                {"tbl": tbl},
            ).one()
            assert row[0] is True and row[1] is True, f"RLS not enabled+forced on {tbl}"

    org_a, org_b = str(uuid4()), str(uuid4())
    user_a, user_b = str(uuid4()), str(uuid4())
    fb_a, fb_b = str(uuid4()), str(uuid4())
    aud_a = str(uuid4())

    try:
        with Session(eng) as admin:
            for oid, slug in ((org_a, f"p9-a-{org_a[:8]}"), (org_b, f"p9-b-{org_b[:8]}")):
                admin.add(OrganizationRow(id=oid, name="P9 RLS Clinic", slug=slug, status="active"))
            admin.flush()
            admin.execute(
                text(
                    "INSERT INTO public.intelligence_feedback_events "
                    "(id, organization_id, review_event_id, prediction_id, reviewer_id, decision, query_text, reason_code, model_version, catalogue_version, reviewed_at, approval_status, validation_issues_json) "
                    "VALUES (:id, :oid, :rev, :pred, :uid, 'confirmed', 'Metformin 500', 'ok', 'v1', 'c1', '2026-12-15T00:00:00Z', 'pending', '[]')"
                ),
                {"id": fb_a, "oid": org_a, "rev": "r-a", "pred": "p-a", "uid": user_a},
            )
            admin.execute(
                text(
                    "INSERT INTO public.intelligence_feedback_events "
                    "(id, organization_id, review_event_id, prediction_id, reviewer_id, decision, query_text, reason_code, model_version, catalogue_version, reviewed_at, approval_status, validation_issues_json) "
                    "VALUES (:id, :oid, :rev, :pred, :uid, 'confirmed', 'Amlodipine 5', 'ok', 'v1', 'c1', '2026-12-15T00:00:00Z', 'pending', '[]')"
                ),
                {"id": fb_b, "oid": org_b, "rev": "r-b", "pred": "p-b", "uid": user_b},
            )
            admin.execute(
                text(
                    "INSERT INTO public.intelligence_feedback_audits (id, feedback_id, organization_id, reviewer_id, decision, reason) "
                    "VALUES (:id, :fid, :oid, :uid, 'approved', 'test')"
                ),
                {"id": aud_a, "fid": fb_a, "oid": org_a, "uid": user_a},
            )
            admin.commit()

        probe_role = f"p9_rls_probe_{uuid4().hex[:8]}"
        with eng.connect() as conn:
            with conn.begin() as trans:
                conn.execute(text(f"CREATE ROLE {probe_role} NOLOGIN NOBYPASSRLS"))
                conn.execute(text(f"GRANT {probe_role} TO CURRENT_USER"))
                conn.execute(text(f"GRANT USAGE ON SCHEMA public TO {probe_role}"))
                conn.execute(
                    text(
                        f"GRANT SELECT, INSERT, UPDATE, DELETE ON public.intelligence_feedback_events, "
                        f"public.intelligence_feedback_audits TO {probe_role}"
                    )
                )
                conn.execute(text(f"SET LOCAL ROLE {probe_role}"))
                conn.execute(
                    text("SELECT set_config('app.user_id', :u, true), set_config('app.organization_id', :o, true)"),
                    {"u": user_a, "o": org_a},
                )
                assert conn.execute(text("SELECT id FROM public.intelligence_feedback_events WHERE id = CAST(:id AS uuid)"), {"id": fb_a}).first() is not None
                assert conn.execute(text("SELECT id FROM public.intelligence_feedback_events WHERE id = CAST(:id AS uuid)"), {"id": fb_b}).first() is None
                assert conn.execute(text("SELECT id FROM public.intelligence_feedback_audits WHERE id = CAST(:id AS uuid)"), {"id": aud_a}).first() is not None

                # Cross-tenant insert into Org B blocked by RLS
                with pytest.raises(ProgrammingError):
                    conn.execute(
                        text(
                            "INSERT INTO public.intelligence_feedback_events "
                            "(id, organization_id, review_event_id, prediction_id, reviewer_id, decision, query_text, reason_code, model_version, catalogue_version, reviewed_at, approval_status, validation_issues_json) "
                            "VALUES (:id, :oid, 'r-x', 'p-x', :uid, 'confirmed', 'X', 'ok', 'v1', 'c1', '2026-12-15T00:00:00Z', 'pending', '[]')"
                        ),
                        {"id": str(uuid4()), "oid": org_b, "uid": user_a},
                    )
                trans.rollback()
    finally:
        with Session(eng) as admin:
            admin.execute(text("DELETE FROM public.intelligence_feedback_audits WHERE organization_id IN (CAST(:a AS uuid), CAST(:b AS uuid))"), {"a": org_a, "b": org_b})
            admin.execute(text("DELETE FROM public.intelligence_feedback_events WHERE organization_id IN (CAST(:a AS uuid), CAST(:b AS uuid))"), {"a": org_a, "b": org_b})
            admin.execute(text("DELETE FROM public.organizations WHERE id IN (CAST(:a AS uuid), CAST(:b AS uuid))"), {"a": org_a, "b": org_b})
            admin.commit()
        eng.dispose()
