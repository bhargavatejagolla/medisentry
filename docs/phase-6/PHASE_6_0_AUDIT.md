# MediSentry — Phase 6.0 Workflow Audit & Integration Contracts

**Baseline:** `b5af8a3` (`origin/main`), Alembic head `0018_fix_alert_reviews_rls`  
**Scope:** Existing Phase 5 clinical workflow, alert/review APIs, evidence intelligence, dashboard, RBAC/RLS, and frontend routes audited prior to implementing Phase 6.1–6.10.

---

## 1. Existing Asset Inventory (Reused, Not Rebuilt)

### Backend APIs & Services
| Domain | Endpoints / Modules | Current Capabilities |
|---|---|---|
| **Assessments** | `backend/app/api/assessments.py`, `backend/app/services/assessment_service.py` | `POST /assessments/preview`, `POST /assessments/patients/{patient_id}`, `GET /assessments/patients/{patient_id}/history`, `GET /assessments/compare`, `GET /assessments/{assessment_id}`, `GET /assessments/{assessment_id}/findings`, `GET /assessments/{assessment_id}/evidence` |
| **Alerts & Reviews** | `backend/app/api/alerts.py`, `backend/app/services/assessment_service.py` | `POST /alerts/{alert_id}/review` (`acknowledge`, `escalate`, `dismiss`, `resolve`, `reopen`, with `reason`, `note`, optimistic concurrency `expected_version`), `GET /alerts/{alert_id}/reviews` (append-only `alert_reviews` history) |
| **Clinical Evidence** | `backend/app/api/clinical_intelligence.py`, `backend/app/clinical/evidence.py` | `GET /clinical/sources`, `GET /clinical/evidence` (`review_status`, `q`, `limit`), `GET /clinical/evidence/{evidence_id}`, rule evidence & approval/retirement governance |
| **Dashboard** | `backend/app/api/dashboard.py`, `backend/app/services/dashboard_service.py` | `GET /dashboard/summary` (org + `patient_access_exists` scoped counts, open/escalated severity distribution, 7-day assessment activity, top 6 open alerts, top 6 unresolved/ambiguous medications, top 6 recent patients) |
| **Audit & Roles** | `backend/app/api/audit.py`, `backend/app/api/roles.py`, `backend/app/authorization/permissions.py` | `GET /audit/events` (`limit`, `before_id`), role catalogue/assignment, `AuthorizationContext` + `bind_rls_context` |

### Database Models (through migration `0018`)
- `assessments`, `assessment_medication_snapshots`, `alerts` (with `version: int`, `review_status`, `explanation`, `recommendation`, `score`), `clinical_evidence`, `alert_reviews` (append-only, RLS-enforced via `0018_fix_alert_reviews_rls.py`), `clinical_sources`, `clinical_evidence_registry`, `clinical_rules`, `clinical_rule_evidence`, `drug_interaction_rules`, `audit_events`.

### Frontend Routes & Components
- **Active routes:** `/` (Overview), `/patients`, `/patients/[id]`, `/medications`, `/safety`, `/assessments/[id]`, `/login`, `/components`.
- **Planned/unavailable nav items in `frontend/lib/navigation.ts`:** `Reviews` (`/reviews`), `Monitoring` (`/monitoring`), `Analytics` (`/analytics`), `Administration` (`/settings`).
- **Existing alert/assessment components:** `frontend/components/alert-card.tsx`, `frontend/components/relationship-graph.tsx`, `frontend/app/assessments/[id]/page.tsx`, `frontend/app/safety/page.tsx`.

---

## 2. Phase 6 Gap Matrix & Implementation Plan

| Subphases | Target Capability | Gaps Found in Baseline | Planned Implementation (Reusing Existing Contracts) |
|---|---|---|---|
| **6.1 + 6.2** | **Alert Investigation Workspace & Evidence Intelligence** | Alert explanation lives inline inside `AlertCard` only; no dedicated alert detail/investigation endpoint or slide-over/page workspace; `clinical_evidence` doesn't surface freshness/retirement warnings or full rule-version + catalogue-version + medication-resolution provenance bundle on demand. | Add `GET /alerts/{alert_id}` (returning alert, patient summary, assessment context/catalogue/rule versions, medication resolution provenance, linked `clinical_evidence` + `clinical_evidence_registry` freshness/retired/outdated status, and `alert_reviews`); build `AlertInvestigationDrawer` / `/alerts/[id]` view and enhance `AlertCard` + `GET /clinical/evidence` freshness metadata. |
| **6.3 + 6.4** | **Human-in-the-Loop Decision Workspace & Audit Intelligence** | `AlertReviewRequest` only allows `acknowledge`, `escalate`, `dismiss`, `resolve`, `reopen` — missing `investigate`; no clinician assignment/reassignment model or endpoints; no combined alert audit timeline view. | Extend review actions with `"investigate"` (`under_investigation` status); add migration `0019` for `alert_assignments` (and `assigned_to_user_id` on `alerts` + RLS matching `0018`); add `POST /alerts/{alert_id}/assign` & `GET /alerts/{alert_id}/timeline` (combining `alert_reviews`, assignments, and `audit_events`). |
| **6.5 + 6.6 + 6.7** | **Clinical Workqueue, Alert Grouping/Fatigue & Team Collaboration** | `/reviews` nav item is `Planned` (`available: false`); no `/workqueue` backend endpoint with filters (severity, status, assignee, issue type, patient) or reversible alert grouping; no fatigue reduction metrics. | Add `GET /workqueue` (strictly `patient_access_exists` + `alert.read` scoped, paginated, filterable, plus reversible grouping by `rule_id` / `patient_id` / `issue_type` & fatigue metrics); enable `/workqueue` (and alias `/reviews` redirect/route) in `navigation.ts` with assignee controls and saved filter presets. |
| **6.8 + 6.9** | **Real-Data Operational Dashboard & Continuous Assessment Triggers** | `dashboard_service.py` lacks review turnaround/SLA, resolution rate, fatigue/grouping summary, and reassessment-needed queue (`patient_medications` / `clinical_observations` / `patient_conditions` updated after latest `AssessmentRow.created_at`). | Extend `GET /dashboard/summary` with real DB queries for review status breakdown, turnaround metrics, and patients with clinical/medication changes since their last assessment; wire `/` Overview and `/monitoring` or reassessment banner on `/patients/[id]` to trigger one-click reassessment. |
| **6.10** | **Verification, Security & Release** | End-to-end Phase 6 authorization, RLS on `alert_assignments`, H4 isolation, mypy/pytest/Next.js build checks required. | Add Phase 6 integration tests (RBAC, cross-patient isolation, optimistic concurrency, `"investigate"` + assignment + workqueue + dashboard), run `mypy app`, `pytest -q`, `npm run typecheck && npm run build`, apply `0019` to live Supabase + `alembic check`, and commit/push. |

---

## 3. Non-Negotiable Contracts Preserved
1. `backend/app/h4/` remains 100% untouched and isolated.
2. `AuthorizationContext` + `bind_rls_context` + `patient_access_exists` enforced on every patient/assessment/alert/workqueue query.
3. No fake clinical numbers, no LLM-authored clinical findings, and no silent auto-approval of clinical evidence.
