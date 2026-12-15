# MediSentry Security Policy (`SECURITY.md`)

1. **Authentication & Authorization:** Supabase Auth JWTs verified via JWKS (`auth/dependencies.py`), database-backed RBAC (`15` permissions across `4` roles), and explicit `patient_access` checks (`read` / `write` / `manage`).
2. **Database Isolation:** PostgreSQL Row Level Security (RLS) bound per-request via `bind_rls_context`.
3. **Private Storage:** Prescription files are stored in a private Supabase bucket (`patient-documents`) accessed only via short-lived signed URLs (`storage_signed_url_seconds`, max 300s) after `document.read` + `patient_access` verification.
4. **Upload Hardening:** Enforces 10 MB max upload size, magic-byte validation (`%PDF-`, JPEG, PNG), extension/MIME match, and 1–20 page PDF structure validation.
5. **Transport & API Hardening:** `TrustedHostMiddleware` (`ALLOWED_HOSTS`), strict `CORS_ORIGINS`, sliding-window rate limiting (`429 Retry-After`) on upload/auth/resolution/AI routes, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, and sanitized `500` error responses.
   - *Limitation:* `SlidingWindowRateLimiter` is process-local (in-memory, single-instance demonstration only). Multi-replica production deployments must enforce shared rate limits at the API gateway / reverse proxy (or an approved shared store).
6. **Secrets:** Never commit `.env`, `.env.local`, or API keys to Git.
