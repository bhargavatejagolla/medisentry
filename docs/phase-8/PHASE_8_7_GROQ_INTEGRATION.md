# Phase 8.7 — Groq Integration

- Reuses `GROQ_MODEL` (`llama-3.3-70b-versatile` configurable) and `GROQ_TIMEOUT=8` from `backend/app/intelligence/groq_client.py`.
- `GROQ_ENABLED=false` remains the default; `POST /patients/{patient_id}/prescription-jobs/{job_id}/ai-explanation` works seamlessly in both disabled (`deterministic_fallback`) and enabled (`groq_ai`) modes.
