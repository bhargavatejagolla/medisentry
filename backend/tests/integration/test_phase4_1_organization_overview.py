from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.dependencies import get_current_user
from app.auth.schemas import AuthenticatedUser
from app.db.models import (
    AlertRow,
    AssessmentRow,
    AuditEventRow,
    Base,
    ClinicalEscalationRow,
    OrganizationAccessRequestRow,
    OrganizationMembershipRow,
    OrganizationRow,
    PatientDocumentRow,
    PatientRow,
    PermissionRow,
    PrescriptionProcessingJobRow,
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


def _seed_rbac_and_org(db: Session) -> dict[str, str]:
    org_id = str(uuid4())
    other_org_id = str(uuid4())
    db.add(OrganizationRow(id=org_id, name="Chandrapuri General", slug="chandrapuri-gen", status="active"))
    db.add(OrganizationRow(id=other_org_id, name="Other Hospital", slug="other-hosp", status="active"))

    admin_role_id = str(uuid4())
    reader_role_id = str(uuid4())
    clin_role_id = str(uuid4())
    db.add(RoleRow(id=admin_role_id, name="organization_administrator", description="Full org admin"))
    db.add(RoleRow(id=reader_role_id, name="membership_viewer", description="Read-only membership viewer"))
    db.add(RoleRow(id=clin_role_id, name="clinician", description="Clinician"))

    perm_codes = (
        "organization.manage",
        "membership.read",
        "membership.role.assign",
        "alert.read",
        "audit.read",
        "prescription.review",
        "patient.read",
        "assessment.run",
    )
    perm_ids: dict[str, str] = {}
    for code in perm_codes:
        pid = str(uuid4())
        perm_ids[code] = pid
        db.add(PermissionRow(id=pid, code=code, description=code))
    db.flush()

    for code in ("organization.manage", "membership.read", "membership.role.assign", "alert.read", "audit.read", "prescription.review"):
        db.add(RolePermissionRow(role_id=admin_role_id, permission_id=perm_ids[code]))
    db.add(RolePermissionRow(role_id=reader_role_id, permission_id=perm_ids["membership.read"]))
    for code in ("patient.read", "assessment.run"):
        db.add(RolePermissionRow(role_id=clin_role_id, permission_id=perm_ids[code]))

    admin_uid = str(uuid4())
    viewer_uid = str(uuid4())
    clin_uid = str(uuid4())
    susp_uid = str(uuid4())
    revoked_uid = str(uuid4())
    other_admin_uid = str(uuid4())

    for uid, email, name in (
        (admin_uid, "admin@chandrapuri.org", "Admin User"),
        (viewer_uid, "viewer@chandrapuri.org", "Viewer User"),
        (clin_uid, "clinician@chandrapuri.org", "Dr. Rao"),
        (susp_uid, "suspended@chandrapuri.org", "Suspended Staff"),
        (revoked_uid, "revoked@chandrapuri.org", "Revoked Staff"),
        (other_admin_uid, "admin@other.org", "Other Admin"),
    ):
        db.add(ProfileRow(id=uid, email=email, display_name=name, status="active"))

    db.add(OrganizationMembershipRow(id=str(uuid4()), organization_id=org_id, user_id=admin_uid, role_id=admin_role_id, status="active"))
    db.add(OrganizationMembershipRow(id=str(uuid4()), organization_id=org_id, user_id=viewer_uid, role_id=reader_role_id, status="active"))
    db.add(OrganizationMembershipRow(id=str(uuid4()), organization_id=org_id, user_id=clin_uid, role_id=clin_role_id, status="active"))
    db.add(OrganizationMembershipRow(id=str(uuid4()), organization_id=org_id, user_id=susp_uid, role_id=clin_role_id, status="suspended"))
    db.add(OrganizationMembershipRow(id=str(uuid4()), organization_id=org_id, user_id=revoked_uid, role_id=clin_role_id, status="revoked"))
    db.add(OrganizationMembershipRow(id=str(uuid4()), organization_id=other_org_id, user_id=other_admin_uid, role_id=admin_role_id, status="active"))
    db.commit()

    return {
        "org_id": org_id,
        "other_org_id": other_org_id,
        "admin_uid": admin_uid,
        "viewer_uid": viewer_uid,
        "clin_uid": clin_uid,
        "other_admin_uid": other_admin_uid,
    }


def test_phase4_1_organization_overview_metrics_permissions_and_isolation() -> None:
    session_factory = _setup_mem_db()
    db = session_factory()
    ids = _seed_rbac_and_org(db)

    org_id = ids["org_id"]
    admin_uid = ids["admin_uid"]
    clin_uid = ids["clin_uid"]

    # Access requests: 2 pending, 1 approved, 1 rejected
    for status_val in ("pending", "pending", "approved", "rejected"):
        db.add(
            OrganizationAccessRequestRow(
                id=str(uuid4()),
                organization_id=org_id,
                requester_user_id=clin_uid,
                request_type="staff_clinician",
                status=status_val,
            )
        )

    # Patient + assessment + alerts (must NOT leak patient name/meds into overview)
    patient_id = str(uuid4())
    db.add(
        PatientRow(
            id=patient_id,
            organization_id=org_id,
            display_name="CONFIDENTIAL PATIENT PHI",
            age=68,
            egfr=38.0,
        )
    )
    assessment_id = str(uuid4())
    db.add(
        AssessmentRow(
            id=assessment_id,
            patient_id=patient_id,
            triggered_by=clin_uid,
            reference_version="v1",
            completeness_status="complete",
            summary_json="{}",
            disclaimer="Support only",
            no_issue_statement="None",
        )
    )
    high_alert_id = str(uuid4())
    db.add(
        AlertRow(
            id=high_alert_id,
            assessment_id=assessment_id,
            issue_type="interaction",
            severity="high",
            rule_id="INT001",
            reference_version="v1",
            med_ids_json="[]",
            med_names_json='["Warfarin"]',
            match_confidences_json="[]",
            suggested_action="Avoid combination",
            review_status="open",
        )
    )
    db.add(
        AlertRow(
            id=str(uuid4()),
            assessment_id=assessment_id,
            issue_type="renal",
            severity="moderate",
            rule_id="REN001",
            reference_version="v1",
            med_ids_json="[]",
            med_names_json='["Metformin"]',
            match_confidences_json="[]",
            suggested_action="Monitor eGFR",
            review_status="open",
        )
    )
    db.add(
        AlertRow(
            id=str(uuid4()),
            assessment_id=assessment_id,
            issue_type="renal",
            severity="high",
            rule_id="REN002",
            reference_version="v1",
            med_ids_json="[]",
            med_names_json='["NSAID"]',
            match_confidences_json="[]",
            suggested_action="Closed alert",
            review_status="confirmed",
        )
    )

    # Escalations: 2 active (1 unassigned, 1 assigned), 1 closed
    db.add(
        ClinicalEscalationRow(
            id=str(uuid4()),
            organization_id=org_id,
            patient_id=patient_id,
            alert_id=high_alert_id,
            escalated_by_user_id=admin_uid,
            assigned_clinician_user_id=None,
            reason="Urgent review",
            status="open",
        )
    )
    db.add(
        ClinicalEscalationRow(
            id=str(uuid4()),
            organization_id=org_id,
            patient_id=patient_id,
            alert_id=high_alert_id,
            escalated_by_user_id=admin_uid,
            assigned_clinician_user_id=clin_uid,
            reason="Assigned review",
            status="acknowledged",
        )
    )
    db.add(
        ClinicalEscalationRow(
            id=str(uuid4()),
            organization_id=org_id,
            patient_id=patient_id,
            alert_id=high_alert_id,
            escalated_by_user_id=admin_uid,
            assigned_clinician_user_id=clin_uid,
            reason="Done",
            status="closed",
        )
    )

    # Verified prescription job awaiting reconciliation
    doc_id = str(uuid4())
    db.add(
        PatientDocumentRow(
            id=doc_id,
            organization_id=org_id,
            patient_id=patient_id,
            uploaded_by=admin_uid,
            bucket_id="prescriptions",
            object_path=f"{org_id}/{patient_id}/rx.png",
            original_filename="rx.png",
            content_type="image/png",
            size_bytes=123,
            sha256_hex="abc",
        )
    )
    db.add(
        PrescriptionProcessingJobRow(
            id=str(uuid4()),
            organization_id=org_id,
            patient_id=patient_id,
            document_id=doc_id,
            requested_by=admin_uid,
            status="verified",
        )
    )

    # Audit events: 1 within 24h, 1 older than 24h
    db.add(
        AuditEventRow(
            id=str(uuid4()),
            organization_id=org_id,
            actor_user_id=admin_uid,
            action="role_assigned",
            target_type="organization_membership",
            target_id=clin_uid,
            outcome="success",
            occurred_at=datetime.now(UTC) - timedelta(hours=2),
        )
    )
    db.add(
        AuditEventRow(
            id=str(uuid4()),
            organization_id=org_id,
            actor_user_id=admin_uid,
            action="old_event",
            target_type="organization_membership",
            target_id=clin_uid,
            outcome="success",
            occurred_at=datetime.now(UTC) - timedelta(hours=48),
        )
    )
    db.commit()
    db.close()

    current_user_box = {"user": AuthenticatedUser(id=UUID(admin_uid), email="admin@chandrapuri.org", role="authenticated")}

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

        # 1. Authorized admin gets full overview
        res = client.get("/organization/overview", headers={"X-Organization-ID": org_id})
        assert res.status_code == 200, res.text
        data = res.json()
        assert data["organization"]["name"] == "Chandrapuri General"
        assert data["organization"]["status"] == "active"
        assert data["memberships"] == {"active": 3, "suspended": 1, "total": 4}
        assert data["access_requests"] == {"pending": 2, "approved": 1, "rejected": 1}
        assert data["operations"] == {
            "active_escalations": 2,
            "open_safety_findings": 2,
            "high_severity_findings": 1,
            "moderate_severity_findings": 1,
            "unassigned_escalations": 1,
            "pending_reconciliations": 1,
            "recent_audit_events_24h": 1,
        }
        assert data["reporting_window_hours"] == 24
        assert len(data["recent_activity"]) == 2
        assert "CONFIDENTIAL PATIENT PHI" not in res.text
        assert "Warfarin" not in res.text

        # 2. Membership-only viewer gets null for alert/audit/prescription counts (no fake 0)
        current_user_box["user"] = AuthenticatedUser(id=UUID(ids["viewer_uid"]), email="viewer@chandrapuri.org", role="authenticated")
        viewer_res = client.get("/organization/overview", headers={"X-Organization-ID": org_id})
        assert viewer_res.status_code == 200
        vdata = viewer_res.json()
        assert vdata["memberships"] == {"active": 3, "suspended": 1, "total": 4}
        assert vdata["operations"]["active_escalations"] is None
        assert vdata["operations"]["open_safety_findings"] is None
        assert vdata["operations"]["pending_reconciliations"] is None
        assert vdata["operations"]["recent_audit_events_24h"] is None
        assert vdata["recent_activity"] is None

        # 3. Clinician lacking organization.manage and membership.read receives 403
        current_user_box["user"] = AuthenticatedUser(id=UUID(clin_uid), email="clinician@chandrapuri.org", role="authenticated")
        clin_res = client.get("/organization/overview", headers={"X-Organization-ID": org_id})
        assert clin_res.status_code == 403

        # 4. Cross-organization access attempt returns 403
        current_user_box["user"] = AuthenticatedUser(id=UUID(ids["other_admin_uid"]), email="admin@other.org", role="authenticated")
        cross_res = client.get("/organization/overview", headers={"X-Organization-ID": org_id})
        assert cross_res.status_code == 403

        # 5. Empty organization returns clean 0 counts (not null) for its own admin
        empty_res = client.get("/organization/overview", headers={"X-Organization-ID": ids["other_org_id"]})
        assert empty_res.status_code == 200
        edata = empty_res.json()
        assert edata["memberships"] == {"active": 1, "suspended": 0, "total": 1}
        assert edata["access_requests"] == {"pending": 0, "approved": 0, "rejected": 0}
        assert edata["operations"]["active_escalations"] == 0
        assert edata["operations"]["open_safety_findings"] == 0
        assert edata["recent_activity"] == []
    finally:
        app.dependency_overrides.clear()
