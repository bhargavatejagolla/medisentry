"""CLI for one-time / chunked ingestion of local Indian CSV datasets into Supabase PostgreSQL."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.db.session import SessionLocal
from app.medications.ingestion import (
    commit_import_batch,
    ingest_supplementary_248k,
    stage_source_records,
)
from app.medications.ingestion.adapters import AZIndiaCSVAdapter, Medicine248KCSVAdapter


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest MediSentry reference CSV datasets into PostgreSQL.")
    parser.add_argument("--source", choices=["az", "248k"], required=True)
    parser.add_argument("--csv-path", type=Path, required=True)
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--limit", type=int, default=5000)
    parser.add_argument("--version-tag", type=str, default=None)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    db = SessionLocal()
    try:
        if args.source == "az":
            fetched = AZIndiaCSVAdapter(args.csv_path, offset=args.offset).fetch_records(limit=args.limit)
            batch = stage_source_records(db, fetched)
            report = commit_import_batch(
                db, batch.id, dry_run=args.dry_run, version_tag=args.version_tag
            )
            db.commit()
            print(
                f"A-Z CSV batch={report.batch_id} status={report.status} "
                f"created={report.created_entities} updated={report.updated_entities} "
                f"skipped={report.skipped_entities} conflicts={report.conflict_rows} rejected={report.rejected_rows}"
            )
        else:
            fetched_248k = Medicine248KCSVAdapter(args.csv_path, offset=args.offset).fetch_records(limit=args.limit)
            if args.dry_run:
                print(f"248K CSV dry-run parsed {len(fetched_248k.records)} records from {args.csv_path}")
                return
            rep = ingest_supplementary_248k(db, fetched_248k)
            db.commit()
            print(
                f"248K CSV total={rep.total_records} created={rep.created} updated={rep.updated} "
                f"matched={rep.matched} ambiguous={rep.ambiguous} unmatched={rep.unmatched}"
            )
    finally:
        db.close()


if __name__ == "__main__":
    main()
