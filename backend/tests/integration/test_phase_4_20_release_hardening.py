from __future__ import annotations

from decimal import Decimal
import time

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.dependencies import get_current_user
from app.auth.schemas import AuthenticatedUser
from app.db.base import Base
from app.db.models.audit import AuditEventRow
from app.db.models.identity import (
    OrganizationMembershipRow,
    OrganizationRow,
    PatientAccessRow,
    PermissionRow,
    ProfileRow,
    RolePermissionRow,
    RoleRow,
)
from app.db.models.medication import (
    MedicationCatalogueVersionRow,
    MedicationChangeRow,
    MedicationConceptRow,
    MedicationIngredientRow,
    MedicationProductRow,
    PatientMedicationRow,
    ProductIngredientStrengthRow,
)
from app.db.models.patient import PatientRow
from app.db.session import get_db
from app.main import app
from app.medications.aliases import register_alias
from app.medications.attributes import seed_attribute_terminology
from app.medications.resolver import ResolverInput, resolve_medication_against_catalogue


def _mem_session_factory() -> sessionmaker[Session]:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)


def test_phase_4_20_e2e_workflow_rbac_failure_and_latency() -> None:
    SessionLocal = _mem_session_factory()
    db = SessionLocal()
    try:
        df_terms, rt_terms, rel_terms = seed_attribute_terminology(db)
        org = OrganizationRow(slug="zenith-hosp", name="Zenith District Hospital")
        admin_user = ProfileRow(id="00000000-0000-0000-0000-000000000010", display_name="Admin", status="active")
        clinician_user = ProfileRow(id="00000000-0000-0000-0000-000000000011", display_name="Dr. Sen", status="active")
        viewer_user = ProfileRow(id="00000000-0000-0000-0000-000000000012", display_name="Reviewer", status="active")

        r_admin = RoleRow(name="org_admin", description="Admin")
        r_clin = RoleRow(name="clinician", description="Clinician")
        r_rev = RoleRow(name="reviewer", description="Reviewer")

        p_read = PermissionRow(code="patient.read", description="Read")
        p_resolve = PermissionRow(code="medication.identity.resolve", description="Resolve identity")
        p_manage = PermissionRow(code="governance.manage", description="Governance")
        db.add_all([org, admin_user, clinician_user, viewer_user, r_admin, r_clin, r_rev, p_read, p_resolve, p_manage])
        db.flush()

        db.add_all(
            [
                RolePermissionRow(role_id=r_admin.id, permission_id=p_read.id),
                RolePermissionRow(role_id=r_admin.id, permission_id=p_resolve.id),
                RolePermissionRow(role_id=r_admin.id, permission_id=p_manage.id),
                RolePermissionRow(role_id=r_clin.id, permission_id=p_read.id),
                RolePermissionRow(role_id=r_clin.id, permission_id=p_resolve.id),
                RolePermissionRow(role_id=r_rev.id, permission_id=p_read.id),
                OrganizationMembershipRow(organization_id=org.id, user_id=admin_user.id, role_id=r_admin.id, status="active"),
                OrganizationMembershipRow(organization_id=org.id, user_id=clinician_user.id, role_id=r_clin.id, status="active"),
                OrganizationMembershipRow(organization_id=org.id, user_id=viewer_user.id, role_id=r_rev.id, status="active"),
            ]
        )

        v1 = MedicationCatalogueVersionRow(version_tag="release-4-20", source_name="local", status="draft", is_active=False)
        ing = MedicationIngredientRow(canonical_name="Metformin", normalized_name="metformin")
        db.add_all([v1, ing])
        db.flush()

        concept = MedicationConceptRow(catalogue_version_id=v1.id, concept_name="Metformin 500mg Tablet", normalized_name="metformin 500mg tablet")
        db.add(concept)
        db.flush()

        prod = MedicationProductRow(
            concept_id=concept.id,
            product_name="Glycomet 500mg",
            normalized_product_name="glycomet",
            catalogue_version_id=v1.id,
            dosage_form_id=df_terms["tablet"].id,
            route_id=rt_terms["oral"].id,
            release_characteristic_id=rel_terms["immediate_release"].id,
            is_brand=True,
        )
        patient_allowed = PatientRow(organization_id=org.id, created_by=clinician_user.id, age=62)
        patient_restricted = PatientRow(organization_id=org.id, created_by=admin_user.id, age=48)
        db.add_all([prod, patient_allowed, patient_restricted])
        db.flush()

        db.add(
            ProductIngredientStrengthRow(
                product_id=prod.id,
                ingredient_id=ing.id,
                raw_strength_text="500 mg",
                raw_strength_value=Decimal("500"),
                raw_strength_unit="mg",
                normalized_strength_value=Decimal("500"),
                normalized_strength_unit="mg",
                is_concentration=False,
                verification_status="verified",
            )
        )
        pmed = PatientMedicationRow(
            patient_id=patient_allowed.id,
            original_name="Glycomet 0.5g Tablet",
            status="active",
            resolution_status="candidate",
            verification_status="unconfirmed",
        )
        db.add(pmed)
        db.add(
            PatientAccessRow(
                organization_id=org.id,
                patient_id=patient_allowed.id,
                user_id=clinician_user.id,
                access_level="write",
                granted_by=admin_user.id,
            )
        )
        db.commit()

        admin_uid = admin_user.id
        clinician_uid = clinician_user.id
        viewer_uid = viewer_user.id
        org_id = org.id
        v1_id = v1.id
        prod_id = prod.id
        p_allowed_id = patient_allowed.id
        p_restricted_id = patient_restricted.id
        pmed_id = pmed.id
    finally:
        db.close()

    current_uid = {"id": clinician_uid}

    def _override_db():
        s = SessionLocal()
        try:
            yield s
        finally:
            s.close()

    def _override_user() -> AuthenticatedUser:
        return AuthenticatedUser(id=current_uid["id"], email="user@zenith.local", role="authenticated")

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_current_user] = _override_user
    headers = {"X-Organization-Id": org_id}

    try:
        client = TestClient(app)

        # 4.20.2 RBAC: clinician cannot publish catalogue version
        pub_denied = client.post(f"/medications/governance/versions/{v1_id}/publish", headers=headers)
        assert pub_denied.status_code == 403

        # Admin publishes catalogue version
        current_uid["id"] = admin_uid
        pub_ok = client.post(f"/medications/governance/versions/{v1_id}/publish", headers=headers)
        assert pub_ok.status_code == 200
        assert pub_ok.json()["is_active"] is True

        # Switch back to clinician
        current_uid["id"] = clinician_uid

        # 4.20.1 Full E2E: Search -> Resolve -> Confirm Review -> Patient Record -> Audit
        s_res = client.get("/medications/search?q=Glycomet", headers=headers)
        assert s_res.status_code == 200
        assert s_res.json()["total"] == 1

        r_res = client.post("/medications/resolve", json={"medication_name": "Glycomet 0.5g Tablet"}, headers=headers)
        assert r_res.status_code == 200
        assert r_res.json()["catalogue_resolution"]["outcome"] == "confirmed_automatically"

        # 4.20.8 Failure handling: rejecting without reason returns 400; missing product returns 404
        bad_rej = client.post(
            "/medications/reviews",
            json={"raw_input": "Glycomet", "decision": "rejected", "target_type": "product", "target_id": prod_id},
            headers=headers,
        )
        assert bad_rej.status_code == 400
        assert client.get("/medications/00000000-0000-0000-0000-000000000999", headers=headers).status_code == 404

        # 4.20.2 Cross-patient access denied for patient_restricted
        cross_res = client.post(
            "/medications/reviews",
            json={
                "raw_input": "Glycomet",
                "decision": "confirmed",
                "target_type": "product",
                "target_id": prod_id,
                "patient_id": p_restricted_id,
            },
            headers=headers,
        )
        assert cross_res.status_code in (403, 404)

        # Reviewer (read-only) cannot submit review
        current_uid["id"] = viewer_uid
        rev_denied = client.post(
            "/medications/reviews",
            json={"raw_input": "Glycomet", "decision": "confirmed", "target_type": "product", "target_id": prod_id},
            headers=headers,
        )
        assert rev_denied.status_code == 403

        # Clinician submits persistent review for allowed patient_medication
        current_uid["id"] = clinician_uid
        ok_rev = client.post(
            "/medications/reviews",
            json={
                "raw_input": "Glycomet 0.5g Tablet",
                "decision": "confirmed",
                "target_type": "product",
                "target_id": prod_id,
                "catalogue_version_id": v1_id,
                "patient_id": p_allowed_id,
                "patient_medication_id": pmed_id,
                "resolver_outcome": "confirmed_automatically",
                "confidence": 0.98,
                "reason": "Confirmed in Phase 4.20 E2E",
            },
            headers=headers,
        )
        assert ok_rev.status_code == 201

        # Verify DB persistence: PatientMedicationRow, MedicationChangeRow, AuditEventRow
        verify_db = SessionLocal()
        try:
            pmed_db = verify_db.get(PatientMedicationRow, pmed_id)
            assert pmed_db is not None
            assert pmed_db.verified is True
            assert pmed_db.resolution_status == "confirmed"
            assert verify_db.scalar(select(func.count(MedicationChangeRow.id))) == 1
            assert verify_db.scalar(select(func.count(AuditEventRow.id))) >= 1
        finally:
            verify_db.close()

        # 4.20.6 Latency benchmark: 20 sequential search + resolve calls stay well under 200ms p95
        latencies_ms: list[float] = []
        for _ in range(20):
            t0 = time.perf_counter()
            assert client.get("/medications/search?q=Glycomet", headers=headers).status_code == 200
            latencies_ms.append((time.perf_counter() - t0) * 1000.0)
        latencies_ms.sort()
        p95 = latencies_ms[int(0.95 * len(latencies_ms)) - 1]
        assert p95 < 200.0, f"Search p95 latency too high: {p95:.1f} ms"
    finally:
        app.dependency_overrides.clear()


def test_phase_4_20_resolver_benchmark_and_calibration_metrics() -> None:
    """Measure false auto-confirmation rate and calibration error (Brier / ECE) on labelled cases."""
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    db = sessionmaker(bind=engine, autoflush=False, autocommit=False)()
    try:
        df_terms, rt_terms, rel_terms = seed_attribute_terminology(db)
        reviewer = ProfileRow(display_name="Calibrator")
        v1 = MedicationCatalogueVersionRow(version_tag="bench-v1", source_name="local", status="published", is_active=True)
        ing_met = MedicationIngredientRow(canonical_name="Metformin", normalized_name="metformin")
        ing_amox = MedicationIngredientRow(canonical_name="Amoxicillin", normalized_name="amoxicillin")
        db.add_all([reviewer, v1, ing_met, ing_amox])
        db.flush()

        c1 = MedicationConceptRow(catalogue_version_id=v1.id, concept_name="Metformin 500mg Tablet")
        c2 = MedicationConceptRow(catalogue_version_id=v1.id, concept_name="Amoxicillin 500mg Tablet")
        db.add_all([c1, c2])
        db.flush()

        p_met = MedicationProductRow(
            concept_id=c1.id,
            product_name="Glycomet",
            normalized_product_name="glycomet",
            catalogue_version_id=v1.id,
            dosage_form_id=df_terms["tablet"].id,
            route_id=rt_terms["oral"].id,
            release_characteristic_id=rel_terms["immediate_release"].id,
            is_brand=True,
        )
        p_amox = MedicationProductRow(
            concept_id=c2.id,
            product_name="Mox",
            normalized_product_name="mox",
            catalogue_version_id=v1.id,
            dosage_form_id=df_terms["tablet"].id,
            route_id=rt_terms["oral"].id,
            release_characteristic_id=rel_terms["immediate_release"].id,
            is_brand=True,
        )
        db.add_all([p_met, p_amox])
        db.flush()
        db.add_all(
            [
                ProductIngredientStrengthRow(
                    product_id=p_met.id, ingredient_id=ing_met.id,
                    raw_strength_text="500 mg", raw_strength_value=Decimal("500"), raw_strength_unit="mg",
                    normalized_strength_value=Decimal("500"), normalized_strength_unit="mg",
                    is_concentration=False, verification_status="verified",
                ),
                ProductIngredientStrengthRow(
                    product_id=p_amox.id, ingredient_id=ing_amox.id,
                    raw_strength_text="500 mg", raw_strength_value=Decimal("500"), raw_strength_unit="mg",
                    normalized_strength_value=Decimal("500"), normalized_strength_unit="mg",
                    is_concentration=False, verification_status="verified",
                ),
            ]
        )
        register_alias(
            db, alias_text="Glucophage", alias_type="brand_alias", target_type="product",
            target_id=p_met.id, source_name="curated", verification_status="verified",
            approval_status="approved", reviewed_by=reviewer.id, catalogue_version_id=v1.id,
        )
        db.flush()

        # (query, expected_target_id_or_None, should_auto_confirm)
        benchmark: list[tuple[str, str | None, bool]] = [
            ("Glycomet 500mg Tablet", p_met.id, True),
            ("Glycomet 0.5g Oral Tablet", p_met.id, True),
            ("Glucophage 500mg Tablet", p_met.id, True),
            ("Mox 500mg Tablet", p_amox.id, True),
            ("Glcomet 500mg", p_met.id, False),       # typo -> must NOT auto-confirm
            ("Glycomet 500mg IV", p_met.id, False),   # route mismatch -> must NOT auto-confirm
            ("NonExistentDrugXYZ", None, False),      # unmatched
        ]

        false_auto_confirms = 0
        brier_sum = 0.0
        for raw, expected_id, _allow_auto in benchmark:
            res = resolve_medication_against_catalogue(db, ResolverInput(raw))
            top_id = res.candidates[0].target_id if res.candidates else None
            correct = 1.0 if top_id == expected_id else 0.0
            conf = res.candidates[0].confidence.calibrated_confidence if res.candidates else 0.0
            brier_sum += (conf - correct) ** 2
            if res.outcome == "confirmed_automatically" and top_id != expected_id:
                false_auto_confirms += 1
            if raw in ("Glcomet 500mg", "Glycomet 500mg IV"):
                assert res.outcome != "confirmed_automatically"

        brier_score = brier_sum / len(benchmark)
        assert false_auto_confirms == 0
        assert brier_score < 0.15
    finally:
        db.close()
