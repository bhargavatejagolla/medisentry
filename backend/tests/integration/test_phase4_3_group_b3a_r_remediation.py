from __future__ import annotations

from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.dependencies import get_current_user
from app.auth.schemas import AuthenticatedUser
from app.db.models import (
    Base,
    ClinicalEvidenceRegistryRow,
    ClinicalSourceRow,
    MedicationAliasSuggestionRow,
    MedicationCatalogueVersionRow,
    MedicationConceptRow,
    OrganizationMembershipRow,
    OrganizationRow,
    PermissionRow,
    ProfileRow,
    RolePermissionRow,
    RoleRow,
)
from app.db.session import get_db
from app.main import app


def _setup_mem_db() -> sessionmaker[Session]:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)


def test_phase4_3_group_b3a_r_remediated_permissions() -> None:
    session_factory = _setup_mem_db()
    db = session_factory()

    org_a = str(uuid4())
    org_b = str(uuid4())
    db.add(OrganizationRow(id=org_a, name="Org A", slug="org-a-b3ar", status="active"))
    db.add(OrganizationRow(id=org_b, name="Org B", slug="org-b-b3ar", status="active"))

    pharm_role_id, rev_role_id, gov_role_id, audit_role_id = str(uuid4()), str(uuid4()), str(uuid4()), str(uuid4())
    db.add(RoleRow(id=pharm_role_id, name="pharmacist", description="Pharmacist"))
    db.add(RoleRow(id=rev_role_id, name="reviewer", description="Reviewer"))
    db.add(RoleRow(id=gov_role_id, name="governance_reviewer", description="Governance"))
    db.add(RoleRow(id=audit_role_id, name="auditor", description="Auditor"))

    perms = {
        c: str(uuid4())
        for c in (
            "medication.identity.resolve",
            "prescription.review",
            "governance.manage",
            "audit.read",
            "patient.read",
        )
    }
    for code, pid in perms.items():
        db.add(PermissionRow(id=pid, code=code, description=code))
    db.flush()

    db.add(RolePermissionRow(role_id=pharm_role_id, permission_id=perms["medication.identity.resolve"]))
    db.add(RolePermissionRow(role_id=pharm_role_id, permission_id=perms["prescription.review"]))
    db.add(RolePermissionRow(role_id=rev_role_id, permission_id=perms["prescription.review"]))
    db.add(RolePermissionRow(role_id=gov_role_id, permission_id=perms["governance.manage"]))
    db.add(RolePermissionRow(role_id=audit_role_id, permission_id=perms["audit.read"]))
    db.add(RolePermissionRow(role_id=audit_role_id, permission_id=perms["patient.read"]))

    pharm_uid, rev_uid, gov_uid, audit_uid = str(uuid4()), str(uuid4()), str(uuid4()), str(uuid4())
    for uid, email in (
        (pharm_uid, "pharm@org.a"),
        (rev_uid, "rev@org.a"),
        (gov_uid, "gov@org.a"),
        (audit_uid, "aud@org.a"),
    ):
        db.add(ProfileRow(id=uid, email=email, display_name=email, status="active"))

    db.add(OrganizationMembershipRow(id=str(uuid4()), organization_id=org_a, user_id=pharm_uid, role_id=pharm_role_id, status="active"))
    db.add(OrganizationMembershipRow(id=str(uuid4()), organization_id=org_a, user_id=rev_uid, role_id=rev_role_id, status="active"))
    db.add(OrganizationMembershipRow(id=str(uuid4()), organization_id=org_a, user_id=gov_uid, role_id=gov_role_id, status="active"))
    db.add(OrganizationMembershipRow(id=str(uuid4()), organization_id=org_a, user_id=audit_uid, role_id=audit_role_id, status="active"))

    # Seed catalogue version + concept + 2 alias suggestions
    ver_id = str(uuid4())
    db.add(MedicationCatalogueVersionRow(id=ver_id, version_tag="v-test", source_name="test", status="published", is_active=True))
    db.flush()
    concept_id = str(uuid4())
    db.add(MedicationConceptRow(id=concept_id, catalogue_version_id=ver_id, concept_name="Metformin 500mg", normalized_name="metformin 500mg"))
    db.flush()

    sug_approve_id = str(uuid4())
    sug_reject_id = str(uuid4())
    db.add(
        MedicationAliasSuggestionRow(
            id=sug_approve_id,
            proposed_alias="Glycomet 500",
            normalized_alias="glycomet 500",
            alias_type="brand_alias",
            target_type="concept",
            target_id=concept_id,
            suggestion_method="manual",
            confidence=0.9,
            source_name="manual_test",
            review_status="pending",
        )
    )
    db.add(
        MedicationAliasSuggestionRow(
            id=sug_reject_id,
            proposed_alias="Bad Alias",
            normalized_alias="bad alias",
            alias_type="brand_alias",
            target_type="concept",
            target_id=concept_id,
            suggestion_method="manual",
            confidence=0.5,
            source_name="manual_test",
            review_status="pending",
        )
    )

    # Seed clinical source + draft evidence record
    src_id = str(uuid4())
    db.add(
        ClinicalSourceRow(
            id=src_id,
            source_code="DAILYMED-TEST",
            organization="NLM",
            source_name="DailyMed",
            source_type="regulatory_label",
            publication_version="2026",
            permitted_use="Clinical decision support reference",
            review_status="approved",
        )
    )
    db.flush()
    ev_id = str(uuid4())
    db.add(
        ClinicalEvidenceRegistryRow(
            id=ev_id,
            evidence_code="EV-TEST-01",
            source_id=src_id,
            locator="Section 7.1 Drug Interactions",
            summary_text="Test DDI evidence",
            evidence_quality="high",
            applicable_concepts_json='["warfarin", "ibuprofen"]',
            limitations="None",
            review_status="draft",
        )
    )
    db.commit()
    db.close()

    current_user_box = {"user": AuthenticatedUser(id=UUID(audit_uid), email="aud@org.a", role="authenticated")}

    def override_db():
        s = session_factory()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = lambda: current_user_box["user"]

    try:
        client = TestClient(app)
        headers_a = {"X-Organization-ID": org_a}

        # 1. Unauthorized auditor gets 403 on all 4 endpoints & DB records stay unchanged
        assert client.post(f"/medications/aliases/suggestions/{sug_approve_id}/approve", headers=headers_a).status_code == 403
        assert client.post(
            f"/medications/aliases/suggestions/{sug_reject_id}/reject",
            headers=headers_a,
            json={"rejection_reason": "no perm"},
        ).status_code == 403
        assert client.post(f"/clinical/evidence/{ev_id}/approve", headers=headers_a).status_code == 403
        assert client.post(
            "/medications/intelligence/feedback",
            headers=headers_a,
            json={
                "review_event_id": "rev-1",
                "prediction_id": "pred-1",
                "candidate_id": "cand-1",
                "decision": "confirmed",
                "query_text": "Glycomet",
                "candidate_text": "Metformin",
                "reason_code": "exact_match",
                "model_version": "v1",
                "catalogue_version": "v-test",
            },
        ).status_code == 403

        # Verify rejected calls did NOT mutate DB state
        check_db = session_factory()
        assert check_db.scalar(select(MedicationAliasSuggestionRow.review_status).where(MedicationAliasSuggestionRow.id == sug_approve_id)) == "pending"
        assert check_db.scalar(select(ClinicalEvidenceRegistryRow.review_status).where(ClinicalEvidenceRegistryRow.id == ev_id)) == "draft"
        check_db.close()

        # 2. Pharmacist (medication.identity.resolve) can approve & reject alias suggestions, and submit feedback;
        #    but CANNOT approve clinical evidence (403)
        current_user_box["user"] = AuthenticatedUser(id=UUID(pharm_uid), email="pharm@org.a", role="authenticated")
        app_res = client.post(f"/medications/aliases/suggestions/{sug_approve_id}/approve", headers=headers_a)
        assert app_res.status_code == 200, app_res.text
        assert app_res.json()["approval_status"] == "approved"

        rej_res = client.post(
            f"/medications/aliases/suggestions/{sug_reject_id}/reject",
            headers=headers_a,
            json={"rejection_reason": "ambiguous mapping"},
        )
        assert rej_res.status_code == 200, rej_res.text
        assert rej_res.json()["review_status"] == "rejected"

        assert client.post(f"/clinical/evidence/{ev_id}/approve", headers=headers_a).status_code == 403

        # Cross-org access rejected (403)
        assert client.post(
            f"/medications/aliases/suggestions/{sug_approve_id}/approve",
            headers={"X-Organization-ID": org_b},
        ).status_code == 403

        # 3. Reviewer (prescription.review) can submit feedback, but CANNOT approve/reject alias suggestions (403)
        current_user_box["user"] = AuthenticatedUser(id=UUID(rev_uid), email="rev@org.a", role="authenticated")
        assert client.post(f"/medications/aliases/suggestions/{sug_approve_id}/approve", headers=headers_a).status_code == 403
        fb_res = client.post(
            "/medications/intelligence/feedback",
            headers=headers_a,
            json={
                "review_event_id": "rev-2",
                "prediction_id": "pred-2",
                "candidate_id": "cand-2",
                "decision": "confirmed",
                "query_text": "Glycomet",
                "candidate_text": "Metformin",
                "reason_code": "exact_match",
                "model_version": "v1",
                "catalogue_version": "v-test",
            },
        )
        assert fb_res.status_code == 201, fb_res.text

        # 4. Governance reviewer (organization.manage) can approve clinical evidence
        current_user_box["user"] = AuthenticatedUser(id=UUID(gov_uid), email="gov@org.a", role="authenticated")
        ev_res = client.post(f"/clinical/evidence/{ev_id}/approve", headers=headers_a)
        assert ev_res.status_code == 200, ev_res.text
        assert ev_res.json()["review_status"] == "approved"
    finally:
        app.dependency_overrides.clear()
