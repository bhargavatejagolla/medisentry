"""Add least-privilege prescription review, verification, and reconciliation permissions.

Revision ID: 0033_prescription_review_perms
Revises: 0032_patient_portal_context
Create Date: 2026-12-16
"""

from __future__ import annotations

import hashlib
from uuid import UUID

import sqlalchemy as sa
from alembic import context, op

from app.db.mixins import GUID

revision = "0033_prescription_review_perms"
down_revision = "0032_patient_portal_context"
branch_labels = None
depends_on = None

NEW_PERMISSIONS: dict[str, str] = {
    "prescription.review": "Review OCR-extracted prescription drafts, fields, candidates, and reconciliation findings.",
    "prescription.verify": "Submit final pharmacist or clinician verification or re-upload decisions for prescriptions.",
    "prescription.reconcile": "Run and inspect prescription medication reconciliation analyses.",
}

ROLE_GRANTS: dict[str, tuple[str, ...]] = {
    "platform_administrator": ("prescription.review", "prescription.verify", "prescription.reconcile"),
    "organization_administrator": ("prescription.review", "prescription.verify", "prescription.reconcile"),
    "pharmacist": ("prescription.review", "prescription.verify", "prescription.reconcile"),
    "clinician": ("prescription.review", "prescription.verify", "prescription.reconcile"),
    "reviewer": ("prescription.review", "prescription.reconcile"),
}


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

    existing_codes = {
        row[0]
        for row in bind.execute(sa.text("SELECT code FROM permissions")).fetchall()
    }
    to_insert = [
        {"id": _id("permission", code), "code": code, "description": desc}
        for code, desc in NEW_PERMISSIONS.items()
        if code not in existing_codes
    ]
    if to_insert:
        op.bulk_insert(perm_table, to_insert)

    perm_ids = {
        row[0]: str(row[1])
        for row in bind.execute(
            sa.text("SELECT code, id FROM permissions WHERE code IN ('prescription.review', 'prescription.verify', 'prescription.reconcile')")
        ).fetchall()
    }
    role_ids = {
        row[0]: str(row[1])
        for row in bind.execute(
            sa.text("SELECT name, id FROM roles")
        ).fetchall()
    }
    existing_rp = {
        (str(row[0]), str(row[1]))
        for row in bind.execute(sa.text("SELECT role_id, permission_id FROM role_permissions")).fetchall()
    }

    rp_rows = []
    for role_name, perm_codes in ROLE_GRANTS.items():
        role_id = role_ids.get(role_name)
        if not role_id:
            continue
        for code in perm_codes:
            perm_id = perm_ids.get(code)
            if not perm_id:
                continue
            if (role_id, perm_id) not in existing_rp:
                rp_rows.append({"role_id": role_id, "permission_id": perm_id})

    if rp_rows:
        op.bulk_insert(rp_table, rp_rows)


def downgrade() -> None:
    if context.is_offline_mode():
        return
    bind = op.get_bind()
    perm_ids = [
        str(row[0])
        for row in bind.execute(
            sa.text("SELECT id FROM permissions WHERE code IN ('prescription.review', 'prescription.verify', 'prescription.reconcile')")
        ).fetchall()
    ]
    for perm_id in perm_ids:
        bind.execute(
            sa.text("DELETE FROM role_permissions WHERE permission_id = :pid"),
            {"pid": perm_id},
        )
        bind.execute(
            sa.text("DELETE FROM permissions WHERE id = :pid"),
            {"pid": perm_id},
        )
