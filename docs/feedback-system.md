# Application Feedback System (Phase 1.9)

## Components & Boundaries
- **Normalized API Errors** (`frontend/lib/api.ts`): `ApiError` distinguishes `404` Not Found, `401/403` Unauthorized, network/backend-unavailable, and FastAPI validation details.
- **Global Toasts** (`frontend/components/feedback/toast-provider.tsx`): Glassmorphic `success`, `error`, and `info` toasts with auto-dismiss, manual close, and `aria-live="polite"`.
- **Shared Skeletons & Error Panels** (`page-skeleton.tsx`, `error-panel.tsx`): Replaced plain loading text across Dashboard, Patients, Patient Detail, and Assessment pages with skeletons and retryable error panels.
- **Accessible Alert Dismissal** (`frontend/components/alert-card.tsx`): Replaced `window.prompt()` with a Radix `Dialog` requiring a clinical rationale.
- **App Router Boundaries**: `app/loading.tsx`, `app/error.tsx`, and `app/not-found.tsx`.
