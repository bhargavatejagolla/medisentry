# MediSentry Phase 4.0 — Administrator Workspace Architecture, Endpoint, RBAC & Database Audit

Baseline commit audited: `49342ae` (with Phase 3.1 escalation selector fix).

## 1. Architecture Inventory (4.0.1)

| Feature | Frontend | API | Backend Service | Database | Status |
| --- | --- | --- | --- | --- | --- |
| Organization overview | Missing (not in `/settings`) | Missing (`GET /organization/overview` needed) | Missing | `organizations`, `organization_memberships`, `organization_access_requests`, `clinical_escalations`, `alerts`, `audit_events` | **Not implemented** (target for Phase 4.1) |
| Membership management | [settings/page.tsx](file:///c:/Users/bharg/OneDrive/Documents/ztest/medisentry/frontend/app/settings/page.tsx) | `GET /roles/members`, `POST /roles/members`, `PATCH /roles/members/{id}/status` | [role_service.py](file:///c:/Users/bharg/OneDrive/Documents/ztest/medisentry/backend/app/authorization/role_service.py) | `organization_memberships`, `profiles`, `roles` | **Implemented (needs hardening in 4.2)** |
| Role management | [settings/page.tsx](file:///c:/Users/bharg/OneDrive/Documents/ztest/medisentry/frontend/app/settings/page.tsx) | `GET /roles/catalogue`, `POST /roles/members/{id}`, `DELETE /roles/members/{id}/{role}` | [role_service.py](file:///c:/Users/bharg/OneDrive/Documents/ztest/medisentry/backend/app/authorization/role_service.py) | `roles`, `permissions`, `role_permissions`, `organization_memberships` | **Implemented (UI filters to clinician/pharmacist)** |
| Access requests & patient linking | [settings/page.tsx](file:///c:/Users/bharg/OneDrive/Documents/ztest/medisentry/frontend/app/settings/page.tsx) | `GET /roles/access-requests`, `POST /roles/access-requests/{id}/approve`, `POST /roles/access-requests/{id}/reject` | [roles.py](file:///c:/Users/bharg/OneDrive/Documents/ztest/medisentry/backend/app/api/roles.py), [role_service.py](file:///c:/Users/bharg/OneDrive/Documents/ztest/medisentry/backend/app/authorization/role_service.py) | `organization_access_requests`, `patient_user_links`, `patients`, `operational_notifications` | **Implemented** |
| Invitations | None (uses direct email onboarding + access requests) | None | None | None | **Not present** (onboarding uses `/roles/members` + `/portal/access-requests`) |
| Audit history | Missing from `/settings` | `GET /audit/events` in [audit.py](file:///c:/Users/bharg/OneDrive/Documents/ztest/medisentry/backend/app/api/audit.py) | Direct query in `audit.py` | `audit_events` | **Backend read exists (lacks RLS bind & filters); UI missing** |
| Operational notifications | [notification-center.tsx](file:///c:/Users/bharg/OneDrive/Documents/ztest/medisentry/frontend/components/layout/notification-center.tsx) | `GET /roles/notifications`, `PATCH /roles/notifications/{id}/read`, `POST /roles/notifications/read-all` | Direct queries in [roles.py](file:///c:/Users/bharg/OneDrive/Documents/ztest/medisentry/backend/app/api/roles.py) | `operational_notifications` | **Implemented** |

---

## 2. Administrative Endpoint Register (4.0.2)

| Method & Path | Required Permission | Org Scoping | DB Tables Accessed | Audit Event |
| --- | --- | --- | --- | --- |
| `GET /roles/catalogue` | `membership.read` | Global assignable role keys | `roles` | None |
| `GET /roles/directory` | `membership.role.assign` | **Gap:** scans all `profiles`; joins memberships/links by `context.organization_id` | `profiles`, `organization_memberships`, `roles`, `patient_user_links` | None |
| `GET /roles/members` | `membership.read` | `OrganizationMembershipRow.organization_id == context.organization_id` | `profiles`, `organization_memberships`, `roles` | None |
| `POST /roles/members` | `membership.role.assign` | `context.organization_id` | `profiles`, `roles`, `organization_memberships`, `audit_events` | `permission_change` |
| `POST /roles/members/{user_id}` | `membership.role.assign` | `context.organization_id` | `organization_memberships`, `roles`, `audit_events` | `permission_change` |
| `PATCH /roles/members/{user_id}/status` | `membership.role.assign` | `context.organization_id` | `organization_memberships`, `audit_events` | `membership_status_change` |
| `DELETE /roles/members/{user_id}/{role_key}` | `membership.role.assign` | `context.organization_id` | `organization_memberships`, `roles`, `audit_events` | `permission_change` |
| `GET /roles/access-requests` | `membership.role.assign` | `OrganizationAccessRequestRow.organization_id == context.organization_id` + `bind_rls_context` | `organization_access_requests`, `profiles` | None |
| `POST /roles/access-requests/{id}/approve` | `membership.role.assign` | `context.organization_id` + `bind_rls_context` | `organization_access_requests`, `organization_memberships`, `patients`, `patient_user_links`, `operational_notifications` | `permission_change` (for staff) |
| `POST /roles/access-requests/{id}/reject` | `membership.role.assign` | `context.organization_id` + `bind_rls_context` | `organization_access_requests`, `operational_notifications` | None (**Gap**) |
| `GET /audit/events` | `audit.read` | `AuditEventRow.organization_id == context.organization_id` (**Gap:** missing `bind_rls_context`) | `audit_events` | None |

---

## 3. Role-Permission Matrix (4.0.3)

Derived strictly from [catalogue.py](file:///c:/Users/bharg/OneDrive/Documents/ztest/medisentry/backend/app/authorization/catalogue.py), [0028_granular_hospital_roles.py](file:///c:/Users/bharg/OneDrive/Documents/ztest/medisentry/backend/migrations/versions/0028_granular_hospital_roles.py), and [auth.py](file:///c:/Users/bharg/OneDrive/Documents/ztest/medisentry/backend/app/api/auth.py):

| Operation | Platform Admin | Organization Admin | Clinician | Pharmacist | Patient (Link-Only) |
| --- | --- | --- | --- | --- | --- |
| View organization overview (`organization.manage` / `dashboard.read`) | Yes | Yes | `dashboard.read` only (no `organization.manage`) | `dashboard.read` only (no `organization.manage`) | No (`403`) |
| View memberships (`membership.read`) | Yes | Yes | No (`403`) | No (`403`) | No (`403`) |
| Change member roles (`membership.role.assign`) | Yes | Yes (cannot grant admin) | No (`403`) | No (`403`) | No (`403`) |
| Approve access requests (`membership.role.assign`) | Yes | Yes | No (`403`) | No (`403`) | No (`403`) |
| View organization audit (`audit.read`) | Yes | Yes | No (`403`) | Yes | No (`403`) |
| Execute clinical assessment (`assessment.run`) | Yes | Yes | Yes | No (`403`) | No (`403`) |
| Platform management (`platform.manage`) | Yes | **No (`403`)** | No (`403`) | No (`403`) | No (`403`) |

---

## 4. Database, RLS & Workflow Findings (4.0.4 & 4.0.5)

- **RLS Enforcement**:
  - `organization_access_requests`, `operational_notifications`, `clinical_escalations`, `patients`, `alerts`, `audit_events` have PostgreSQL RLS policies.
  - **Gap 1**: `GET /audit/events` does not call `bind_rls_context(db, context, "audit.read")`.
  - **Gap 2**: `GET /roles/directory` queries `ProfileRow` globally across all registered users instead of restricting to users with a membership, pending/historical access request, or patient link in `context.organization_id`.
  - **Gap 3**: `reject_org_access_request` writes an `OperationalNotificationRow` but does not emit an `AuditEventRow`.
  - **Gap 4**: `GET /organization/overview` does not exist yet to aggregate organization identity, membership counts, access-request counts, operational/safety workload, and recent audit activity without exposing patient PHI.

---

## 5. Phase 4.1 API Contract (4.0.6)

`GET /organization/overview` (router prefix `/organization` or `/roles` — dedicated `/organization/overview` protected by `require_any_permission("organization.manage", "membership.read")`):

```json
{
  "organization": {
    "id": "uuid",
    "name": "string",
    "slug": "string",
    "status": "active",
    "effective_roles": ["organization_administrator"]
  },
  "memberships": {
    "active": 0,
    "suspended": 0,
    "total": 0
  },
  "access_requests": {
    "pending": 0,
    "approved": 0,
    "rejected": 0
  },
  "operations": {
    "active_escalations": 0,
    "open_safety_findings": 0,
    "high_severity_findings": 0,
    "moderate_severity_findings": 0,
    "unassigned_escalations": 0,
    "pending_reconciliations": 0,
    "recent_audit_events_24h": 0
  },
  "recent_activity": [],
  "reporting_window_hours": 24,
  "generated_at": "2026-12-17T00:00:00Z"
}
```

- **Privacy rule**: `recent_activity` includes only `id`, `actor_id`, `actor_name`, `action`, `target_type`, `target_id`, `outcome`, `occurred_at` — never medication names, diagnoses, or clinical text.
- **Authorization rule**: `operations.open_safety_findings` / `active_escalations` / `recent_activity` are returned as `null` if the caller lacks the corresponding read permission (`alert.read`, `audit.read`), never `0`.
