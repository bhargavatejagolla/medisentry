from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text

BACKEND_DIR = Path(__file__).resolve().parents[2]


def _cfg(url: str) -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    return cfg


def test_clean_sqlite_upgrade_and_drift_check(tmp_path: Path) -> None:
    db_file = tmp_path / "clean.db"
    url = f"sqlite:///{db_file}"
    cfg = _cfg(url)

    command.upgrade(cfg, "head")
    command.check(cfg)

    eng = create_engine(url)
    tables = set(inspect(eng).get_table_names())
    eng.dispose()
    assert "patients" in tables
    assert "patient_documents" in tables
    assert "audit_events" in tables
    assert "alembic_version" in tables
    assert len(tables) == 57  # 56 ORM tables + alembic_version


def test_legacy_data_preservation_downgrade_and_reupgrade(tmp_path: Path) -> None:
    db_file = tmp_path / "legacy.db"
    url = f"sqlite:///{db_file}"
    cfg = _cfg(url)

    # 1. Start at 0001_legacy and insert legacy clinical rows
    command.upgrade(cfg, "0001_legacy")
    eng = create_engine(url)
    pid = str(uuid4())
    mid = str(uuid4())
    aid = str(uuid4())
    alid = str(uuid4())
    now = datetime.now(UTC).isoformat()

    with eng.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO patients (id, age, weight_kg, egfr, pregnant, diagnoses_json, created_at) "
                "VALUES (:id, 68, 72.0, 32.0, 0, '[]', :ts)"
            ),
            {"id": pid, "ts": now},
        )
        conn.execute(
            text(
                "INSERT INTO patient_medications (id, patient_id, original_name, status, source, verified, resolution_ambiguity) "
                "VALUES (:id, :pid, 'Warf', 'active', 'clinician', 1, 0)"
            ),
            {"id": mid, "pid": pid},
        )
        conn.execute(
            text(
                "INSERT INTO assessments (id, patient_id, reference_version, summary_json, unresolved_json, disclaimer, no_issue_statement, created_at) "
                "VALUES (:id, :pid, 'v1', '{}', '[]', 'Clinician decides.', 'No issue found.', :ts)"
            ),
            {"id": aid, "pid": pid, "ts": now},
        )
        conn.execute(
            text(
                "INSERT INTO alerts (id, assessment_id, issue_type, severity, rule_id, reference_version, med_ids_json, med_names_json, match_confidences_json, uncertainty, patient_context_json, suggested_action, limitations, score, title, reasoning_json, review_status) "
                "VALUES (:id, :aid, 'interaction', 'high', 'INT001', 'v1', '[]', '[]', '[]', 0, '{}', 'Review', '', 1.0, 'High', '{}', 'open')"
            ),
            {"id": alid, "aid": aid},
        )

    # 2. Upgrade to head and verify all legacy rows survived
    command.upgrade(cfg, "head")
    with eng.connect() as conn:
        assert conn.execute(text("SELECT COUNT(*) FROM patients")).scalar() == 1
        assert conn.execute(text("SELECT COUNT(*) FROM patient_medications")).scalar() == 1
        assert conn.execute(text("SELECT COUNT(*) FROM assessments")).scalar() == 1
        assert conn.execute(text("SELECT COUNT(*) FROM alerts")).scalar() == 1

    # 3. Downgrade to 0001_legacy and re-upgrade to head
    command.downgrade(cfg, "0001_legacy")
    tables_after_down = set(inspect(eng).get_table_names())
    assert {"patients", "patient_medications", "assessments", "alerts"}.issubset(
        tables_after_down
    )
    assert "audit_events" not in tables_after_down

    command.upgrade(cfg, "head")
    with eng.connect() as conn:
        assert conn.execute(text("SELECT COUNT(*) FROM patients")).scalar() == 1
    eng.dispose()


def test_offline_postgres_sql_generation(capsys: object) -> None:
    cfg = _cfg("postgresql+psycopg://user:pass@localhost:5432/postgres")
    command.upgrade(cfg, "head", sql=True)
