from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import create_engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.authorization.permissions import AuthorizationContext
from app.clinical.risk_diff import build_risk_diff
from app.db.models import (
    Base,
    MonitoringScheduleRow,
    OrganizationMembershipRow,
    OrganizationRow,
    PatientRow,
    ProfileRow,
    ReassessmentRequestRow,
    RoleRow,
)
from app.services import monitoring_service, monitoring_worker


def _mem_session_factory() -> sessionmaker[Session]:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)


def _seed_due_schedule(db: Session) -> tuple[str, str]:
    org_id = str(uuid4())
    role_id = str(uuid4())
    user_id = str(uuid4())
    pid = str(uuid4())
    db.add(OrganizationRow(id=org_id, name="Rel Org", slug=f"rel-{org_id[:8]}", status="active"))
    db.add(RoleRow(id=role_id, name="clinician", description="Clinician"))
    db.add(ProfileRow(id=user_id, email="rel@org.test", display_name="Dr. Rel", status="active"))
    db.add(
        OrganizationMembershipRow(
            id=str(uuid4()), organization_id=org_id, user_id=user_id, role_id=role_id, status="active"
        )
    )
    db.add(PatientRow(id=pid, organization_id=org_id, age=68, pregnant=False, diagnoses_json="[]"))
    db.add(
        MonitoringScheduleRow(
            id=str(uuid4()),
            organization_id=org_id,
            patient_id=pid,
            cadence_days=14,
            status="active",
            next_due_at=datetime.now(UTC) - timedelta(hours=2),
            created_by=user_id,
        )
    )
    db.commit()
    return org_id, pid


def test_worker_lock_contention_outage_sanitization_and_recovery() -> None:
    factory = _mem_session_factory()
    db = factory()
    try:
        _org_id, pid = _seed_due_schedule(db)
    finally:
        db.close()

    # 1. Lock held by another replica -> Worker 2 skips without creating requests
    r_busy = monitoring_worker.run_monitoring_cycle(
        factory,
        lock_acquirer=lambda _s: False,
    )
    assert r_busy["skipped_lock_busy"] is True
    assert r_busy["created_requests"] == 0

    # 2. Database outage -> sanitized error message (no credentials/raw SQL leaked)
    def _failing_factory() -> Session:
        raise OperationalError(
            "SELECT 1",
            {},
            Exception("FATAL: password authentication failed for postgresql://user:SUPER_SECRET_PW@db.host/pg"),
        )

    # Trigger OperationalError inside acquire/query
    class _BrokenSession:
        bind = None

        def execute(self, *args: object, **kwargs: object) -> None:
            raise OperationalError(
                "SELECT 1",
                {},
                Exception("connection refused to postgresql://admin:TOP_SECRET@10.0.0.1/medisentry"),
            )
        def scalars(self, *args: object, **kwargs: object) -> None:
            raise OperationalError(
                "SELECT 1",
                {},
                Exception("connection refused to postgresql://admin:TOP_SECRET@10.0.0.1/medisentry"),
            )
        def rollback(self) -> None:
            pass
        def close(self) -> None:
            pass

    r_err = monitoring_worker.run_monitoring_cycle(lambda: _BrokenSession())  # type: ignore[arg-type]
    assert r_err["error_code"] == "database_unavailable"
    status_err = monitoring_worker.get_worker_status()
    assert status_err["state"] == "failing"
    assert status_err["consecutive_failures"] >= 1
    assert "TOP_SECRET" not in (status_err["last_error_message"] or "")
    assert "postgresql://" not in (status_err["last_error_message"] or "")

    # 3. Recovery after DB restoration -> processes due schedule and clears error state
    released = {"count": 0}
    r_ok = monitoring_worker.run_monitoring_cycle(
        factory,
        lock_acquirer=lambda _s: True,
        lock_releaser=lambda _s: released.__setitem__("count", released["count"] + 1),
    )
    assert r_ok["created_requests"] == 1
    assert released["count"] == 1
    status_ok = monitoring_worker.get_worker_status()
    assert status_ok["consecutive_failures"] == 0
    assert status_ok["last_error_code"] is None
    assert status_ok["last_error_message"] is None

    # 4. Restart idempotency: running again reuses existing request instead of duplicating
    r_dup = monitoring_worker.run_monitoring_cycle(factory)
    assert r_dup["created_requests"] == 0
    assert r_dup["reused_requests"] == 1

    verify_db = factory()
    try:
        assert verify_db.query(ReassessmentRequestRow).filter_by(patient_id=pid).count() == 1
    finally:
        verify_db.close()


def test_worker_async_cancellation_and_graceful_shutdown() -> None:
    async def _run() -> None:
        task = asyncio.create_task(monitoring_worker._worker_loop(60))
        await asyncio.sleep(0.05)
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
        st = monitoring_worker.get_worker_status()
        assert st["running"] is False
        assert st["state"] == "stopped"

    asyncio.run(_run())


def test_risk_diff_clinical_regression_matrix() -> None:
    class _Snap:
        def __init__(self, name: str, status: str = "active", resolved: str | None = "MED1"):
            self.original_name = name
            self.status = status
            self.resolved_med_id = resolved

    base_alert_renal = {
        "id": "al-r",
        "issue_type": "renal",
        "rule_id": "RENAL_1",
        "severity": "high",
        "med_ids": ["MED1"],
        "med_names": ["Metformin"],
        "reasoning": {"renal_category": "egfr_lt_30"},
        "reference_version": "v1",
        "review_status": "open",
        "evidence_records": [{"source_name": "KDIGO", "source_version": "2024", "locator": "p12"}],
        "uncertainty": False,
    }
    base_alert_ddi = {
        "id": "al-d",
        "issue_type": "interaction",
        "rule_id": "DDI_1",
        "severity": "high",
        "med_ids": ["MED2", "MED3"],
        "med_names": ["Warfarin", "Ibuprofen"],
        "reasoning": {"ingredients": ["warfarin", "ibuprofen"]},
        "reference_version": "v1",
        "review_status": "resolved",
        "evidence_records": [{"source_name": "FDA", "source_version": "1.0", "locator": "s7"}],
        "uncertainty": False,
    }

    base = {
        "id": "b1",
        "patient_id": "p1",
        "reference_version": "v1",
        "summary": {
            "assessment_completeness": "complete",
            "clinical_context": {"demographics": {"egfr": 28, "age": 72}},
            "rule_versions": ["RENAL_1@1.0", "DDI_1@1.0"],
            "evidence_versions": ["KDIGO@2024"],
        },
        "alerts": [base_alert_renal, base_alert_ddi],
    }

    # Case A: Missing eGFR + clinician-resolved DDI not re-triggered + identity correction
    curr_a = {
        "id": "c1",
        "patient_id": "p1",
        "reference_version": "v1",
        "summary": {
            "assessment_completeness": "complete",
            "clinical_context": {"demographics": {"egfr": None, "age": 72}},
            "rule_versions": ["RENAL_1@1.0", "DDI_1@1.0"],
            "evidence_versions": ["KDIGO@2024"],
        },
        "alerts": [],
    }
    diff_a = build_risk_diff(
        base,
        curr_a,
        [_Snap("Metformin", "active", "MED_OLD"), _Snap("Warfarin"), _Snap("Ibuprofen")],
        [_Snap("Metformin", "active", "MED_CORRECTED"), _Snap("Warfarin"), _Snap("Ibuprofen")],
    )
    by_rule = {d["alert"]["rule_id"]: d["resolution_classification"] for d in diff_a["disappeared_findings"]}
    assert by_rule["RENAL_1"] == "indeterminate_incomplete_context"
    assert by_rule["DDI_1"] == "confirmed_clinical_resolution"
    assert [a["rule_id"] for a in diff_a["resolved_findings"]] == ["DDI_1"]
    assert any(m["name"] == "Metformin" and m["current_resolved_id"] == "MED_CORRECTED" for m in diff_a["medications_changed"])

    # Case B: Persistent alert with evidence version change & multiplicity uncertainty
    curr_b = {
        "id": "c2",
        "patient_id": "p1",
        "reference_version": "v1",
        "summary": base["summary"],
        "alerts": [
            {
                **base_alert_renal,
                "evidence_records": [{"source_name": "KDIGO", "source_version": "2026", "locator": "p14"}],
            },
            {**base_alert_ddi, "id": "al-d-1"},
            {**base_alert_ddi, "id": "al-d-2"},
        ],
    }
    diff_b = build_risk_diff(
        base,
        curr_b,
        [_Snap("Metformin"), _Snap("Warfarin"), _Snap("Ibuprofen")],
        [_Snap("Metformin"), _Snap("Warfarin"), _Snap("Ibuprofen")],
    )
    assert any(c["change_type"] == "changed_evidence" for c in diff_b["changed_findings"])
    assert len(diff_b["uncertain_findings"]) >= 1
