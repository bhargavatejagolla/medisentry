from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.authorization.permissions import AuthorizationContext
from app.clinical.risk_diff import build_risk_diff
from app.db.models import (
    Base,
    ClinicalObservationRow,
    MedicationChangeRow,
    OrganizationMembershipRow,
    OrganizationRow,
    PatientMedicationRow,
    ProfileRow,
    RoleRow,
)
from app.services import assessment_service, longitudinal_service, monitoring_service


def _mem_session() -> Session:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)()


def _seed_users(db: Session) -> tuple[AuthorizationContext, AuthorizationContext]:
    org_id = str(uuid4())
    role_id = str(uuid4())
    user_a = uuid4()
    user_b = uuid4()
    db.add(OrganizationRow(id=org_id, name="Longitudinal Clinic", slug=f"lc-{org_id[:8]}", status="active"))
    db.add(RoleRow(id=role_id, name="clinician", description="Clinician"))
    db.add(ProfileRow(id=str(user_a), email="a@lc.org", display_name="Dr. Alpha", status="active"))
    db.add(ProfileRow(id=str(user_b), email="b@lc.org", display_name="Dr. Beta", status="active"))
    db.add(
        OrganizationMembershipRow(
            id=str(uuid4()), organization_id=org_id, user_id=str(user_a), role_id=role_id, status="active"
        )
    )
    db.add(
        OrganizationMembershipRow(
            id=str(uuid4()), organization_id=org_id, user_id=str(user_b), role_id=role_id, status="active"
        )
    )
    db.commit()
    perms = frozenset({"patient.read", "patient.create", "patient.update", "assessment.run", "assessment.read", "alert.read"})
    return (
        AuthorizationContext(user_id=user_a, organization_id=UUID(org_id), membership_id=uuid4(), permissions=perms, role_keys=frozenset({"clinician"})),
        AuthorizationContext(user_id=user_b, organization_id=UUID(org_id), membership_id=uuid4(), permissions=perms, role_keys=frozenset({"clinician"})),
    )


def test_risk_diff_prevents_false_resolution_on_incomplete_context() -> None:
    base = {
        "id": "a1",
        "patient_id": "p1",
        "reference_version": "v1",
        "summary": {
            "assessment_completeness": "complete",
            "clinical_context": {"demographics": {"egfr": 28, "age": 70}},
            "rule_versions": ["R1@1.0"],
            "evidence_versions": [],
        },
        "alerts": [
            {
                "id": "al1",
                "issue_type": "renal",
                "rule_id": "RENAL_01",
                "severity": "high",
                "med_ids": ["MED1"],
                "med_names": ["Metformin"],
                "reasoning": {"renal_category": "egfr_lt_30"},
                "reference_version": "v1",
                "evidence_records": [],
                "uncertainty": False,
            }
        ],
    }
    curr_incomplete = {
        "id": "a2",
        "patient_id": "p1",
        "reference_version": "v1",
        "summary": {
            "assessment_completeness": "incomplete",
            "failed_evaluators": ["renal"],
            "clinical_context": {"demographics": {"egfr": None, "age": 70}},
            "rule_versions": ["R1@1.0"],
            "evidence_versions": [],
        },
        "alerts": [],
    }

    class _Snap:
        def __init__(self, name: str, status: str = "active", resolved: str | None = "MED1"):
            self.original_name = name
            self.status = status
            self.resolved_med_id = resolved

    diff = build_risk_diff(base, curr_incomplete, [_Snap("Metformin")], [_Snap("Metformin")])
    assert diff["is_incomplete_comparison"] is True
    # Disappeared renal alert under incomplete context MUST NOT be placed in resolved_findings
    assert len(diff["resolved_findings"]) == 0
    assert len(diff["disappeared_findings"]) == 1
    assert diff["disappeared_findings"][0]["resolution_classification"] == "indeterminate_incomplete_context"
    assert any(c["field"] == "egfr" for c in diff["context_diff"])


def test_phase7_timeline_trends_and_idempotent_monitoring() -> None:
    db = _mem_session()
    try:
        ctx_a, ctx_b = _seed_users(db)
        created = assessment_service.create_patient(
            db,
            {
                "display_name": "Longitudinal Patient",
                "age": 69,
                "weight_kg": 70,
                "egfr": 45,
                "medications": [
                    {"original_name": "Warf", "status": "active", "source": "clinician"},
                    {"original_name": "Brufen 400mg", "status": "active", "source": "patient"},
                ],
            },
            context=ctx_a,
        )
        pid = created["id"]
        med_id = created["medications"][0]["id"]

        # Record a dosage change + clinical observation
        now = datetime.now(UTC)
        db.add(
            MedicationChangeRow(
                id=str(uuid4()),
                patient_medication_id=med_id,
                change_type="dosage_changed",
                previous_state_json=json.dumps({"dose": "5mg"}),
                new_state_json=json.dumps({"original_name": "Warf", "dose": "2.5mg", "source": "clinician"}),
                changed_by=str(ctx_a.user_id),
                effective_at=now - timedelta(days=1),
                recorded_at=now,
            )
        )
        db.add(
            ClinicalObservationRow(
                organization_id=str(ctx_a.organization_id),
                patient_id=pid,
                observation_type="egfr",
                value_numeric=32.0,
                unit="mL/min/1.73m2",
                observed_at=now,
                recorded_at=now,
            )
        )
        db.commit()

        # 7.1: Bitemporal timeline + isolation
        timeline = longitudinal_service.get_patient_timeline(db, pid, ctx_a)
        assert timeline is not None
        assert any(e["subtype"] == "dosage_changed" for e in timeline)
        assert any(e["event_type"] == "observation" for e in timeline)
        assert longitudinal_service.get_patient_timeline(db, pid, ctx_b) is None

        # 7.6–7.7: Configurable monitoring schedule & idempotent reassessment requests
        sched = monitoring_service.upsert_monitoring_schedule(db, pid, 14, "active", ctx_a)
        assert sched is not None
        assert sched["cadence_days"] == 14

        r1 = monitoring_service.trigger_reassessment_request(
            db, pid, trigger_type="medication_change", reason="Warfarin dose reduced", context=ctx_a, idempotency_key=f"med:{med_id}:1"
        )
        r2 = monitoring_service.trigger_reassessment_request(
            db, pid, trigger_type="medication_change", reason="Warfarin dose reduced", context=ctx_a, idempotency_key=f"med:{med_id}:1"
        )
        assert r1 is not None and r2 is not None
        assert r1["id"] == r2["id"]
        assert r2["idempotent_reused"] is True

        ov_a = monitoring_service.get_monitoring_overview(db, ctx_a)
        assert ov_a["counts"]["pending_requests"] == 1
        assert ov_a["counts"]["active_schedules"] == 1
        ov_b = monitoring_service.get_monitoring_overview(db, ctx_b)
        assert ov_b["counts"]["pending_requests"] == 0

        # Running an assessment completes the pending request & advances schedule
        a1 = assessment_service.run_and_persist_assessment(db, pid, context=ctx_a)
        assert a1 is not None
        ov_after = monitoring_service.get_monitoring_overview(db, ctx_a)
        assert ov_after["counts"]["pending_requests"] == 0

        # Stop Ibuprofen & run second assessment -> Risk Diff classifies mitigated_by_med_change
        med2 = db.query(PatientMedicationRow).filter_by(patient_id=pid, original_name="Brufen 400mg").first()
        assert med2 is not None
        med2.status = "discontinued"
        db.commit()

        a2 = assessment_service.run_and_persist_assessment(db, pid, context=ctx_a)
        assert a2 is not None
        diff = assessment_service.compare_assessments(db, a1["id"], a2["id"], ctx_a)
        assert diff is not None
        assert "brufen 400mg" in diff["medications_removed"]
        assert any(d["resolution_classification"] == "mitigated_by_med_change" for d in diff["disappeared_findings"])

        # 7.5: Longitudinal trends
        trends = longitudinal_service.get_patient_trends(db, pid, ctx_a)
        assert trends is not None
        assert len(trends["assessment_points"]) == 2
        assert len(trends["egfr_series"]) == 1
    finally:
        db.close()
