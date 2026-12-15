# Phase 9.0 — Data Governance & Safety Boundaries (`PHASE_9_0_DATA_GOVERNANCE.md`)

## 1. Source Licensing & Training Permissions

| Source | Owner | Jurisdiction | Permitted Runtime Use | Permitted ML Training | Restrictions |
|---|---|---|---|---|---|
| **Governed Synthetic / Curated Test Catalogue** | MediSentry Internal | India / Global | Yes | Yes | Synthetic/curated non-PHI only; must not claim clinical validation |
| **A–Z India CSV / 248K Dataset** *(via `az_india_csv.py`, `medicine_248k_csv.py`)* | Kaggle / Public Contributors (CC BY-SA 4.0 listed) | India | Staged catalogue lookup | Requires licence & attribution check (`CC BY-SA 4.0` share-alike) | Must validate composition & clean duplicates before catalogue publication |
| **DrugSetu** (`drugsetu_live.py`) | DrugSetu | India | Live-only lookup (`X-API-Key`) | **No bulk replication or model training** without explicit commercial licence | Never replicate full API into PostgreSQL |
| **openFDA / DailyMed** (`openfda.py`, `dailymed.py`) | US FDA / NLM | US | Staged US reference enrichment | Public domain (US Gov) | US-only; never overrides Indian prescribing guidance |
| **HC-04 Competition Data** (`dataset/new/H4_Medication_Safety_Checker/`) | ZENITH '26 | Competition | **HC-04 pipeline only** | **PROHIBITED** | Zero contamination with Phase 9 |

---

## 2. Non-Negotiable ML & Clinical Safety Invariants

1. **Deterministic Safety Authority:** ML models and Knowledge Graph edges **never** independently declare a medication safe/unsafe or override `backend/app/engine/safety.py`.
2. **Hard Contradiction Guard:** High model scores or calibrated probabilities **never** override hard contradictions in active ingredients, strength, dosage form, route, or release characteristics.
3. **No Silent Mutation:** Neither entity extraction, ML ranking, graph queries, nor burden indicators may mutate `patient_medications` without explicit clinician verification.
4. **Missing Information Remains Missing:** Unknown route, strength, or renal function is never inferred as normal or safe.
5. **No Unreviewed Online Learning:** Production clinician review events (`prescription_review_events`) never trigger automatic online training; they must pass eligibility filtering, de-identification, and offline approval.
6. **Evidence-Bearing Graph Edges:** A graph path alone (e.g., sharing a therapeutic class) is never presented as proof of a drug interaction.
