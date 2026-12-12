# Phase 2.5 — Supabase Authentication

**Status:** Implementation added; local verification completed for the authentication core. Live Supabase signup/login and end-to-end browser verification still require the project's publishable key and dashboard configuration.

## Architecture

```text
Browser (Next.js)
  ├─ Supabase Auth: email/password signup and sign-in
  ├─ @supabase/ssr cookie storage (PKCE)
  ├─ proxy.ts: verifies claims and refreshes near-expiry sessions
  ├─ AuthProvider: exposes current user/session and sign-out
  └─ API client: sends Authorization: Bearer <access_token>
                   │
                   ▼
FastAPI
  ├─ Public: GET /health
  ├─ Protected: all /api routes, including GET /auth/me
  ├─ JWT verification: Supabase JWKS for asymmetric keys
  ├─ Legacy HS256: Supabase Auth /user verification (no JWT secret stored)
  └─ /auth/me: provisions profiles row using verified Supabase user UUID
                   │
                   ▼
PostgreSQL / Supabase
  ├─ auth.users and auth.sessions owned by Supabase Auth
  └─ public.profiles owned by MediSentry application schema
```

## Implemented

- Email/password signup and sign-in using Supabase Auth.
- Email confirmation callback at `/auth/callback` (when confirmation is enabled).
- Browser session persistence with `@supabase/ssr` and PKCE.
- Next.js `proxy.ts` validates claims for page access and lets Supabase refresh expiring cookie sessions.
- Sign-out of the current session.
- Authenticated API requests attach the current access token.
- On a 401, the API client attempts one refresh and retries the request once.
- FastAPI protects all clinical API routes; only basic `/health` liveness remains public.
- JWT validation checks signature, permitted algorithm, issuer, audience, expiry, issued-at, subject UUID and `role=authenticated`.
- Asymmetric ES256/RS256/EdDSA tokens are validated locally against the Supabase JWKS endpoint with a bounded cache.
- Legacy HS256 tokens are checked against Supabase Auth `/auth/v1/user`; the backend does not store the legacy JWT signing secret.
- `GET /auth/me` creates/updates the app-side `profiles` record using the verified `auth.users.id` UUID.
- Invalid, expired, malformed, unsupported-algorithm and wrong-audience tokens fail closed with HTTP 401.
- Missing server auth configuration returns HTTP 503 rather than silently allowing requests.

## Supabase dashboard setup

Use the existing development project:

- Project ref: `mrjbkphuctfkcwudvqsq`
- Project URL: `https://mrjbkphuctfkcwudvqsq.supabase.co`

1. In **Authentication → Providers → Email**, ensure Email is enabled.
2. Decide whether to require email confirmation. For a realistic workflow, leave confirmation enabled and verify the callback below.
3. In **Authentication → URL Configuration**, set the local Site URL to `http://localhost:3000`.
4. Add `http://localhost:3000/auth/callback` to allowed redirect URLs. Add the exact production callback URL before production deployment.
5. In **Project Settings → API Keys**, copy the publishable key (or legacy anon key) into the local environment. Do not use a secret/service-role key in the browser or this auth configuration.
6. Prefer an asymmetric signing key (ES256) for new JWT signing. The backend supports legacy HS256 by asking Supabase Auth to validate each token.

## Local environment

Create `frontend/.env.local` from `frontend/.env.example`:

```dotenv
NEXT_PUBLIC_API_URL=http://localhost:8000
NEXT_PUBLIC_SUPABASE_URL=https://mrjbkphuctfkcwudvqsq.supabase.co
NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=YOUR_PUBLISHABLE_KEY
```

Create `backend/.env` from `backend/.env.example`:

```dotenv
APP_ENV=local
DATABASE_URL=YOUR_EXISTING_DATABASE_URL
SUPABASE_URL=https://mrjbkphuctfkcwudvqsq.supabase.co
SUPABASE_PUBLISHABLE_KEY=YOUR_PUBLISHABLE_KEY
AUTH_AUDIENCE=authenticated
AUTH_ISSUER=
AUTH_JWKS_CACHE_SECONDS=600
```

Keep `.env`, `.env.local`, access tokens, refresh tokens, and all secret keys out of Git. `SUPABASE_PUBLISHABLE_KEY` is intentionally the public/publishable key, not a secret/service-role key.

## Run locally

From `frontend/`:

```powershell
npm install
npm run dev
```

From `backend/` in another terminal:

```powershell
uv sync --all-groups
uv run uvicorn app.main:app --reload
```

Open `http://localhost:3000/login`, create an account, complete email confirmation if enabled, then sign in. Confirm that `GET /auth/me` succeeds and a matching row appears in `public.profiles`. A request to `/patients` without a bearer token must return 401; with a valid user access token it should return the API response.

## Verification performed in this build environment

- `python -m compileall -q backend/app/auth backend/app/main.py` — passed.
- `python -m pytest -q tests/unit/test_auth.py tests/unit/test_db_models.py tests/migrations/test_alembic_migrations.py` — **10 passed**.
- Auth tests cover a valid asymmetric JWT, expired JWT rejection and wrong-audience rejection.
- Full backend suite attempted but collection is blocked by the environment missing `jellyfish` (already declared in `backend/pyproject.toml`). No claim is made that the full suite passed.
- Browser build/typecheck and live Supabase signup/login were not run because npm dependency installation/network access and project credentials were unavailable in this environment.
- No live Supabase database schema or Auth settings were changed by this implementation.

## Security boundary and remaining work

Authentication proves **who** the caller is. It does not yet decide **which patient** they may access. The current API's data queries remain global after login until the planned organization membership, RBAC, patient assignment and RLS phases are completed. Do not deploy this build with real patient information or treat login as patient-level authorization.

Next work should implement organization membership and roles, enforce patient-level authorization in every service/query, add RLS policies and test the actual database role. Also add operational controls such as rate limiting, account recovery, MFA policy, security event monitoring and production HTTPS/domain configuration before any real clinical deployment.

## Official references

- Supabase Auth: https://supabase.com/docs/guides/auth
- JWT signing keys and JWKS: https://supabase.com/docs/guides/auth/signing-keys
- JWT verification: https://supabase.com/docs/guides/auth/jwts
- Next.js SSR client: https://supabase.com/docs/guides/auth/server-side/creating-a-client
- Supabase sessions and refresh: https://supabase.com/docs/guides/auth/sessions
