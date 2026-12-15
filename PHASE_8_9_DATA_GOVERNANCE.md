# Phase 8.9.2 & 8.9.5 — Data Governance & External Integrations (`PHASE_8_9_DATA_GOVERNANCE.md`)

## 1. Database Lifecycle, Backups & Migration Rollback (8.9.2)

- **Schema Management:** Managed exclusively via Alembic (`backend/migrations/versions/0001`–`0025`). Automatic `Base.metadata.create_all()` is disabled in production.
- **Backup & Restore:** Supabase PostgreSQL automated daily backups + Point-in-Time Recovery (PITR) for production; pre-migration logical `pg_dump` snapshot required before applying any schema upgrade.
- **Migration Rollback:**
  - Every Alembic revision includes `downgrade()`.
  - **Limitation:** Downgrading destructive/structural migrations after live clinical writes risks data loss; prefer forward-fix migrations or PITR restore over in-place downgrade on production.
- **Append-Only Clinical History:** `audit_events`, `alert_reviews`, and `prescription_review_events` are append-only with sequential `event_version` and `idempotency_key` deduplication.
- **Document Retention & Deletion:** Original uploaded documents reside in private bucket `patient-documents` with `sha256_hex` verification. Patient records use soft-archiving (`archived_at`) so clinical audit trails remain intact; hard deletion is restricted to legal/compliance workflows after retention windows.
- **Interrupted Job Recovery:** `reclaim_stale_processing_jobs` (`backend/app/prescriptions/worker.py`) recovers jobs stuck in `processing` beyond `prescription_worker_stale_seconds` back to `queued` (or `failed` dead-letter status after `DEFAULT_MAX_ATTEMPTS = 3`).

---

## 2. External Integrations & Reference Governance (8.9.5)

**Core Rule:** Deterministic medication safety checks and clinician review workflows **never** depend on live external API availability.

| Source | Owner & Docs | Auth & Cost | Rate Limits & Availability | Licensing & Coverage | Provenance & Fallback |
|---|---|---|---|---|---|
| **DrugSetu** (`drugsetu_live.py`) | DrugSetu (`api.drugsetu.in/v1`) | `X-API-Key` header; trial/paid tiers | Subject to plan quota; returns `available=False` if key missing or 401/403/429 | Commercial API terms; India-first brand/salt/manufacturer coverage | Live-only lookup (no bulk DB replication); falls back to local versioned catalogue |
| **openFDA** (`openfda.py`) | US FDA (`api.fda.gov/drug`) | Optional API key; free tier | 240 req/min without key, 120k/day with key | Public domain (CC0/US Gov); **US-only** NDC & labels (not Indian prescribing authority) | Staged via `ingestion/service.py` with source metadata & checksum; offline-safe |
| **DailyMed** (`dailymed.py`) | US NLM/NIH (`dailymed.nlm.nih.gov/dailymed/services/v2`) | Public REST API; free | Standard NLM fair-use rate limits | Public US Gov SPL metadata; **US-only** | Staged via `ingestion/service.py`; never overrides clinician-confirmed identity |
| **RxNorm** *(Evaluated Next)* | US NLM/NIH | Free public API / UMLS license for full downloads | 20 req/sec NLM API | UMLS Metathesaurus license; international generic ingredient normalization | Planned for terminology mapping (`terminology_mappings`) without live runtime dependency |
| **FHIR R4** *(Planned Later)* | HL7 International | SMART on FHIR / OAuth2 per EHR | EHR-dependent | CC0 / HL7 open spec; hospital interoperability | Planned `MedicationRequest` / `Patient` / `DocumentReference` export/import |
| **Groq** (`groq_client.py`, `prescription_explainer.py`) | Groq Cloud | `GROQ_API_KEY`; usage-based | Provider RPM/TPM limits; 8s timeout | Commercial API; zero PII sent (`PrescriptionEvidencePack` de-identified) | Optional plain-language explainer; deterministic template fallback on any error/validation failure |
