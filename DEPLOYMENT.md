# MediSentry Deployment & Rollback Guide (`DEPLOYMENT.md`)

## 1. Environments
- **Local Development:** SQLite (`medisentry.db`) or Supabase PostgreSQL, `APP_ENV=local`, `PRESCRIPTION_WORKER_ENABLED=false` (or `true` when running worker).
- **Testing / Staging:** Dedicated Supabase project + staging env vars, `APP_ENV=staging`, Alembic migrations applied before app boot.
- **Production (Controlled Pilot):** Supabase PostgreSQL with RLS enabled, private `patient-documents` bucket, strict `CORS_ORIGINS` and `ALLOWED_HOSTS`, `GROQ_ENABLED` optional.

## 2. Required Environment Variables
- **Backend (`backend/.env`):** `DATABASE_URL`, `MIGRATION_DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`, `SUPABASE_SECRET_KEY`, `CORS_ORIGINS`, `ALLOWED_HOSTS`, `RATE_LIMIT_ENABLED`, `PRESCRIPTION_WORKER_ENABLED`, `OCR_PROVIDER`, optional `GROQ_ENABLED`, `GROQ_API_KEY`, `GROQ_MODEL`, `DRUGSETU_API_KEY`.
- **Frontend (`frontend/.env.local`):** `NEXT_PUBLIC_API_BASE_URL`, `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY`.

## 3. Deployment Steps
1. Run database backup (`pg_dump` / Supabase snapshot).
2. Apply migrations: `cd backend && alembic upgrade head && alembic check`.
3. Start FastAPI backend: `uvicorn app.main:app --host 0.0.0.0 --port 8000`.
4. Start standalone prescription worker service: `cd backend && python -m app.prescriptions.worker_runner`.
5. Build & start Next.js frontend: `cd frontend && npm ci && npm run build && npm start`.
6. Run post-deployment smoke checks: `GET /health` (`200 OK`) and authenticated `GET /health/db` (`200 OK`).
   - *Note:* In-process rate limiting (`SlidingWindowRateLimiter`) is single-instance only; configure reverse-proxy / API gateway rate limits for multi-replica deployments.

## 4. Rollback Procedure
1. Revert application deployment to previous known-good Git tag/image.
2. Only run `alembic downgrade -1` if the migration was backward-compatible and no new clinical writes occurred; otherwise restore from the pre-deployment PostgreSQL snapshot / PITR.
