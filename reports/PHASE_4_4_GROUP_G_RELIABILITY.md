# Phase 4.4 Group G — Reliability & Frontend Integration Audit

**Scope**: Frontend API transport (`frontend/lib/api.ts`), navigation (`frontend/lib/navigation.ts`), workspace shell (`frontend/components/layout/app-shell.tsx`), and all 4 portal pages.

## Verified Reliability Controls

1. **No Mock Data or Silent Failures**: All four portals (`/settings`, `/clinical`, `/pharmacy`, `/portal`) consume Zod-validated backend APIs (`apiRequest`, `organizationApi`, `permissionIntelligenceApi`, `pharmacyApi`, `api`) and render `<ErrorPanel>` with retry on `ApiError`.
2. **Query Cache Invalidation & Organization Switching**:
   - `AppShell` (`app-shell.tsx:260`) keys main content by `key={activeOrganizationId ?? "no-org"}` to prevent stale cross-org state.
   - All TanStack Query keys include `activeOrganization?.id ?? "none"` (`clinical-patients`, `clinical-workqueue`, `pharmacy-summary`, `organization-overview`, `role-catalogue-inspector`, `role-permissions-detail`).
   - Mutations in `/settings` and `/clinical` explicitly invalidate affected query keys.
3. **Permission-Driven Navigation**: `frontend/lib/navigation.ts` hides unauthorized portal routes in the sidebar while backend `require_permission` / `require_any_permission` + `bind_rls_context` enforce authorization on every API call.
4. **Known UI Limitation**: `/portal` (`frontend/app/portal/page.tsx:161-168`) automatically loads `myLinks[0]` when a patient account has verified links; multi-patient caregiver switching UI is not yet exposed in `/portal`.
