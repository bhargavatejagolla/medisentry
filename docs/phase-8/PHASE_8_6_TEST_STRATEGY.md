# Phase 8.6 — Test Strategy

- `backend/tests/integration/test_phase8_review.py` verifies Demonstrations 1–4 (source-linked correction, candidate selection/foreign-ID rejection, unreadable field, premature-approval blocking & full auditable verification), optimistic concurrency `409`, idempotent retries, zero `PatientMedicationRow` mutation, and patient isolation (`404`).
- Release gate checks: `pytest -q backend\tests`, `mypy`, `npm run typecheck`, `npm run build`, and live Supabase `alembic upgrade head`.
