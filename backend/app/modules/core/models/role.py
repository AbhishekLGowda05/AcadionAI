"""
Role & UserRole Models — RBAC Foundation

``Role`` (maps to ``roles_definition``) defines the set of system roles
(super_admin, admin, teacher, parent, student, etc.).

``UserRole`` (maps to ``user_roles``) is the many-to-many join table
linking profiles to their assigned roles.

Design notes:
- ``Role`` is a global table — NOT school-scoped.  Roles are defined
  once for the platform.
- ``UserRole`` has a composite primary key (user_id, role_id).
- ``is_system_role`` marks built-in roles that cannot be deleted.
"""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING, Any
from uuid import UUID

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.modules.core.models.profile import Profile


class Role(Base):
    """
    Defines a platform-wide role (e.g. ``super_admin``, ``teacher``).

    Attributes
    ----------
    role_id : int
        Auto-incrementing primary key.
    role_name : str
        Unique, CHECK-constrained role identifier.
    description : str | None
        Human-readable description.
    permissions : list[dict]
        JSON array of permission grants.
    is_system_role : bool
        Whether this is a built-in role (cannot be deleted).
    created_at : datetime
        Row creation timestamp.
    """

    __tablename__ = "roles_definition"

    role_id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )
    role_name: Mapped[str] = mapped_column(
        String,
        nullable=False,
        unique=True,
        comment=(
            "CHECK: super_admin | admin | teacher | parent | student | "
            "front_office | accountant | librarian | transport_admin"
        ),
    )
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    permissions: Mapped[list[Any]] = mapped_column(
        JSONB,
        nullable=False,
        server_default="[]",
        comment="JSON array of permission grants",
    )
    is_system_role: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default="false",
        comment="Built-in roles cannot be deleted",
    )
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    # ------------------------------------------------------------------
    # Relationships
    # ------------------------------------------------------------------
    user_roles: Mapped[list[UserRole]] = relationship(
        "UserRole",
        back_populates="role",
        lazy="noload",
    )

    def __repr__(self) -> str:
        return f"<Role(role_id={self.role_id}, role_name={self.role_name!r})>"


class UserRole(Base):
    """
    Associates a user (profile) with a role.

    Composite PK: (user_id, role_id).

    Attributes
    ----------
    user_id : UUID
        FK → ``profiles.user_id``.
    role_id : int
        FK → ``roles_definition.role_id``.
    assigned_at : datetime
        When the role was assigned.
    assigned_by : UUID | None
        FK → ``profiles.user_id`` — who assigned it.
    """

    __tablename__ = "user_roles"

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("profiles.user_id"),
        primary_key=True,
    )
    role_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("roles_definition.role_id"),
        primary_key=True,
    )
    assigned_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    assigned_by: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("profiles.user_id"),
        nullable=True,
    )

    # ------------------------------------------------------------------
    # Relationships
    # ------------------------------------------------------------------
    user: Mapped[Profile] = relationship(
        "Profile",
        back_populates="user_roles",
        foreign_keys=[user_id],
        lazy="noload",
    )
    role: Mapped[Role] = relationship(
        "Role",
        back_populates="user_roles",
        lazy="selectin",
    )

    def __repr__(self) -> str:
        return f"<UserRole(user_id={self.user_id}, role_id={self.role_id})>"
