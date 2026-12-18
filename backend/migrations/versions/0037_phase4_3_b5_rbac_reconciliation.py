"""Phase 4.3 Group B5B: Approved least-privilege RBAC reconciliation (D1-D5).

Revision ID: 0037_phase4_3_b5_rbac
Revises: 0036_escalation_versioning
Create Date: 2026-12-18
"""

from __future__ import annotations

import hashlib
from uuid import UUID

import sqlalchemy as sa
from alembic import context, op

from app.db.mixins import GUID

revision = "0037_phase4_3_b5_rbac"
down_revision = "0036_escalation_versioning"
branch_labels = None
depends_on = None

NEW_PERM_CODE = "governance.manage"
NEW_PERM_DESC = (
    "Review, approve, and retire clinical evidence, catalogue versions, "
    "and intelligence governance artifacts."
)

ADD_GRANTS: dict[str, tuple[str, ...]] = {
    "governance_reviewer": ("governance.manage",),
    "platform_administrator": ("governance.manage", "document.read", "document.upload"),
    "pharmacist": ("document.read",),
    "intake_staff": ("document.read", "document.upload"),
}

REMOVE_GRANTS: dict[str, tuple[str, ...]] = {
    "organization_administrator": (
        "alert.read",
        "alert.review",
        "assessment.preview",
        "assessment.read",
        "assessment.run",
        "document.read",
        "document.upload",
        "medication.identity.resolve",
        "patient.create",
        "patient.read",
        "patient.update",
        "prescription.reconcile",
        "prescription.review",
        "prescription.verify",
    ),
    "governance_reviewer": ("organization.manage",),
    "pharmacist": ("patient.update",),
}


def _id(namespace: str, key: str) -> str:
    digest = hashlib.sha256(f"medisentry:{namespace}:{key}".encode()).digest()[:16]
    return str(UUID(bytes=digest, version=4))


def _apply_grants(
    bind: sa.Connection,
    add_map: dict[str, tuple[str, ...]],
    remove_map: dict[str, tuple[str, ...]],
) -> None:
    role_ids = {
        str(row[0]): str(row[1])
        for row in bind.execute(sa.text("SELECT name, id FROM roles")).fetchall()
    }
    perm_ids = {
        str(row[0]): str(row[1])
        for row in bind.execute(sa.text("SELECT code, id FROM permissions")).fetchall()
    }
    existing_rp = {
        (str(row[0]), str(row[1]))
        for row in bind.execute(sa.text("SELECT role_id, permission_id FROM role_permissions")).fetchall()
    }

    for role_name, perm_codes in remove_map.items():
        rid = role_ids.get(role_name)
        if not rid:
            continue
        for pcode in perm_codes:
            pid = perm_ids.get(pcode)
            if pid and (rid, pid) in existing_rp:
                bind.execute(
                    sa.text(
                        "DELETE FROM role_permissions "
                        "WHERE role_id = :rid AND permission_id = :pid"
                    ),
                    {"rid": rid, "pid": pid},
                )
                existing_rp.discard((rid, pid))

    rp_table = sa.table(
        "role_permissions",
        sa.column("role_id", GUID()),
        sa.column("permission_id", GUID()),
    )
    to_insert: list[dict[str, str]] = []
    for role_name, perm_codes in add_map.items():
        rid = role_ids.get(role_name)
        if not rid:
            continue
        for pcode in perm_codes:
            pid = perm_ids.get(pcode)
            if pid and (rid, pid) not in existing_rp:
                to_insert.append({"role_id": rid, "permission_id": pid})
                existing_rp.add((rid, pid))
    if to_insert:
        op.bulk_insert(rp_table, to_insert)


def upgrade() -> None:
    if context.is_offline_mode():
        return
    bind = op.get_bind()
    existing_perm = bind.execute(
        sa.text("SELECT id FROM permissions WHERE code = :code"),
        {"code": NEW_PERM_CODE},
    ).fetchone()
    if existing_perm is None:
        perm_table = sa.table(
            "permissions",
            sa.column("id", GUID()),
            sa.column("code", sa.String(128)),
            sa.column("description", sa.Text()),
        )
        op.bulk_insert(
            perm_table,
            [{"id": _id("permission", NEW_PERM_CODE), "code": NEW_PERM_CODE, "description": NEW_PERM_DESC}],
        )

    _apply_grants(bind, ADD_GRANTS, REMOVE_GRANTS)


def downgrade() -> None:
    if context.is_offline_mode():
        return
    bind = op.get_bind()
    _apply_grants(bind, REMOVE_GRANTS, ADD_GRANTS)
    bind.execute(
        sa.text("DELETE FROM permissions WHERE code = :code"),
        {"code": NEW_PERM_CODE},
    )
