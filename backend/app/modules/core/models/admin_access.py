"""
Admin School Access Model

Maps to ``admin_school_access`` — grants super-admins cross-school access.

A super-admin may need to manage multiple schools.  This table records which
schools a given admin user can access, who granted the access, and when.
"""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, Integer, func
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.modules.core.models.profile import Profile
    from app.modules.core.models.school import School


class AdminSchoolAccess(Base):
    """
    Records cross-school access grants for admin users.

    Attributes
    ----------
    access_id : int
        Auto-incrementing primary key.
    user_id : UUID
        FK → ``profiles.user_id`` — the admin receiving access.
    school_id : int
        FK → ``schools.school_id`` — the school being accessed.
    granted_at : datetime
        When access was granted.
    granted_by : UUID | None
        FK → ``profiles.user_id`` — who granted the access.
    """

    __tablename__ = "admin_school_access"

    access_id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("profiles.user_id"),
        nullable=False,
        index=True,
    )
    school_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("schools.school_id"),
        nullable=False,
        index=True,
    )
    granted_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    granted_by: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("profiles.user_id"),
        nullable=True,
    )

    # ------------------------------------------------------------------
    # Relationships
    # ------------------------------------------------------------------
    user: Mapped[Profile] = relationship(
        "Profile",
        back_populates="admin_accesses",
        foreign_keys=[user_id],
        lazy="noload",
    )
    school: Mapped[School] = relationship(
        "School",
        back_populates="admin_accesses",
        lazy="noload",
    )

    def __repr__(self) -> str:
        return (
            f"<AdminSchoolAccess(access_id={self.access_id}, "
            f"user_id={self.user_id}, school_id={self.school_id})>"
        )
