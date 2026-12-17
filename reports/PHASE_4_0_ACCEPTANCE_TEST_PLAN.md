# MediSentry Phase 4.0.7 — Administrator Overview Acceptance Test Plan

## Backend Acceptance Tests (Phase 4.1)

1. **Authorized Organization Overview (`GET /organization/overview`)**:
   - Organization administrator (`organization.manage` + `membership.read` + `audit.read` + `alert.read`) receives `200` with exact DB-aggregated counts scoped strictly to their `X-Organization-ID`.
2. **Missing Overview Permission**:
   - Clinician (without `organization.manage` or `membership.read`), Pharmacist (without `organization.manage` or `membership.read`), and Patient receive `403 Forbidden`.
3. **Membership Count Accuracy**:
   - Active vs. suspended memberships are counted accurately; revoked memberships are excluded from `active`; duplicate role rows for the same `user_id` count as one distinct member.
4. **Access-Request Count Accuracy**:
   - Pending, approved, and rejected `organization_access_requests` are counted accurately per organization.
5. **Escalation & Safety Workload Accuracy**:
   - `active_escalations` counts only `open` and `acknowledged` escalations (excluding `responded` and `closed`).
   - `open_safety_findings` counts only `open`, `under_investigation`, and `escalated` alerts scoped to the organization's non-archived patients.
6. **Empty Organization**:
   - Newly created empty organization returns `0` for all authorized counts without errors or fabricated records.
7. **Cross-Organization Isolation**:
   - Organization A administrator requesting `GET /organization/overview` with Organization B's `X-Organization-ID` receives `403 Forbidden`.
   - Organization B records never appear in Organization A's counts or `recent_activity`.
8. **Privacy / No PHI Leakage**:
   - Summary response contains aggregate counts and non-PHI audit metadata only; no patient names, medication names, or diagnoses are exposed in `GET /organization/overview`.

## Frontend Acceptance Tests (Phase 4.1)

1. Initial loading skeletons render cleanly without layout shift.
2. Live organization header, membership counts, access-request overview, operational & safety workload, and recent activity render from `GET /organization/overview`.
3. Empty organization shows explicit empty states (e.g., "No pending access requests").
4. Endpoint failure shows `<ErrorPanel>` with retry and `"—"` for unavailable counts — never fabricated `0` values.
5. Manual refresh and mutation invalidation (approve/reject access request, suspend/activate member, role change) update overview counts without full page reload.
6. Organization switch clears/scopes query keys so Organization A data never flashes under Organization B.
7. Users without `organization.manage` / `membership.read` see an explicit access-denied message and trigger zero unauthorized overview requests.
