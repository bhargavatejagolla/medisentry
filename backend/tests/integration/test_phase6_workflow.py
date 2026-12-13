from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.authorization.permissions import AuthorizationContext
from app.clinical.evidence import compute_evidence_freshness
from app.db.models import (
    Base,
    OrganizationMembershipRow,
    OrganizationRow,
    PatientAccessRow,
    PatientMedicationRow,
    ProfileRow,
    RoleRow,
)
from app.services import assessment_service, dashboard_service, workqueue_service


def _mem_session() -> Session:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)()


def _seed_org_and_users(db: Session) -> tuple[AuthorizationContext, AuthorizationContext]:
    org_id = str(uuid4())
    role_id = str(uuid4())
    user_a = uuid4()
    user_b = uuid4()
    mem_a = uuid4()
    mem_b = uuid4()

    db.add(OrganizationRow(id=org_id, name="Test Clinic", slug=f"clinic-{org_id[:8]}", status="active"))
    db.add(RoleRow(id=role_id, name="clinician", description="Clinician"))
    db.add(ProfileRow(id=str(user_a), email="dr.a@example.com", display_name="Dr. A", status="active"))
    db.add(ProfileRow(id=str(user_b), email="dr.b@example.com", display_name="Dr. B", status="active"))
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
        assert len(summary["reassessment_queue"]) == 1
        assert summary["reassessment_queue"][0]["patient_id"] == patient_id
    finally:
        db.close()
