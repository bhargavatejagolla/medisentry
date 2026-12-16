from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..base import Base
from ..mixins import GUID, CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin, utcnow


class ProfileRow(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Application profile linked 1:1 to Supabase auth.users(id)."""

    __tablename__ = "profiles"
    __table_args__ = (
        CheckConstraint(
            "status IN ('active', 'suspended', 'deactivated')",
            name="ck_profiles_status",
        ),
    )

    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)

    memberships: Mapped[list[OrganizationMembershipRow]] = relationship(
        back_populates="user"
    )


class OrganizationRow(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "organizations"
    __table_args__ = (
        CheckConstraint(
            "status IN ('active', 'suspended', 'archived')",
            name="ck_organizations_status",
        ),
    )

    slug: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)

    memberships: Mapped[list[OrganizationMembershipRow]] = relationship(
        back_populates="organization"
    )


class RoleRow(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "roles"

    name: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    permissions: Mapped[list[RolePermissionRow]] = relationship(
        back_populates="role", cascade="all, delete-orphan"
    )


class PermissionRow(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "permissions"

    code: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)


class RolePermissionRow(Base):
    __tablename__ = "role_permissions"

    role_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True
    )
    permission_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("permissions.id", ondelete="CASCADE"), primary_key=True
    )

    role: Mapped[RoleRow] = relationship(back_populates="permissions")
    permission: Mapped[PermissionRow] = relationship()


class OrganizationMembershipRow(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "organization_memberships"
    __table_args__ = (
        UniqueConstraint("organization_id", "user_id", name="uq_org_membership_user"),
        CheckConstraint(
            "status IN ('invited', 'active', 'suspended', 'revoked')",
            name="ck_org_memberships_status",
        ),
        Index("ix_org_memberships_org_user", "organization_id", "user_id"),
    )

    organization_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    user_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="RESTRICT"), nullable=False
    )
    role_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("roles.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)

    organization: Mapped[OrganizationRow] = relationship(back_populates="memberships")
    user: Mapped[ProfileRow] = relationship(back_populates="memberships")
    role: Mapped[RoleRow] = relationship()


class PatientAccessRow(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "patient_access"
    __table_args__ = (
        CheckConstraint(
            "access_level IN ('read', 'write', 'care_lead')",
            name="ck_patient_access_level",
        ),
        Index("ix_patient_access_lookup", "organization_id", "user_id", "patient_id"),
    )

    organization_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    patient_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False
    )
    user_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="RESTRICT"), nullable=False
    )
    access_level: Mapped[str] = mapped_column(String(32), nullable=False)
    granted_by: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    granted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        server_default=func.now(),
        nullable=False,
    )
    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class PatientUserLinkRow(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Verified link binding a Patient-role Supabase user strictly to their own PatientRow."""

    __tablename__ = "patient_user_links"
    __table_args__ = (
        UniqueConstraint("patient_id", "user_id", name="uq_patient_user_link"),
        CheckConstraint(
            "verification_status IN ('pending', 'verified', 'revoked')",
            name="ck_patient_user_links_status",
        ),
        Index("ix_patient_user_links_user", "user_id", "verification_status"),
    )

    organization_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    patient_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False
    )
    user_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="RESTRICT"), nullable=False
    )
    verification_status: Mapped[str] = mapped_column(String(32), default="verified", nullable=False)
    verified_by: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
