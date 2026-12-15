# MediSentry Data Governance & Privacy Policy (`DATA_GOVERNANCE.md`)

1. **Multi-Tenant & Patient Isolation:** Every clinical record is scoped to `organization_id` and enforced by both FastAPI RBAC (`require_permission`, `require_patient_access`) and PostgreSQL Row Level Security (`bind_rls_context`).
2. **De-Identification for AI Requests:** `build_prescription_evidence_pack` excludes patient names, identifiers, phone numbers, addresses, raw images, and raw unredacted OCR text before any Groq request.
3. **Privacy-Safe Logging:** `SecurityAndObservabilityMiddleware` logs only `request_id`, `method`, `path`, `status_code`, and `latency_ms`. Worker errors are sanitized (`error_message_sanitized`) and never include patient names or raw clinical text.
4. **Original Document Preservation:** Uploaded files are stored in Supabase private bucket `patient-documents` with `sha256_hex` verified prior to OCR.
5. **Append-Only Audit Trails:** `audit_events`, `alert_reviews`, and `prescription_review_events` cannot be silently overwritten; corrections append new events with `event_version` optimistic locking.
