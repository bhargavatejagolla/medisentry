# Phase 8.7 — AI-Assisted Explanation Architecture

- **Orchestrator (`backend/app/intelligence/prescription_explainer.py`):** Builds a minimized, de-identified `PrescriptionEvidencePack`, retrieves approved local reference passages (`reference_retriever.py`), calls Groq only when `GROQ_ENABLED=true`, validates output via `safety_validator.py`, and falls back to deterministic templates (`fallbacks.py`) on any failure or disabled state.
- **Deterministic Engine Isolation:** `backend/app/engine/` and `backend/app/h4/` never import or depend on Groq.
