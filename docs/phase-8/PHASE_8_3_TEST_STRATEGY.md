# Phase 8.3 — Test Strategy

- **Unit & Adversarial Tests (`backend/tests/unit/test_phase8_extraction.py`):**
  1. Multi-medicine row association without instruction bleeding (Demo 1) + ambiguous date & unreadable frequency (Demo 2) + field-level bounding-box provenance (Demo 3).
  2. Two-column reading order + deskewed coordinate inverse mapping (`approximate=True`) + missing OCR confidence preserved as `None`.
  3. Conflicting strength values (`500 mg` vs `250 mg`), equidistant ambiguous instruction, and cross-page continuation uncertainty.
  4. Empty OCR page (zero fabricated rows), Unicode `NFKC` normalization, and duplicate block deduplication.
  5. Versioned persistence (`extraction_version` 1 and 2 non-destructive), no storage-path exposure, and patient-level isolation (`404`).
- **Regression & Static Checks:** Full `pytest -q backend\tests`, `mypy --config-file backend\pyproject.toml backend\app`, and `git status` check on `backend/app/h4/`.
