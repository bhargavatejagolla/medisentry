from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.dependencies import get_current_user
from app.auth.schemas import AuthenticatedUser
from app.db.base import Base
from app.db.models.identity import (
    OrganizationMembershipRow,
    OrganizationRow,
    PermissionRow,
    ProfileRow,
    RolePermissionRow,
    RoleRow,
)
from app.db.models.medication import MedicationProductRow, MedicationSupplementaryProfileRow
from app.db.session import get_db
from app.main import app
from app.medications.ingestion import (
    commit_import_batch,
    ingest_supplementary_248k,
    stage_source_records,
)
from app.medications.ingestion.adapters import AZIndiaCSVAdapter, Medicine248KCSVAdapter


def _mem_session_factory() -> sessionmaker[Session]:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)


def _write_248k_sample(path: Path) -> Path:
    cols = (
        ["id", "name"]
        + [f"substitute{i}" for i in range(5)]
        + [f"sideEffect{i}" for i in range(42)]
        + [f"use{i}" for i in range(5)]
        + ["Chemical Class", "Habit Forming", "Therapeutic Class", "Action Class"]
    )
    row1 = ["1", "Augmentin 625 Duo Tablet", "Penciclav 500 mg/125 mg Tablet", "Moxikind-CV 625 Tablet", "", "", ""]
    row1 += ["Vomiting", "Nausea"] + [""] * 40
    row1 += ["Treatment of Bacterial infections"] + [""] * 4
    row1 += ["NA", "No", "ANTI INFECTIVES", "NA"]

    row2 = ["2", "Unmatched Drug 100", "Alt Drug A", "", "", "", ""]
    row2 += ["Dizziness"] + [""] * 41
    row2 += ["Pain relief"] + [""] * 4
    row2 += ["Macrolides", "Yes", "PAIN", "Macrolides"]

    lines = [",".join(cols), ",".join(row1), ",".join(row2)]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def test_248k_adapter_ingestion_and_reconciliation(tmp_path: Path) -> None:
    az_csv = tmp_path / "az.csv"
    az_csv.write_text(
        "id,name,price(₹),Is_discontinued,manufacturer_name,type,pack_size_label,short_composition1,short_composition2\n"
        '1,Augmentin 625 Duo Tablet,223.42,FALSE,GSK,allopathy,strip of 10 tablets,"Amoxycillin (500mg)","Clavulanic Acid (125mg)"\n',
        encoding="utf-8",
    )
    csv_248k = _write_248k_sample(tmp_path / "medicine_dataset.csv")

    SessionLocal = _mem_session_factory()
    db = SessionLocal()
    try:
        b = stage_source_records(db, AZIndiaCSVAdapter(az_csv).fetch_records())
        r = commit_import_batch(db, b.id, version_tag="az-248k-test")
        assert r.created_entities == 1

        fetched = Medicine248KCSVAdapter(csv_248k).fetch_records()
        assert len(fetched.records) == 2
        assert fetched.records[0].chemical_class is None  # 'NA' cleaned to None
        assert fetched.records[0].habit_forming is False
        assert fetched.records[1].habit_forming is True

        rep = ingest_supplementary_248k(db, fetched, catalogue_version_id=r.catalogue_version_id)
        assert rep.created == 2
        assert rep.matched == 1
        assert rep.unmatched == 1

        # Idempotent re-ingest updates rather than duplicating
        rep2 = ingest_supplementary_248k(db, fetched, catalogue_version_id=r.catalogue_version_id)
        assert rep2.created == 0
        assert rep2.updated == 2
        assert db.scalar(select(func.count(MedicationSupplementaryProfileRow.id))) == 2
    finally:
        db.close()


def test_medication_intelligence_api_endpoints(tmp_path: Path) -> None:
    az_csv = tmp_path / "az.csv"
    az_csv.write_text(
        "id,name,price(₹),Is_discontinued,manufacturer_name,type,pack_size_label,short_composition1,short_composition2\n"
        '1,Augmentin 625 Duo Tablet,223.42,FALSE,GSK,allopathy,strip of 10 tablets,"Amoxycillin (500mg)","Clavulanic Acid (125mg)"\n'
        '2,Augmentin 625 Syrup,150.00,FALSE,GSK,allopathy,bottle of 30ml syrup,"Amoxycillin (500mg/5ml)",\n',
        encoding="utf-8",
    )
    csv_248k = _write_248k_sample(tmp_path / "medicine_dataset.csv")

    SessionLocal = _mem_session_factory()
    seed_db = SessionLocal()
    try:
        org = OrganizationRow(slug="test-clinic", name="Test Clinic")
        user = ProfileRow(id="00000000-0000-0000-0000-000000000001", display_name="Dr. Test", status="active")
        role = RoleRow(name="clinician", description="clinician")
        perm = PermissionRow(code="patient.read", description="patient.read")
        seed_db.add_all([org, user, role, perm])
        seed_db.flush()
        seed_db.add(RolePermissionRow(role_id=role.id, permission_id=perm.id))
        seed_db.add(
            OrganizationMembershipRow(
                organization_id=org.id,
                user_id=user.id,
                role_id=role.id,
                status="active",
            )
        )
        b = stage_source_records(seed_db, AZIndiaCSVAdapter(az_csv).fetch_records())
        r = commit_import_batch(seed_db, b.id, version_tag="api-test-v1")
        ingest_supplementary_248k(
            seed_db,
            Medicine248KCSVAdapter(csv_248k).fetch_records(),
            catalogue_version_id=r.catalogue_version_id,
        )
        seed_db.commit()
        org_id = org.id
        prods = list(seed_db.scalars(select(MedicationProductRow).order_by(MedicationProductRow.product_name)).all())
        tab_id, syrup_id = prods[0].id, prods[1].id
    finally:
        seed_db.close()

    def _override_db():
        s = SessionLocal()
        try:
            yield s
        finally:
            s.close()

    def _override_user() -> AuthenticatedUser:
        return AuthenticatedUser(
            id="00000000-0000-0000-0000-000000000001",
            email="dr@test.local",
            role="authenticated",
        )

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_current_user] = _override_user
    headers = {"X-Organization-Id": org_id}

    try:
        client = TestClient(app)

        search_res = client.get("/medications/search?q=Augmentin&limit=10", headers=headers)
        assert search_res.status_code == 200
        body = search_res.json()
        assert body["total"] == 2

        detail_res = client.get(f"/medications/{tab_id}", headers=headers)
        assert detail_res.status_code == 200
        assert detail_res.json()["dosage_form"] == "tablet"

        ing_res = client.get(f"/medications/{tab_id}/ingredients", headers=headers)
        assert ing_res.status_code == 200
        assert len(ing_res.json()["ingredients"]) == 2

        cand_res = client.get(f"/medications/{tab_id}/candidates", headers=headers)
        assert cand_res.status_code == 200
        assert cand_res.json()["clinically_approved_substitution"] is False
        assert "Penciclav 500 mg/125 mg Tablet" in cand_res.json()["substitute_name_candidates"]

        cls_res = client.get(f"/medications/{tab_id}/classifications", headers=headers)
        assert cls_res.status_code == 200
        assert cls_res.json()["classifications"][0]["therapeutic_class"] == "ANTI INFECTIVES"

        cmp_res = client.post(
            "/medications/compare",
            json={"product_id_a": tab_id, "product_id_b": syrup_id},
            headers=headers,
        )
        assert cmp_res.status_code == 200
        assert cmp_res.json()["outcome"] == "partial_composition_match"
        assert cmp_res.json()["therapeutically_interchangeable"] is False

        res_res = client.post(
            "/medications/resolve",
            json={"medication_name": "Metformin 500mg"},
            headers=headers,
        )
        assert res_res.status_code == 200
        assert res_res.json()["parsed"]["normalized_name"] == "metformin"
    finally:
        app.dependency_overrides.clear()
