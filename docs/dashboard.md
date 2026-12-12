# MediSentry Clinical Command Centre (Phase 1.8)

## Backend Endpoint
- `GET /dashboard/summary` ([dashboard.py](file:///c:/Users/bharg/OneDrive/Documents/ztest/medisentry/backend/app/api/dashboard.py), [dashboard_service.py](file:///c:/Users/bharg/OneDrive/Documents/ztest/medisentry/backend/app/services/dashboard_service.py))
- Computes real counts, 7-day daily assessment activity (zero-activity days included), open alert severity distribution (excluding `acknowledged` and `dismissed`), open alert review queue, unresolved/ambiguous medication identity queue, and recent patient records.

## Frontend Integration
- Validated via `DashboardSummarySchema` in `frontend/lib/schemas.ts` and `queryKeys.dashboard.summary` in `frontend/lib/query/keys.ts`.
- Renders loading skeletons, error + retry state, empty-database onboarding (`SampleLoader`), and the full command centre in `frontend/app/page.tsx`.
