# Phase 10.0 — MediSentry Product Integration Audit & Route Map

## 1. Root Cause of Initial Browser Blocker (Resolved)
- **Observation**: Signing in as `bhargavatejagolla@gmail.com` succeeded via Supabase Auth, but every workspace page showed `"No active organization selected"` plus stale `"will connect in Phase 2"` copy.
- **Root Cause**: `organizations` and `profiles` were empty in Supabase PostgreSQL (no organization had been bootstrapped for the new user).
- **Resolution**:
  - Provisioned `ProfileRow` (`129ff4e8-ffe4-4b90-b902-e2523edac84f`) and ran `scripts/bootstrap_organization_admin.py` to create **`MediSentry Demo Hospital`** (`e9925aa7-2dc0-4111-8174-66b3e2d78b99`) with `organization_administrator` membership.
  - Replaced stale `"Phase 2"` copy in `frontend/components/feedback/error-panel.tsx`, `frontend/components/layout/notification-center.tsx`, and `frontend/components/layout/profile-menu.tsx`.

---

## 2. Route-to-API-to-Service-to-Database Map

| Frontend Route | Roles / Permissions | Primary Workflow | Backend API Endpoints | Backend Services & DB Tables | Integration Status |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `/login`, `/auth/callback` | Public | Supabase email/password sign-in, sign-up, session sync | `GET /auth/me`, `GET /auth/organizations` | `auth.py` → `profiles`, `organizations`, `organization_memberships`, `roles` | Connected |
| `/` (Overview) | `dashboard.read` | Workspace summary, pending work, recent activity | `GET /dashboard/summary` | `dashboard.py` → `patients`, `assessments`, `alerts`, `audit_events` | Connected (needs org + seeded/created patients) |
| `/patients` | `patient.read`, `patient.create` | Organization-scoped registry search, active/archived filter, register patient | `GET /patients`, `POST /patients` | `patient_service.py` → `patients`, `patient_access`, `audit_events` | Connected |
| `/patients/[id]` | `patient.read`, `patient.update` | Patient 360°: demographics, conditions, allergies, observations, medications, reconciliation, prescriptions, assessments | `/patients/{id}`, `/clinical/*`, `/medications/*`, `/reconciliation/*`, `/documents/*`, `/prescriptions/*` | `patient_service.py`, `clinical.py`, `medication_service.py`, `reconciliation_service.py`, `assessment_service.py` | Connected |
| `/patients/[id]/prescriptions/[jobId]/review` | `patient.read`, `patient.update` | Side-by-side prescription image/PDF vs extracted drafts, identity confirmation, approval | `/prescriptions/jobs/{jobId}`, `/prescriptions/jobs/{jobId}/review` | `prescriptions/` → `patient_documents`, `prescription_processing_jobs`, `prescription_medication_drafts`, `prescription_review_events` | Connected (requires `worker_runner` + `SUPABASE_SECRET_KEY` for storage) |
| `/medications` | `patient.read`, `patient.write` | Catalogue search, advanced identity resolution, 2-product comparison | `/catalogue/search`, `/catalogue/resolve`, `/catalogue/compare` | `catalogue/` + `resolver/` → `medication_catalogue_versions`, `medication_products`, `medication_concepts` | Connected (depends on ingested catalogue rows) |
| `/safety` | `assessment.preview`, `patient.read` | Ingredient-aware interaction evaluator, clinical sources, governed evidence registry | `/assessments/preview`, `/clinical-evidence/sources`, `/clinical-evidence/rules` | `safety.py`, `evidence/` → `clinical_sources`, `clinical_rules`, `drug_interactions` | Connected |
| `/workqueue` | `alert.read`, `alert.review` | SQL-paginated alert review queue, filtering, assignment | `GET /alerts/workqueue` | `alert_service.py` → `alerts`, `alert_assignments`, `alert_reviews` | Connected |
| `/alerts/[id]` | `alert.read`, `alert.review` | Alert investigation, evidence freshness, acknowledge/dismiss/escalate/resolve | `GET /alerts/{id}`, `POST /alerts/{id}/review`, `/assign` | `alert_service.py` → `alerts`, `alert_reviews`, `alert_assignments` | Connected |
| `/assessments/[id]` | `assessment.read` | Assessment findings, medication snapshots, comparison | `GET /assessments/{id}`, `/assessments/compare` | `assessment_service.py` → `assessments`, `assessment_medication_snapshots`, `alerts` | Connected |
| `/monitoring` | `patient.read`, `audit.read` | Longitudinal timelines, trends, monitoring schedules, reassessment requests | `/monitoring/overview`, `/patients/{id}/timeline`, `/patients/{id}/trends` | `longitudinal_service.py`, `monitoring_service.py` → `monitoring_schedules`, `reassessment_requests` | Connected |
| `/intelligence` | `patient.read`, `audit.read`, `organization.manage` | Unified intelligence analyzer, graph query, evidence governance, feedback review, signed model approve/deploy/rollback | `/medications/intelligence/*` | `orchestrator.py`, `EvidenceRegistry`, `FeedbackIntelligenceStore`, `ModelGovernanceRegistry` → `evidence_sources`, `evidence_chunks`, `intelligence_feedback_*`, `intelligence_model_*` | Connected |

---

## 3. Recommended Phase 10 Next Steps (Before Redesigning UI)
1. **Pending-Access / Organization Onboarding UX**: When `organizations.length === 0`, show a clear onboarding/pending-access screen explaining who to contact (or how to switch organizations when `organizations.length > 1`).
2. **Clinician & Reviewer Role Separation**: Seed a synthetic `MediSentry Demo Hospital` dataset (clinician user, reviewer user, synthetic patients, ingested catalogue & clinical evidence) so all 3 RBAC roles + patient-level access boundaries can be demonstrated cleanly without mock data.
3. **Administration & Analytics Pages**: Notice the sidebar currently marks `Analytics` and `Administration` as `Planned` — wire `Administration` to real `GET /auth/organizations` / membership management endpoints (`organization.manage`) when ready.
