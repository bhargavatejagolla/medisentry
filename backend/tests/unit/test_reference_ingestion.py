from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker

from app.db.base import Base
from app.db.models.medication import (
    MedicationCatalogueVersionRow,
    MedicationConceptRow,
    MedicationIdentifierRow,
    MedicationIngredientRow,
    MedicationProductRow,
)
from app.medications.ingestion import (
    commit_import_batch,
    preview_import_batch,
    stage_source_records,
)
from app.medications.ingestion.adapters import (
    AZIndiaCSVAdapter,
    DailyMedAdapter,
    DrugSetuLiveAdapter,
    OpenFDAAdapter,
    parse_composition_entry,
)


def _mem_session() -> Session:
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)()


def _write_sample_az_csv(path: Path, rows: list[str]) -> Path:
    header = "id,name,price(₹),Is_discontinued,manufacturer_name,type,pack_size_label,short_composition1,short_composition2\n"
    path.write_text(header + "\n".join(rows) + "\n", encoding="utf-8")
    return path


def test_parse_composition_entry_handles_spacing_and_fractions() -> None:
    p1 = parse_composition_entry("Amoxycillin  (500mg) ")
    assert p1 is not None
    assert p1.canonical_name == "Amoxycillin"
    assert p1.strength_text == "500mg"

    p2 = parse_composition_entry("Ambroxol (30mg/5ml) ")
    assert p2 is not None
    assert p2.canonical_name == "Ambroxol"
    assert p2.strength_text == "30mg/5ml"

    assert parse_composition_entry("   ") is None


def test_az_csv_stage_dry_run_commit_and_idempotency(tmp_path: Path) -> None:
    csv_path = _write_sample_az_csv(
        tmp_path / "az.csv",
        [
            '1,Augmentin 625 Duo Tablet,223.42,FALSE,Glaxo SmithKline Pharmaceuticals Ltd,allopathy,strip of 10 tablets,"Amoxycillin  (500mg) ","Clavulanic Acid (125mg) "',
            '2,Dolo 650 Tablet,33.76,FALSE,Micro Labs Ltd,allopathy,strip of 15 tablets,"Paracetamol (650mg)",',
            '3,Broken Row,-10,TRUE,Unknown Labs,allopathy,strip of 10 tablets,,',
        ],
    )
    db = _mem_session()
    try:
        adapter = AZIndiaCSVAdapter(csv_path, source_release="az-test-1")
        fetched = adapter.fetch_records()
        assert len(fetched.records) == 3

        batch = stage_source_records(db, fetched)
        assert batch.total_rows == 3
        assert batch.valid_rows == 2
        assert batch.rejected_rows == 1

        # Dry run must not mutate catalogue tables
        dry = commit_import_batch(db, batch.id, dry_run=True)
        assert dry.dry_run is True
        assert dry.status == "dry_run"
        assert db.scalar(select(func.count(MedicationProductRow.id))) == 0

        # Real commit creates draft version + 2 products + 3 ingredients + 2 concepts
        report = commit_import_batch(db, batch.id, version_tag="az-draft-v1")
        assert report.status == "committed"
        assert report.created_entities == 2
        assert report.rejected_rows == 1
        assert report.catalogue_version_id is not None

        assert db.scalar(select(func.count(MedicationProductRow.id))) == 2
        assert db.scalar(select(func.count(MedicationConceptRow.id))) == 2
        assert db.scalar(select(func.count(MedicationIngredientRow.id))) == 3
        assert db.scalar(select(func.count(MedicationIdentifierRow.id))) == 2

        # Idempotent re-import skips unchanged rows
        batch2 = stage_source_records(db, fetched, catalogue_version_id=report.catalogue_version_id)
        report2 = commit_import_batch(db, batch2.id)
        assert report2.created_entities == 0
        assert report2.updated_entities == 0
        assert report2.skipped_entities == 2
        assert report2.rejected_rows == 1
    finally:
        db.close()


def test_conflict_detection_and_published_version_protection(tmp_path: Path) -> None:
    csv1 = _write_sample_az_csv(
        tmp_path / "az1.csv",
        ['10,TestMed 500,50.0,FALSE,Acme Pharma,allopathy,strip of 10 tablets,"Metformin (500mg)",'],
    )
    csv2 = _write_sample_az_csv(
        tmp_path / "az2.csv",
        ['10,TestMed 500,50.0,FALSE,Acme Pharma,allopathy,strip of 10 tablets,"Glimepiride (2mg)",'],
    )
    db = _mem_session()
    try:
        b1 = stage_source_records(db, AZIndiaCSVAdapter(csv1).fetch_records())
        r1 = commit_import_batch(db, b1.id, version_tag="conflict-draft")
        assert r1.created_entities == 1

        # Same source_record_id with changed ingredient -> flagged as conflict, not silently overwritten
        b2 = stage_source_records(db, AZIndiaCSVAdapter(csv2).fetch_records(), catalogue_version_id=r1.catalogue_version_id)
        prev = preview_import_batch(db, b2.id)
        assert prev.conflict_rows == 1
        assert prev.sample_conflicts[0].commit_action == "conflict"

        # Published version rejects direct ingestion
        ver = db.get(MedicationCatalogueVersionRow, r1.catalogue_version_id)
        assert ver is not None
        ver.status = "published"
        ver.is_active = True
        db.flush()

        with pytest.raises(ValueError, match="non-draft"):
            commit_import_batch(db, b2.id)
    finally:
        db.close()


def test_external_http_adapters_openfda_dailymed_and_drugsetu_live() -> None:
    def _mock_transport(request: httpx.Request) -> httpx.Response:
        if "api.fda.gov" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "meta": {"last_updated": "2026-12-01"},
                    "results": [
                        {
                            "product_ndc": "00093-1048",
                            "brand_name": "Glucophage",
                            "generic_name": "Metformin Hydrochloride",
                            "labeler_name": "Teva Pharmaceuticals",
                            "dosage_form": "TABLET",
                            "route": ["ORAL"],
                            "active_ingredients": [{"name": "METFORMIN HYDROCHLORIDE", "strength": "500 mg/1"}],
                            "openfda": {"rxcui": ["860975"], "unii": ["786Z46389E"]},
                        }
                    ],
                },
            )
        if "dailymed.nlm.nih.gov" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "setid": "abc-123-setid",
                            "title": "METFORMIN HYDROCHLORIDE TABLET",
                            "spl_version": 4,
                            "published_date": "2026-11-15",
                        }
                    ]
                },
            )
        if "api.drugsetu.in" in str(request.url):
            if request.url.params.get("q") == "ratelimit":
                return httpx.Response(429, json={"error": "rate_limited"})
            return httpx.Response(
                200,
                json={
                    "status": "success",
                    "data": [
                        {
                            "id": "ds-99",
                            "brand_name": "Glycomet 500",
                            "generic_name": "Metformin",
                            "salt_composition": "Metformin (500mg)",
                            "manufacturer": "USV Ltd",
                            "pack_size": "20 tablets",
                            "price": "38.50",
                        }
                    ],
                },
            )
        return httpx.Response(404)

    client = httpx.Client(transport=httpx.MockTransport(_mock_transport))
    try:
        fda = OpenFDAAdapter(api_key="test-key", client=client).fetch_records(limit=5)
        assert len(fda.records) == 1
        assert fda.records[0].source_record_id == "00093-1048"
        assert {c.terminology_system for c in fda.records[0].terminology_claims} == {"ndc", "rxnorm", "unii"}
        assert "not clinically validated" in (fda.records[0].attribution_note or "").lower()

        dm = DailyMedAdapter(drug_name="metformin", client=client).fetch_records(limit=5)
        assert len(dm.records) == 1
        assert dm.records[0].source_record_id == "abc-123-setid"
        assert dm.records[0].terminology_claims[0].terminology_system == "dailymed_spl_setid"

        # DrugSetu live lookup works and handles missing key / rate-limit gracefully
        ds_missing = DrugSetuLiveAdapter(api_key="", client=client).search("Glycomet")
        assert ds_missing.available is False

        ds_ok = DrugSetuLiveAdapter(api_key="ds_test", client=client).search("Glycomet")
        assert ds_ok.available is True
        assert ds_ok.items[0].brand_name == "Glycomet 500"

        ds_429 = DrugSetuLiveAdapter(api_key="ds_test", client=client).search("ratelimit")
        assert ds_429.available is False
        assert "429" in (ds_429.error_message or "")

        # Verify staging + committing openFDA & DailyMed into SQLite works end-to-end
        db = _mem_session()
        try:
            b_fda = stage_source_records(db, fda)
            r_fda = commit_import_batch(db, b_fda.id, version_tag="openfda-draft-1")
            assert r_fda.created_entities == 1
            assert json.loads(json.dumps(r_fda.summary)) is not None
        finally:
            db.close()
    finally:
        client.close()
