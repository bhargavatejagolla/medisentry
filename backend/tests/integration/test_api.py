from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import Base
from app.services import assessment_service


def _mem_session() -> Session:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)()


def test_full_patient_assessment_and_review_flow() -> None:
    db = _mem_session()
    try:
        created = assessment_service.create_patient(
            db,
            {
                "age": 68,
                "weight_kg": 72,
                "egfr": 32,
                "pregnant": False,
                "diagnoses": ["hypertension"],
                "medications": [
                    {"original_name": "Warf", "status": "active", "source": "clinician"},
                    {"original_name": "Brufen 400mg", "status": "active", "source": "patient"},
                    {"original_name": "Unknown-Pill", "status": "unknown", "source": "patient"},
                ],
            },
        )
        assert created["id"]
        assert len(created["medications"]) == 3
        assert created["medications"][0]["resolved_med_id"] == "MED002"
        assert created["medications"][2]["resolved_med_id"] is None

        assessment = assessment_service.run_and_persist_assessment(db, created["id"])
        assert assessment is not None
        assert assessment["summary"]["high"] >= 1
        assert len(assessment["alerts"]) >= 1

        alert_id = assessment["alerts"][0]["id"]
        reviewed = assessment_service.review_alert(db, alert_id, "acknowledge")
        assert reviewed is not None
        assert reviewed["review_status"] == "acknowledged"

        fetched = assessment_service.get_assessment(db, assessment["id"])
        assert fetched is not None
        assert fetched["alerts"][0]["review_status"] == "acknowledged"

        history = assessment_service.get_patient_history(db, created["id"])
        assert len(history) == 1
    finally:
        db.close()
