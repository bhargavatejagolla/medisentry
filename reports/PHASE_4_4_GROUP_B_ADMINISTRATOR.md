# Phase 4.4 Group B — Administrator Portal Integration Audit

**Scope**: `/settings` (`frontend/app/settings/page.tsx`, `frontend/components/settings/permission-inspector.tsx`) + `organization.py`, `roles.py`, `audit.py`.

## Verified Capabilities

1. **Organization-Scoped Operational Overview**: `GET /organization/overview` returns live DB counts (`memberships` by distinct `user_id`, `access_requests`, non-PHI `operations` workload, and non-PHI `recent_activity` audit events) with `null` -> `"—"` when permissions are absent.
2. **Staff Membership & Role Management**: `POST /roles/members`, `POST /roles/members/{user_id}`, `PATCH /roles/members/{user_id}/status`, and `DELETE /roles/members/{user_id}/{role_key}` bind RLS context, block self-suspension (`400`), block reactivating `revoked` memberships (`404`), and persist `AuditEventRow` records.
3. **Directory Privacy**: `GET /roles/directory` is organization-scoped (`EXISTS` on active/suspended memberships, pending requests, verified patient links) and verified under live PostgreSQL `NOBYPASSRLS`.
4. **Access-Request Lifecycle**: Approve/reject actions persist `review_note`, create `OperationalNotificationRow` + `AuditEventRow`, and return `409` on duplicate decisions.
5. **Least-Privilege & Permission Inspector**: Under `0037` policy, `organization_administrator` retains 6 administrative permissions, cannot access `/patients` or `/workqueue` (`403`), and inspects live PostgreSQL role grants via `<PermissionInspector />`.
