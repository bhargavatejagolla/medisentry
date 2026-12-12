"""seed built-in RBAC permissions and role templates

Revision ID: 0003_rbac_catalogue
Revises: 526cae5891a2
"""
from __future__ import annotations

import hashlib
from uuid import UUID

from alembic import op
import sqlalchemy as sa

from app.db.mixins import GUID

revision = "0003_rbac_catalogue"
down_revision = "526cae5891a2"
branch_labels = None
depends_on = None

PERMISSIONS = {
    "patient.read": "View patient records within an authorized organization.",
    "patient.create": "Create patient records within an authorized organization.",
    "patient.update": "Update patient records within an authorized organization.",
    "assessment.preview": "Run a non-persisted medication safety preview.",
    "assessment.run": "Create and persist a medication safety assessment.",
    "assessment.read": "Read persisted assessments and their history.",
    "alert.read": "Read medication safety alerts.",
    "alert.review": "Acknowledge, escalate or dismiss alerts with a reason.",
    "dashboard.read": "View organization dashboard and work queues.",
    "membership.read": "View the assignable role catalogue and membership access metadata.",
    "membership.role.assign": "Assign or revoke non-administrator staff roles.",
    "membership.manage": "Invite, suspend or revoke organization memberships.",
    "audit.read": "Read organization audit history.",
    "organization.manage": "Manage organization settings.",
    "platform.manage": "Perform platform-wide privileged administration.",
}
ROLE_PERMISSIONS = {
    "organization_administrator": set(PERMISSIONS) - {"platform.manage"},
    "clinician": {
        "patient.read", "patient.create", "patient.update", "assessment.preview",
        "assessment.run", "assessment.read", "alert.read", "dashboard.read",
    },
    "reviewer": {
        "patient.read", "assessment.read", "alert.read", "alert.review",
        "dashboard.read", "audit.read",
    },
    "platform_administrator": set(PERMISSIONS),
}
ROLE_META = {
    "organization_administrator": ("Organization administrator", "Manage organization operations and staff, excluding platform administration."),
    "clinician": ("Clinician", "Create and assess patient records and review clinical information."),
    "reviewer": ("Reviewer", "Review safety alerts and audit history without changing patient medication data."),
    "platform_administrator": ("Platform administrator", "Reserved for explicitly provisioned platform operators."),
}


def _id(namespace: str, key: str) -> str:
    digest = hashlib.sha256(f"medisentry:{namespace}:{key}".encode()).digest()[:16]
    return str(UUID(bytes=digest, version=4))


def upgrade() -> None:
    permission_table = sa.table(
        "permissions",
        sa.column("id", GUID()),
        sa.column("code", sa.String(128)),
        sa.column("description", sa.Text()),
    )
    role_table = sa.table(
        "roles",
        sa.column("id", GUID()),
        sa.column("name", sa.String(64)),
        sa.column("description", sa.Text()),
    )
    role_permission_table = sa.table(
        "role_permissions",
        sa.column("role_id", GUID()),
        sa.column("permission_id", GUID()),
    )
    permission_ids = {key: _id("permission", key) for key in PERMISSIONS}
    role_ids = {key: _id("role", key) for key in ROLE_PERMISSIONS}
    op.bulk_insert(permission_table, [
        {"id": permission_ids[key], "code": key, "description": description}
        for key, description in PERMISSIONS.items()
    ])
    op.bulk_insert(role_table, [
        {
            "id": role_ids[key],
            "name": key,
            "description": ROLE_META[key][1],
        }
        for key in ROLE_PERMISSIONS
    ])
    op.bulk_insert(role_permission_table, [
        {
            "role_id": role_ids[role_key],
            "permission_id": permission_ids[permission_key],
        }
        for role_key, permission_keys in ROLE_PERMISSIONS.items()
        for permission_key in permission_keys
    ])


def downgrade() -> None:
    role_ids = [f"'{_id('role', key)}'" for key in ROLE_PERMISSIONS]
    permission_ids = [f"'{_id('permission', key)}'" for key in PERMISSIONS]
    op.execute("DELETE FROM role_permissions WHERE role_id IN (" + ",".join(role_ids) + ")")
    op.execute("DELETE FROM roles WHERE id IN (" + ",".join(role_ids) + ")")
    op.execute("DELETE FROM permissions WHERE id IN (" + ",".join(permission_ids) + ")")
