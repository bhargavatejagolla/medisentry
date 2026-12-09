# MediSentry Architecture

**Version:** v2.1 (locked)
**Event:** ZENITH '26 · HC-04 · Quantum Quotients

## Core principle
`backend/app/engine/` is pure Python. No FastAPI, no DB, no Supabase, no Groq imports.
It runs identically in a notebook, a unit test, the API, and CI.

## Layers
- **engine/** — resolver, reconciler, safety, prioritizer, explainer, risk_diff
- **intelligence/** — Groq client, OCR (P1) — *Groq lives only here*
- **services/** — orchestration
- **api/** — thin routes
- **db/** — models, migrations
- **domain/** — Pydantic contracts, enums, reference loader

## Reference versioning
Every alert carries `reference_version`. Old alerts remain explainable after rule updates.

## Groq boundary
Groq formats alerts (validated against input) and extracts OCR text (human-confirmed).
Groq never resolves medications, never determines severity, never decides anything clinical.
