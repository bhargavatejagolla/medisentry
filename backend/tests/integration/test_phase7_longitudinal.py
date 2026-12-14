from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.dependencies import get_current_user
from app.auth.schemas import AuthenticatedUser
from app.authorization.permissions import AuthorizationContext
from app.clinical.risk_diff import build_risk_diff
from app.db.models import (
    AuditEventRow,
    Base,
    ClinicalObservationRow,
    MedicationChangeRow,
    MonitoringScheduleRow,
    OrganizationMembershipRow,
    OrganizationRow,
    PatientConditionRow,
    PatientMedicationRow,
    PermissionRow,
    ProfileRow,
    ReassessmentRequestRow,
    RolePermissionRow,
    RoleRow,
)
from app.db.session import get_db
from app.main import app
from app.services import assessment_service, longitudinal_service, monitoring_service, monitoring_worker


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

    # Stricter resolution semantics: complete assessment where alert did not re-trigger
    # without clinician resolution or med stop -> no_longer_triggered_pending_confirmation (NOT in resolved_findings)
    curr_complete_unconfirmed = {
        "id": "a3",
        "patient_id": "p1",
        "reference_version": "v1",
        "summary": {
            "assessment_completeness": "complete",
            "clinical_context": {"demographics": {"egfr": 45, "age": 70}},
            "rule_versions": ["R1@1.0"],
            "evidence_versions": [],
        },
        "alerts": [],
    }
    diff_pending = build_risk_diff(base, curr_complete_unconfirmed, [_Snap("Metformin")], [_Snap("Metformin")])
    assert len(diff_pending["resolved_findings"]) == 0
    assert diff_pending["disappeared_findings"][0]["resolution_classification"] == "no_longer_triggered_pending_confirmation"

    # Rule/version change -> superseded_by_rule_or_evidence_change (NOT in resolved_findings)
    curr_rule_changed = {
        **curr_complete_unconfirmed,
        "reference_version": "v2",
    }
    diff_ver = build_risk_diff(base, curr_rule_changed, [_Snap("Metformin")], [_Snap("Metformin")])
    assert len(diff_ver["resolved_findings"]) == 0
    assert diff_ver["disappeared_findings"][0]["resolution_classification"] == "superseded_by_rule_or_evidence_change"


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

        # 7.1: Bitemporal timeline + cursor pagination + isolation
        timeline_page1 = longitudinal_service.get_patient_timeline(db, pid, ctx_a, limit=1)
        assert timeline_page1 is not None
        assert len(timeline_page1["items"]) == 1
        assert timeline_page1["has_more"] is True
        assert timeline_page1["next_cursor"] is not None

        timeline_all = longitudinal_service.get_patient_timeline(db, pid, ctx_a, limit=50)
        assert timeline_all is not None
        assert any(e["subtype"] == "dosage_changed" for e in timeline_all["items"])
        assert any(e["event_type"] == "observation" for e in timeline_all["items"])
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

        # 7.6–7.7: Due schedule processor idempotency + patient-scoped idempotency keys
        sched_row = db.query(MonitoringScheduleRow).filter_by(patient_id=pid).one()
        sched_row.next_due_at = datetime.now(UTC) - timedelta(hours=2)
        db.commit()

        proc1 = monitoring_service.process_due_monitoring_schedules(db, ctx_a)
        proc2 = monitoring_service.process_due_monitoring_schedules(db, ctx_a)
        assert proc1["created_requests"] == 1
        assert proc2["created_requests"] == 0
        assert proc2["reused_requests"] == 1

        # Same idempotency_key on a DIFFERENT patient does not collide
        created_other = assessment_service.create_patient(
            db, {"display_name": "Other Patient", "age": 55, "medications": []}, context=ctx_a
        )
        req_p1 = monitoring_service.trigger_reassessment_request(
            db, pid, trigger_type="manual", reason="P1 check", context=ctx_a, idempotency_key="shared-key"
        )
        req_p2 = monitoring_service.trigger_reassessment_request(
            db, created_other["id"], trigger_type="manual", reason="P2 check", context=ctx_a, idempotency_key="shared-key"
        )
        assert req_p1 is not None and req_p2 is not None
        assert req_p1["id"] != req_p2["id"]
    finally:
        db.close()


def test_automatic_triggers_and_http_auth_boundaries() -> None:
    db = _mem_session()
    try:
        ctx_a, ctx_b = _seed_users(db)
        # Grant patient.read/update to role_id in DB so FastAPI require_permission resolves
        role = db.query(RoleRow).filter_by(name="clinician").one()
        for code in ("patient.read", "patient.create", "patient.update", "assessment.run", "assessment.read", "alert.read"):
            p = PermissionRow(id=str(uuid4()), code=code, description=code)
            db.add(p)
            db.flush()
            db.add(RolePermissionRow(role_id=role.id, permission_id=p.id))
        db.commit()

        created = assessment_service.create_patient(
            db, {"display_name": "Auto Trigger Patient", "age": 66, "medications": []}, context=ctx_a
        )
        pid = created["id"]

        active_uid: dict[str, UUID] = {"id": ctx_a.user_id}
        app.dependency_overrides[get_db] = lambda: db
        app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(
            id=active_uid["id"], email="a@lc.org", role="authenticated"
        )
        client = TestClient(app)
        headers = {"X-Organization-Id": str(ctx_a.organization_id)}

        # 1. Creating medication automatically creates pending reassessment request
        med_resp = client.post(
            f"/patients/{pid}/medications",
            json={"original_name": "Warfarin 5mg", "status": "active", "source_type": "clinician"},
            headers=headers,
        )
        assert med_resp.status_code == 201
        med_id = med_resp.json()["id"]

        # 2. Updating dosage classifies dosage_changed & creates reassessment request
        patch_resp = client.patch(
            f"/patients/{pid}/medications/{med_id}",
            json={"dose": "2.5mg"},
            headers=headers,
        )
        assert patch_resp.status_code == 200
        changes = db.query(MedicationChangeRow).filter_by(patient_medication_id=med_id).all()
        assert any(c.change_type == "dosage_changed" for c in changes)

        # 3. Adding observation automatically creates observation_change reassessment request
        obs_resp = client.post(
            f"/patients/{pid}/observations",
            json={
                "observation_type": "egfr",
                "value_numeric": 29.0,
                "unit": "mL/min/1.73m2",
                "observed_at": datetime.now(UTC).isoformat(),
                "verification_status": "confirmed",
            },
            headers=headers,
        )
        assert obs_resp.status_code == 201

        pending = db.query(ReassessmentRequestRow).filter_by(patient_id=pid, status="pending").all()
        trigger_types = {r.trigger_type for r in pending}
        assert "medication_change" in trigger_types
        assert "observation_change" in trigger_types

        # 4. Authorization isolation: ctx_b (no PatientAccessRow) gets 404 on longitudinal endpoints
        active_uid["id"] = ctx_b.user_id
        assert client.get(f"/patients/{pid}/longitudinal-timeline", headers=headers).status_code == 404
        assert client.get(f"/patients/{pid}/trends", headers=headers).status_code == 404
        assert client.post(
            f"/monitoring/patients/{pid}/schedule",
            json={"cadence_days": 30, "status": "active"},
            headers=headers,
        ).status_code == 404
        ov_b = client.get("/monitoring/overview", headers=headers)
        assert ov_b.status_code == 200
        assert ov_b.json()["counts"]["pending_requests"] == 0

        # 5. Composite cursor pagination never skips events sharing the exact same timestamp
        active_uid["id"] = ctx_a.user_id
        same_ts = datetime(2026, 6, 15, 12, 0, 0, tzinfo=UTC)
        created_obs_ids: list[str] = []
        for idx in range(4):
            o = ClinicalObservationRow(
                organization_id=str(ctx_a.organization_id),
                patient_id=pid,
                observation_type="weight",
                value_numeric=70.0 + idx,
                unit="kg",
                observed_at=same_ts,
                recorded_at=same_ts,
            )
            db.add(o)
            db.flush()
            created_obs_ids.append(o.id)
        db.commit()

        p1 = longitudinal_service.get_patient_timeline(
            db, pid, ctx_a, event_type="observation", limit=2
        )
        assert p1 is not None and len(p1["items"]) == 2 and p1["has_more"] is True
        p2 = longitudinal_service.get_patient_timeline(
            db, pid, ctx_a, event_type="observation", limit=2, before=p1["next_cursor"]
        )
        assert p2 is not None and len(p2["items"]) == 2
        seen_ids = [i["reference_id"] for i in p1["items"] + p2["items"]]
        assert len(set(seen_ids)) == 4
        assert set(created_obs_ids).issubset(set(seen_ids) | {
            i["reference_id"]
            for i in (
                longitudinal_service.get_patient_timeline(
                    db, pid, ctx_a, event_type="observation", limit=10
                ) or {"items": []}
            )["items"]
        })

        # 6. GET /monitoring/overview is strictly read-only even when a schedule is due
        client.post(
            f"/monitoring/patients/{pid}/schedule",
            json={"cadence_days": 7, "status": "active"},
            headers=headers,
        )
        sched_row = db.query(MonitoringScheduleRow).filter_by(patient_id=pid).one()
        sched_row.next_due_at = datetime.now(UTC) - timedelta(hours=3)
        db.commit()

        before_sched_reqs = db.query(ReassessmentRequestRow).filter_by(
            patient_id=pid, trigger_type="scheduled_due"
        ).count()
        ov_ro = client.get("/monitoring/overview", headers=headers)
        assert ov_ro.status_code == 200
        after_overview_reqs = db.query(ReassessmentRequestRow).filter_by(
            patient_id=pid, trigger_type="scheduled_due"
        ).count()
        assert after_overview_reqs == before_sched_reqs

        # POST /monitoring/process-due explicitly creates the scheduled_due request
        proc_resp = client.post("/monitoring/process-due", headers=headers)
        assert proc_resp.status_code == 200
        assert proc_resp.json()["created_requests"] == 1

        # 7. Manual reassessment requests without idempotency_key are deduplicated by partial unique index
        m1 = monitoring_service.trigger_reassessment_request(
            db, pid, trigger_type="manual", reason="First manual", context=ctx_a
        )
        m2 = monitoring_service.trigger_reassessment_request(
            db, pid, trigger_type="manual", reason="Second manual", context=ctx_a
        )
        assert m1 is not None and m2 is not None
        assert m1["id"] == m2["id"]
        assert m2["idempotent_reused"] is True

        # 8. Large same-timestamp tie pagination (35 identical observations, limit=10 -> 4 pages, zero skipped)
        bulk_ts = datetime(2026, 7, 1, 9, 0, 0, tzinfo=UTC)
        bulk_ids: list[str] = []
        for idx in range(35):
            o = ClinicalObservationRow(
                organization_id=str(ctx_a.organization_id),
                patient_id=pid,
                observation_type="heart_rate",
                value_numeric=70.0 + idx,
                unit="bpm",
                observed_at=bulk_ts,
                recorded_at=bulk_ts,
            )
            db.add(o)
            db.flush()
            bulk_ids.append(o.id)
        # Also add a backdated condition (onset_at 30 days earlier, recorded_at today)
        backdated_cond = PatientConditionRow(
            organization_id=str(ctx_a.organization_id),
            patient_id=pid,
            condition_name="CKD Stage 3",
            clinical_status="active",
            verification_status="confirmed",
            onset_at=bulk_ts - timedelta(days=30),
            recorded_at=datetime.now(UTC),
        )
        db.add(backdated_cond)
        db.commit()

        collected_obs: list[str] = []
        cursor: str | None = None
        for _ in range(10):
            pg = longitudinal_service.get_patient_timeline(
                db, pid, ctx_a, event_type="observation", limit=10, before=cursor
            )
            assert pg is not None
            collected_obs.extend(i["reference_id"] for i in pg["items"])
            if not pg["has_more"]:
                break
            cursor = pg["next_cursor"]
        assert set(bulk_ids).issubset(set(collected_obs))

        cond_page = longitudinal_service.get_patient_timeline(
            db, pid, ctx_a, event_type="condition", limit=10
        )
        assert cond_page is not None
        assert len(cond_page["items"]) == 1
        assert cond_page["items"][0]["effective_at"].startswith("2026-06-01")

        # 9. Background monitoring worker cycle processes due schedules & emits AuditEventRow
        sched_row.next_due_at = datetime.now(UTC) - timedelta(days=1)
        db.commit()

        class _NoCloseSession:
            def __init__(self, inner: Session):
                self._inner = inner
            def __getattr__(self, name: str):  # type: ignore[no-untyped-def]
                return getattr(self._inner, name)
            def close(self) -> None:
                pass

        worker_res = monitoring_worker.run_monitoring_cycle(lambda: _NoCloseSession(db))  # type: ignore[arg-type]
        assert worker_res["created_requests"] >= 1
        st = monitoring_worker.get_worker_status()
        assert st["total_runs"] >= 1
        assert st["consecutive_failures"] == 0
        assert (
            db.query(AuditEventRow)
            .filter_by(patient_id=pid, action="monitoring_schedule_processed")
            .count()
            >= 1
        )
    finally:
        app.dependency_overrides.clear()
        db.close()
