from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.dependencies import get_current_user
from app.auth.schemas import AuthenticatedUser
from app.authorization.permissions import AuthorizationContext
from app.clinical.evidence import compute_evidence_freshness
from app.db.models import (
    AuditEventRow,
    Base,
    ClinicalObservationRow,
    MedicationChangeRow,
    OrganizationMembershipRow,
    OrganizationRow,
    PatientAccessRow,
    PatientMedicationRow,
    PermissionRow,
    ProfileRow,
    RolePermissionRow,
    RoleRow,
)
from app.db.session import get_db
from app.main import app
from app.services import assessment_service, dashboard_service, workqueue_service


def _mem_session() -> Session:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)()


def _seed_org_and_users(db: Session) -> tuple[AuthorizationContext, AuthorizationContext]:
    org_id = str(uuid4())
    role_id = str(uuid4())
    reviewer_role_id = str(uuid4())
    user_a = uuid4()
    user_b = uuid4()
    user_ro = uuid4()
    mem_a = uuid4()
    mem_b = uuid4()
    mem_ro = uuid4()

    db.add(OrganizationRow(id=org_id, name="Test Clinic", slug=f"clinic-{org_id[:8]}", status="active"))
    db.add(RoleRow(id=role_id, name="clinician", description="Clinician"))
    db.add(RoleRow(id=reviewer_role_id, name="reviewer_ro", description="Read-only Reviewer"))

    perm_review = PermissionRow(id=str(uuid4()), code="alert.review", description="Review alerts")
    perm_read = PermissionRow(id=str(uuid4()), code="alert.read", description="Read alerts")
    db.add_all([perm_review, perm_read])
    db.flush()
    db.add_all([
        RolePermissionRow(role_id=role_id, permission_id=perm_review.id),
        RolePermissionRow(role_id=role_id, permission_id=perm_read.id),
        RolePermissionRow(role_id=reviewer_role_id, permission_id=perm_read.id),
    ])

    db.add(ProfileRow(id=str(user_a), email="dr.a@example.com", display_name="Dr. A", status="active"))
    db.add(ProfileRow(id=str(user_b), email="dr.b@example.com", display_name="Dr. B", status="active"))
    db.add(ProfileRow(id=str(user_ro), email="ro@example.com", display_name="Read Only", status="active"))
    db.add(
        OrganizationMembershipRow(
            id=str(mem_a),
            organization_id=org_id,
            user_id=str(user_a),
            role_id=role_id,
            status="active",
        )
    )
    db.add(
        OrganizationMembershipRow(
            id=str(mem_b),
            organization_id=org_id,
            user_id=str(user_b),
            role_id=role_id,
            status="active",
        )
    )
    db.add(
        OrganizationMembershipRow(
            id=str(mem_ro),
            organization_id=org_id,
            user_id=str(user_ro),
            role_id=reviewer_role_id,
            status="active",
        )
    )
    db.commit()

    perms = frozenset({"patient.read", "patient.create", "patient.update", "assessment.run", "alert.read", "alert.review", "dashboard.read"})
    ctx_a = AuthorizationContext(
        user_id=user_a,
        organization_id=UUID(org_id),
        membership_id=mem_a,
        permissions=perms,
        role_keys=frozenset({"clinician"}),
    )
    ctx_b = AuthorizationContext(
        user_id=user_b,
        organization_id=UUID(org_id),
        membership_id=mem_b,
        permissions=perms,
        role_keys=frozenset({"clinician"}),
    )
    return ctx_a, ctx_b


def test_evidence_freshness_classification() -> None:
    ref = date(2026, 6, 1)
    assert compute_evidence_freshness("retired", None, ref) == "retired"
    assert compute_evidence_freshness("draft", None, ref) == "unverified"
    assert compute_evidence_freshness("approved", date(2026, 5, 1), ref) == "expired"
    assert compute_evidence_freshness("approved", date(2026, 6, 15), ref) == "expiring_soon"
    assert compute_evidence_freshness("approved", date(2026, 12, 31), ref) == "current"
    assert compute_evidence_freshness(
        "approved", date(2026, 12, 31), ref, effective_date=date(2026, 7, 1)
    ) == "not_yet_effective"


def test_phase6_investigation_assignment_workqueue_and_dashboard() -> None:
    db = _mem_session()
    try:
        ctx_a, ctx_b = _seed_org_and_users(db)

        created = assessment_service.create_patient(
            db,
            {
                "display_name": "Ramesh Kumar",
                "age": 70,
                "weight_kg": 70,
                "egfr": 28,
                "pregnant": False,
                "diagnoses": ["hypertension"],
                "medications": [
                    {"original_name": "Warf", "status": "active", "source": "clinician"},
                    {"original_name": "Brufen 400mg", "status": "active", "source": "patient"},
                ],
            },
            context=ctx_a,
        )
        patient_id = created["id"]

        # Grant ctx_a read+write patient access (creator access is auto-granted, ensure write)
        existing_access = db.query(PatientAccessRow).filter_by(patient_id=patient_id, user_id=str(ctx_a.user_id)).first()
        assert existing_access is not None

        assessment = assessment_service.run_and_persist_assessment(db, patient_id, context=ctx_a)
        assert assessment is not None
        assert len(assessment["alerts"]) >= 1
        alert_id = assessment["alerts"][0]["id"]

        # 6.1: Alert detail bundle
        detail = assessment_service.get_alert_detail(db, alert_id, ctx_a)
        assert detail is not None
        assert detail["patient_summary"]["display_name"] == "Ramesh Kumar"
        assert detail["assessment_summary"]["id"] == assessment["id"]
        assert isinstance(detail["medication_provenance"], list)

        # Cross-patient isolation: ctx_b has no PatientAccessRow for this patient
        assert assessment_service.get_alert_detail(db, alert_id, ctx_b) is None

        # 6.3: "investigate" review action -> under_investigation
        rev = assessment_service.review_alert(
            db, alert_id, "investigate", reason="Checking INR lab", context=ctx_a, expected_version=1
        )
        assert rev is not None
        assert rev["review_status"] == "under_investigation"
        assert rev["version"] == 2

        # 6.3: Assign alert to Dr. B
        assigned = assessment_service.assign_alert(
            db, alert_id, str(ctx_b.user_id), "Please verify renal dose", ctx_a, expected_version=2
        )
        assert assigned is not None
        assert assigned["assigned_to_user_id"] == str(ctx_b.user_id)
        assert assigned["assigned_to_name"] == "Dr. B"
        assert assigned["version"] == 3

        # Optimistic concurrency conflict check
        with pytest.raises(assessment_service.ReviewConflictError):
            assessment_service.assign_alert(
                db, alert_id, str(ctx_a.user_id), "Stale", ctx_a, expected_version=2
            )

        # Invalid assignee outside org rejected
        with pytest.raises(ValueError):
            assessment_service.assign_alert(db, alert_id, str(uuid4()), "Unknown", ctx_a)

        # 6.4: Combined timeline includes both review and assignment
        timeline = assessment_service.get_alert_timeline(db, alert_id, ctx_a)
        assert timeline is not None
        types = [e["event_type"] for e in timeline]
        assert "review" in types
        assert "assignment" in types

        # 6.5–6.7: Workqueue filtering + reversible grouping + isolation
        wq_flat = workqueue_service.get_workqueue(db, ctx_a, status="active", group_by="none")
        assert wq_flat["total_matching"] >= 1
        assert wq_flat["fatigue_metrics"]["raw_active_alerts"] >= 1

        wq_grouped = workqueue_service.get_workqueue(db, ctx_a, status="active", group_by="rule")
        assert len(wq_grouped["groups"]) >= 1

        wq_b = workqueue_service.get_workqueue(db, ctx_b, status="active", group_by="none")
        assert wq_b["total_matching"] == 0

        # 6.8–6.9: Dashboard operational metrics + reassessment queue
        med_row = db.query(PatientMedicationRow).filter_by(patient_id=patient_id).first()
        assert med_row is not None
        med_row.updated_at = datetime.now(UTC) + timedelta(minutes=5)
        db.commit()

        summary = dashboard_service.get_dashboard_summary(db, ctx_a)
        assert "operational_metrics" in summary
        assert summary["operational_metrics"]["review_status_counts"]["under_investigation"] >= 1
        # Resolution rate only counts 'resolved' alerts, not 'under_investigation' or 'acknowledged'
        assert summary["operational_metrics"]["resolution_rate_pct"] == 0.0
        assert len(summary["reassessment_queue"]) == 1
        assert summary["reassessment_queue"][0]["patient_id"] == patient_id

        # 6.6: Patient-scoped rule grouping never merges two different patients
        created2 = assessment_service.create_patient(
            db,
            {
                "display_name": "Sita Devi",
                "age": 71,
                "weight_kg": 62,
                "egfr": 28,
                "pregnant": False,
                "diagnoses": ["hypertension"],
                "medications": [
                    {"original_name": "Warf", "status": "active", "source": "clinician"},
                    {"original_name": "Brufen 400mg", "status": "active", "source": "patient"},
                ],
            },
            context=ctx_a,
        )
        assessment_service.run_and_persist_assessment(db, created2["id"], context=ctx_a)
        wq_patient_rule = workqueue_service.get_workqueue(db, ctx_a, status="active", group_by="rule")
        group_keys = [g["group_key"] for g in wq_patient_rule["groups"]]
        assert any(k.startswith(f"{patient_id}::") for k in group_keys)
        assert any(k.startswith(f"{created2['id']}::") for k in group_keys)

        # Grouped pagination paginates by group without splitting clusters and preserves total_groups
        wq_page1 = workqueue_service.get_workqueue(db, ctx_a, status="active", group_by="patient", limit=1, offset=0)
        wq_page2 = workqueue_service.get_workqueue(db, ctx_a, status="active", group_by="patient", limit=1, offset=1)
        assert wq_page1["total_groups"] == 2
        assert wq_page2["total_groups"] == 2
        assert len(wq_page1["groups"]) == 1
        assert len(wq_page2["groups"]) == 1
        assert wq_page1["groups"][0]["group_key"] != wq_page2["groups"][0]["group_key"]

        # Assignable members excludes read-only reviewer without alert.review permission
        assignable = assessment_service.list_assignable_members(db, ctx_a)
        assignable_names = {m["display_name"] for m in assignable}
        assert "Dr. A" in assignable_names
        assert "Dr. B" in assignable_names
        assert "Read Only" not in assignable_names
    finally:
        db.close()


def test_reassessment_edge_cases_deletes_status_changes_and_backdated() -> None:
    db = _mem_session()
    try:
        ctx_a, _ = _seed_org_and_users(db)
        created = assessment_service.create_patient(
            db,
            {
                "display_name": "Edge Case Patient",
                "age": 65,
                "egfr": 50,
                "medications": [{"original_name": "Warf", "status": "active"}],
            },
            context=ctx_a,
        )
        pid = created["id"]
        med_id = created["medications"][0]["id"]
        assess = assessment_service.run_and_persist_assessment(db, pid, context=ctx_a)
        assert assess is not None

        # Backdated clinical observation (before assessment) must NOT trigger reassessment
        past_dt = datetime.now(UTC) - timedelta(days=2)
        db.add(
            ClinicalObservationRow(
                organization_id=str(ctx_a.organization_id),
                patient_id=pid,
                observation_type="weight_kg",
                value_numeric=68.0,
                unit="kg",
                observed_at=past_dt,
                recorded_at=past_dt,
            )
        )
        db.commit()
        s1 = dashboard_service.get_dashboard_summary(db, ctx_a)
        assert all(item["patient_id"] != pid for item in s1["reassessment_queue"])

        # Medication status change in MedicationChangeRow AFTER assessment DOES trigger reassessment
        future_dt = datetime.now(UTC) + timedelta(minutes=2)
        db.add(
            MedicationChangeRow(
                patient_medication_id=med_id,
                change_type="discontinued",
                previous_state_json='{"status":"active"}',
                new_state_json='{"status":"discontinued"}',
                effective_at=future_dt,
            )
        )
        db.commit()
        s2 = dashboard_service.get_dashboard_summary(db, ctx_a)
        assert any(item["patient_id"] == pid for item in s2["reassessment_queue"])

        # Medication deletion audit event AFTER assessment also triggers reassessment
        created2 = assessment_service.create_patient(
            db,
            {"display_name": "Deleted Med Patient", "age": 60, "medications": []},
            context=ctx_a,
        )
        pid2 = created2["id"]
        assessment_service.run_and_persist_assessment(db, pid2, context=ctx_a)
        db.add(
            AuditEventRow(
                organization_id=str(ctx_a.organization_id),
                patient_id=pid2,
                actor_user_id=str(ctx_a.user_id),
                action="delete",
                target_type="medication",
                target_id=str(uuid4()),
                occurred_at=datetime.now(UTC) + timedelta(minutes=3),
            )
        )
        db.commit()
        # Backdated clinical observation (older observed_at) entered TODAY (recorded_at > assessment)
        # MUST trigger reassessment so newly entered historical data is not missed!
        db.add(
            ClinicalObservationRow(
                organization_id=str(ctx_a.organization_id),
                patient_id=pid2,
                observation_type="egfr",
                value_numeric=24.0,
                unit="mL/min/1.73m2",
                observed_at=datetime.now(UTC) - timedelta(days=14),
                recorded_at=datetime.now(UTC) + timedelta(minutes=5),
            )
        )
        db.commit()
        s4 = dashboard_service.get_dashboard_summary(db, ctx_a)
        assert any(item["patient_id"] == pid2 for item in s4["reassessment_queue"])
    finally:
        db.close()


def test_http_rbac_and_cross_patient_isolation_on_alerts_and_workqueue() -> None:
    db = _mem_session()
    try:
        ctx_a, ctx_b = _seed_org_and_users(db)
        ro_membership = (
            db.query(OrganizationMembershipRow)
            .join(ProfileRow, ProfileRow.id == OrganizationMembershipRow.user_id)
            .filter(ProfileRow.email == "ro@example.com")
            .first()
        )
        assert ro_membership is not None
        ro_user_id = UUID(ro_membership.user_id)

        created = assessment_service.create_patient(
            db,
            {
                "display_name": "RBAC Patient",
                "age": 72,
                "egfr": 28,
                "medications": [
                    {"original_name": "Warf", "status": "active"},
                    {"original_name": "Brufen 400mg", "status": "active"},
                ],
            },
            context=ctx_a,
        )
        assess = assessment_service.run_and_persist_assessment(db, created["id"], context=ctx_a)
        assert assess is not None
        alert_id = assess["alerts"][0]["id"]

        active_uid: dict[str, UUID] = {"id": ro_user_id}

        def _override_db() -> Session:
            return db

        def _override_user() -> AuthenticatedUser:
            return AuthenticatedUser(
                id=active_uid["id"], email="user@example.com", role="authenticated"
            )

        app.dependency_overrides[get_db] = _override_db
        app.dependency_overrides[get_current_user] = _override_user
        client = TestClient(app)
        headers = {"X-Organization-Id": str(ctx_a.organization_id)}

        # 1. Read-only reviewer lacks alert.review -> 403 on assignable-members, review, assign
        active_uid["id"] = ro_user_id
        assert client.get("/alerts/assignable-members", headers=headers).status_code == 403
        assert (
            client.post(
                f"/alerts/{alert_id}/review",
                json={"action": "acknowledge"},
                headers=headers,
            ).status_code
            == 403
        )
        assert (
            client.post(
                f"/alerts/{alert_id}/assign",
                json={"assigned_to_user_id": str(ctx_a.user_id)},
                headers=headers,
            ).status_code
            == 403
        )

        # 2. Clinician B has alert.read/alert.review role, but NO PatientAccessRow -> 404 isolation
        active_uid["id"] = ctx_b.user_id
        assert client.get(f"/alerts/{alert_id}", headers=headers).status_code == 404
        assert client.get(f"/alerts/{alert_id}/reviews", headers=headers).status_code == 404
        assert client.get(f"/alerts/{alert_id}/timeline", headers=headers).status_code == 404
        wq_b = client.get("/workqueue", headers=headers)
        assert wq_b.status_code == 200
        assert wq_b.json()["total_matching"] == 0

        # 3. Clinician A (with PatientAccessRow + alert.review) succeeds on HTTP routes
        active_uid["id"] = ctx_a.user_id
        assert client.get("/alerts/assignable-members", headers=headers).status_code == 200
        assert client.get(f"/alerts/{alert_id}", headers=headers).status_code == 200
        rev_resp = client.post(
            f"/alerts/{alert_id}/review",
            json={"action": "investigate", "reason": "HTTP RBAC test"},
            headers=headers,
        )
        assert rev_resp.status_code == 200
        assert rev_resp.json()["review_status"] == "under_investigation"
    finally:
        app.dependency_overrides.clear()
        db.close()
