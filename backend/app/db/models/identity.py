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


class OrganizationAccessRequestRow(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Pending onboarding or staff access request awaiting administrator approval."""

    __tablename__ = "organization_access_requests"
    __table_args__ = (
        CheckConstraint(
            "request_type IN ('patient_link', 'staff_clinician', 'staff_pharmacist')",
            name="ck_org_access_request_type",
        ),
        CheckConstraint(
            "status IN ('pending', 'approved', 'rejected')",
            name="ck_org_access_request_status",
        ),
        Index("ix_org_access_requests_org_status", "organization_id", "status"),
        Index("ix_org_access_requests_user", "requester_user_id"),
    )

    organization_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    requester_user_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False
    )
    request_type: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="pending", server_default="pending", nullable=False)
    patient_display_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    patient_dob: Mapped[str | None] = mapped_column(String(32), nullable=True)
    note: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    reviewed_by: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_note: Mapped[str | None] = mapped_column(String(500), nullable=True)


class OperationalNotificationRow(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Persistent DB-backed notification for organization administrators and staff."""

    __tablename__ = "operational_notifications"
    __table_args__ = (
        Index("ix_operational_notifications_recipient", "recipient_user_id", "read_at"),
        Index("ix_operational_notifications_org", "organization_id"),
    )

    organization_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    recipient_user_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False
    )
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(String(1000), nullable=False)
    resource_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    resource_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
