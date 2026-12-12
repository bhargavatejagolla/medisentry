# Phase 1 Release Checklist & Verification (1.10 + 1.11)

## Responsive & Accessibility (1.10)
- **Viewports**: Mobile (`320–390px`), Tablet (`768px`), Desktop (`1440px`), Wide (`1920px`, `max-w-[1600px]` container).
- **Skip Link**: `Skip to main content` focusing `#main-content`.
- **Mobile Drawer**: `role="dialog"`, `aria-modal="true"`, Escape-to-close, background body scroll lock.
- **Tables**: Horizontal scroll containment (`overflow-x-auto`) and screen-reader action labels.

## Integration & Release Verification (1.11)
- **Backend**: `pytest -q` + `mypy app`
- **Frontend**: `npm run typecheck`, `npm run build`, and Playwright E2E (`frontend/e2e/workspace.spec.ts`)
- **API Coverage**: `GET /dashboard/summary`, `GET/POST /patients`, `GET /patients/{id}`, `POST /assessments/patients/{id}`, `GET /assessments/patients/{id}/history`, `GET /assessments/{id}`, `POST /alerts/{id}/review`.
