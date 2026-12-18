"""Build a strictly compliant HC-04 submission ZIP (dist/QuantumQuotients_H4.zip).

Root layout inside the ZIP matches the official HC-04 brief:
  README.md
  .gitignore
  submission/
    H4_predictions.csv
    H4_resolution.csv
  FULL_CODE/
    (all application, ML, test, migration, and documentation files, excluding
     competition dataset/, virtualenvs, node_modules, .next, caches, *.db, .env*)
"""
from __future__ import annotations

from pathlib import Path
import zipfile

ROOT_DIR = Path(__file__).resolve().parents[2]
OUT_ZIP = ROOT_DIR / "dist" / "QuantumQuotients_H4.zip"

EXCLUDE_DIRS = {
    ".git",
    ".venv",
    "node_modules",
    ".next",
    "__pycache__",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    "dist",
    "build",
    "dataset",
    "testing_appp",
    "test-results",
    "playwright-report",
    "pgdata",
    "ashemag-human-atlas-1c38bf3",
}

EXCLUDE_FILES = {
    ".env",
    ".env.local",
    "medisentry.db",
    "tsconfig.tsbuildinfo",
}

EXCLUDE_SUFFIXES = (".pyc", ".pyo", ".db", ".sqlite", ".sqlite3", ".zip", ".tsbuildinfo")


def _should_skip(rel_parts: tuple[str, ...], name: str) -> bool:
    if any(p in EXCLUDE_DIRS for p in rel_parts):
        return True
    if name in EXCLUDE_FILES or name.endswith(EXCLUDE_SUFFIXES):
        return True
    if name.startswith(".env.") and name not in (".env.example", ".env.local.example"):
        return True
    if any(p.endswith(".egg-info") for p in rel_parts):
        return True
    return False


def main() -> None:
    OUT_ZIP.parent.mkdir(parents=True, exist_ok=True)
    if OUT_ZIP.exists():
        OUT_ZIP.unlink()

    root_files = ("README.md", ".gitignore")
    sub_files = ("submission/H4_predictions.csv", "submission/H4_resolution.csv")

    count = 0
    with zipfile.ZipFile(OUT_ZIP, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for rf in root_files:
            src = ROOT_DIR / rf
            if src.exists():
                zf.write(src, rf)
                count += 1

        for sf in sub_files:
            src = ROOT_DIR / sf
            if not src.exists():
                raise FileNotFoundError(f"Missing required submission file: {src}")
            zf.write(src, sf)
            count += 1

        for path in ROOT_DIR.rglob("*"):
            if not path.is_file():
                continue
            rel = path.relative_to(ROOT_DIR)
            parts = rel.parts
            if len(parts) == 1 and parts[0] in root_files:
                continue
            if parts[0] == "submission":
                continue
            if _should_skip(parts, path.name):
                continue
            arcname = (Path("FULL_CODE") / rel).as_posix()
            zf.write(path, arcname)
            count += 1

    import json
    with zipfile.ZipFile(OUT_ZIP, "r") as zf:
        names = set(zf.namelist())
        atlas_arc = "FULL_CODE/frontend/public/models/atlas.json"
        assert atlas_arc in names, f"Missing {atlas_arc} in ZIP"
        assert "FULL_CODE/frontend/public/models/ATTRIBUTION.md" in names, "Missing ATTRIBUTION.md in ZIP"
        assert "FULL_CODE/frontend/public/models/LICENSE-ashemag-human-atlas.txt" in names, "Missing atlas LICENSE in ZIP"
        atlas_data = json.loads(zf.read(atlas_arc).decode("utf-8"))
        target_systems = {"integumentary", "respiratory", "cardiac", "urinary"}
        needed_chunks = sorted({p["chunk"] for p in atlas_data["parts"] if p["system"] in target_systems})
        for chunk_idx in needed_chunks:
            chunk_arc = f"FULL_CODE/frontend/public/models/body-{chunk_idx}.bin.gz"
            assert chunk_arc in names, f"Missing required anatomical chunk {chunk_arc} in ZIP"
        print(f"Verified all {len(needed_chunks)} required anatomical chunks {needed_chunks} + license files in ZIP!")

    size_mb = OUT_ZIP.stat().st_size / (1024 * 1024)
    print(f"Created compliant submission ZIP: {OUT_ZIP} ({count} files, {size_mb:.2f} MB)")


if __name__ == "__main__":
    main()
