# MediSentry — Security & Reliability Release Gate (Phase F)

**Audit Date:** 2026-12-19  
**Status:** **PASS WITH LIMITATIONS** *(In-process RBAC, B5C verification, and Phase 7.10 worker reliability pass; live Supabase PostgreSQL RLS & Alembic migration `0037` live deployment require networked PostgreSQL.)*

---

## 1. RBAC & Tenant Isolation
- **9-Role Least-Privilege Model (`0037_phase4_3_b5_rbac`):** Enforces PostgreSQL-backed `organization_memberships -> roles -> role_permissions -> permissions` with `governance.manage`, dedicated `prescription.review` / `prescription.verify` / `prescription.reconcile`, and removal of `patient.read` / `alert.read` clinical overreach from `organization_administrator`.
- **In-Process Verification:** `test_phase4_3_group_b5c_release_verification.py`, `test_phase4_4_four_portal_e2e.py` (workflows 1–4), and `test_phase7_10_reliability.py` passed (`12 passed, 1 deselected`).
- **Live PostgreSQL RLS Limitation:** 7 live Supabase tests (`test_phase4_3_group_b2...`, `b3b...`, `test_phase4_4_workflow5...`, `test_phase7_11...`, `test_phase8_9...` x2, `test_phase9_hardening...`) fail in this offline sandbox (`failed to resolve host 'aws-0-ap-southeast-2.pooler.supabase.com'`).

---

## 2. Migration `0037_phase4_3_b5_rbac` Status
- **Repo Head:** `alembic heads` confirms `0037_phase4_3_b5_rbac (head)`.
- **Safety Gate:** Not auto-applied to production Supabase. Note that `tests/migrations/test_alembic_migrations.py` (`2` tests) failed in the full `pytest` run and should be reconciled before live migration rollout.
