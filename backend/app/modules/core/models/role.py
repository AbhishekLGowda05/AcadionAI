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
"""

from __future__ import annotations

from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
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
