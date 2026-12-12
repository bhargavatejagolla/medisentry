"""One-time operator command to create an organization and grant its first admin.

The Supabase user must first sign in so /auth/me provisions their application profile.
This capability is deliberately not exposed as an HTTP endpoint.
"""
from __future__ import annotations

import argparse
import os
from uuid import UUID

from sqlalchemy import select

from app.db.models import (
    OrganizationMembershipRow,
    OrganizationRow,
    ProfileRow,
    RoleRow,
)
from app.db.session import SessionLocal


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--user-id", required=True, type=UUID, help="Supabase Auth user UUID")
    parser.add_argument("--organization-name", required=True)
    parser.add_argument("--organization-slug", required=True)
    args = parser.parse_args()
    if os.getenv("MEDISENTRY_ALLOW_ADMIN_BOOTSTRAP") != "true":
        raise SystemExit("Set MEDISENTRY_ALLOW_ADMIN_BOOTSTRAP=true for this explicit operator action")

    with SessionLocal() as db:
        profile = db.get(ProfileRow, str(args.user_id))
        if profile is None or profile.status != "active":
            raise SystemExit("The user must sign in first so an active application profile exists")

        organization = db.scalar(select(OrganizationRow).where(
            OrganizationRow.slug == args.organization_slug
        ))
        if organization is None:
            organization = OrganizationRow(
                name=args.organization_name.strip(),
                slug=args.organization_slug.strip().lower(),
                status="active",
            )
            db.add(organization)
            db.flush()
        elif organization.status != "active":
            raise SystemExit("The existing organization is not active; refusing bootstrap")

        role = db.scalar(select(RoleRow).where(RoleRow.name == "organization_administrator"))
        if role is None:
            raise SystemExit("RBAC catalogue is missing; apply Alembic migrations first")

        membership = db.scalar(select(OrganizationMembershipRow).where(
            OrganizationMembershipRow.organization_id == organization.id,
            OrganizationMembershipRow.user_id == str(args.user_id),
        ))
        if membership is None:
            membership = OrganizationMembershipRow(
                organization_id=organization.id,
                user_id=str(args.user_id),
                role_id=role.id,
                status="active",
            )
            db.add(membership)
        elif membership.status != "active":
            raise SystemExit("An existing non-active membership was found; refusing to reactivate it")
        else:
            membership.role_id = role.id

        db.commit()
        print(f"Organization administrator provisioned for {organization.name} ({organization.id}).")


if __name__ == "__main__":
    main()
