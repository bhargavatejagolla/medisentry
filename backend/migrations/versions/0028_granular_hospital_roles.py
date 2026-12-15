"""Add granular hospital RBAC roles (pharmacist, intake_staff, governance_reviewer, auditor) and clinician alert.review.

Revision ID: 0028_granular_roles
Revises: 0027_phase9_rls_active
Create Date: 2026-12-15
"""

from __future__ import annotations

import hashlib
from uuid import UUID

import sqlalchemy as sa
from alembic import op

from app.db.mixins import GUID

revision = "0028_granular_roles"
down_revision = "0027_phase9_rls_active"
branch_labels = None
depends_on = None

NEW_ROLES: dict[str, tuple[str, set[str]]] = {
    "pharmacist": (
        "Verify medication identities, reconcile multi-doctor lists, resolve ambiguities, and review safety alerts.",
        {
            "patient.read",
            "patient.update",
            "assessment.preview",
            "assessment.read",
            "alert.read",
            "alert.review",
            "dashboard.read",
            "audit.read",
        },
    ),
    "intake_staff": (
        "Register patients, upload multi-doctor prescriptions, and manage document intake.",
        {
            "patient.read",
            "patient.create",
            "dashboard.read",
        },
    ),
    "governance_reviewer": (
        "Review clinical evidence sources, rule approvals, feedback datasets, and signed ML models.",
        {
            "patient.read",
            "assessment.read",
            "alert.read",
            "dashboard.read",
            "audit.read",
            "organization.manage",
        },
    ),
    "auditor": (
        "Read-only inspection of authorized audit trails, assessments, and provenance.",
        {
            "patient.read",
            "assessment.read",
            "alert.read",
            "dashboard.read",
            "audit.read",
        },
    ),
}


def _id(namespace: str, key: str) -> str:
    digest = hashlib.sha256(f"medisentry:{namespace}:{key}".encode()).digest()[:16]
    return str(UUID(bytes=digest, version=4))


def upgrade() -> None:
    role_table = sa.table(
        "roles",
        sa.column("id", GUID()),
        sa.column("name", sa.String(64)),
        sa.column("description", sa.Text()),
    )
    rp_table = sa.table(
        "role_permissions",
        sa.column("role_id", GUID()),
        sa.column("permission_id", GUID()),
    )

    op.bulk_insert(
        role_table,
        [{"id": _id("role", name), "name": name, "description": desc} for name, (desc, _) in NEW_ROLES.items()],
    )

    rp_rows = [
        {"role_id": _id("role", name), "permission_id": _id("permission", perm)}
        for name, (_, perms) in NEW_ROLES.items()
        for perm in sorted(perms)
    ]
    # Also grant clinician alert.review so clinicians can acknowledge/resolve alerts
    rp_rows.append({"role_id": _id("role", "clinician"), "permission_id": _id("permission", "alert.review")})
    op.bulk_insert(rp_table, rp_rows)


def downgrade() -> None:
    role_ids = [f"'{_id('role', name)}'" for name in NEW_ROLES]
    op.execute(
        f"DELETE FROM role_permissions WHERE role_id = '{_id('role', 'clinician')}' "
        f"AND permission_id = '{_id('permission', 'alert.review')}'"
    )
    op.execute("DELETE FROM role_permissions WHERE role_id IN (" + ",".join(role_ids) + ")")
    op.execute("DELETE FROM roles WHERE id IN (" + ",".join(role_ids) + ")")
