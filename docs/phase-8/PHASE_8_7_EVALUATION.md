# Phase 8.7 — Adversarial AI Evaluation

- `backend/tests/unit/test_phase8_ai_explanation.py` (`10` test cases) verifies: grounded Groq explanations, PII exclusion, disabled fallback, timeout fallback, malformed JSON, empty output, invented dosage (`999 mg`), prohibited safety claims, nonexistent `finding_id`, cross-patient `evidence_id`, dropped uncertainties, and prompt injection.
