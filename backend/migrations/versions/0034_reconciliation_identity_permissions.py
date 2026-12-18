"""Add least-privilege medication.identity.resolve permission for pharmacist/clinician identity confirmation.

Revision ID: 0034_recon_identity_perms
Revises: 0033_prescription_review_perms
Create Date: 2026-12-16
"""

from __future__ import annotations

import hashlib
from uuid import UUID

import sqlalchemy as sa
from alembic import context, op

from app.db.mixins import GUID

revision = "0034_recon_identity_perms"
down_revision = "0033_prescription_review_perms"
branch_labels = None
depends_on = None

PERM_CODE = "medication.identity.resolve"
PERM_DESC = "Review and confirm canonical medication identities for patient medications and reconciliation items."
ROLE_NAMES = ("platform_administrator", "organization_administrator", "pharmacist", "clinician")


def _id(namespace: str, key: str) -> str:
    digest = hashlib.sha256(f"medisentry:{namespace}:{key}".encode()).digest()[:16]
    return str(UUID(bytes=digest, version=4))


def upgrade() -> None:
    if context.is_offline_mode():
        return
    bind = op.get_bind()
    perm_table = sa.table(
        "permissions",
        sa.column("id", GUID()),
        sa.column("code", sa.String(100)),
        sa.column("description", sa.Text()),
    )
    rp_table = sa.table(
        "role_permissions",
        sa.column("role_id", GUID()),
        sa.column("permission_id", GUID()),
    )

    existing_perm = bind.execute(
        sa.text("SELECT id FROM permissions WHERE code = :code"),
        {"code": PERM_CODE},
    ).fetchone()
    if existing_perm is None:
        perm_id = _id("permission", PERM_CODE)
        op.bulk_insert(perm_table, [{"id": perm_id, "code": PERM_CODE, "description": PERM_DESC}])
    else:
        perm_id = str(existing_perm[0])

    role_ids = {
        row[0]: str(row[1])
        for row in bind.execute(sa.text("SELECT name, id FROM roles")).fetchall()
    }
    existing_rp = {
        (str(row[0]), str(row[1]))
        for row in bind.execute(
            sa.text("SELECT role_id, permission_id FROM role_permissions WHERE permission_id = :pid"),
            {"pid": perm_id},
        ).fetchall()
    }
    rp_rows = [
        {"role_id": role_ids[rname], "permission_id": perm_id}
        for rname in ROLE_NAMES
        if rname in role_ids and (role_ids[rname], perm_id) not in existing_rp
    ]
    if rp_rows:
        op.bulk_insert(rp_table, rp_rows)


def downgrade() -> None:
    if context.is_offline_mode():
        return
    bind = op.get_bind()
    row = bind.execute(
        sa.text("SELECT id FROM permissions WHERE code = :code"),
        {"code": PERM_CODE},
    ).fetchone()
    if row is not None:
        pid = str(row[0])
        bind.execute(sa.text("DELETE FROM role_permissions WHERE permission_id = :pid"), {"pid": pid})
        bind.execute(sa.text("DELETE FROM permissions WHERE id = :pid"), {"pid": pid})
