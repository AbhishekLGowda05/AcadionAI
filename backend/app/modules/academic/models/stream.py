"""
Stream Model

Represents an academic stream within a school (e.g. Science, Commerce, Arts,
Humanities).  Streams are used in higher grades (11–12) to group subjects
and classes.

Streams are school-scoped and identified by a unique ``code`` per school.
"""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.modules.core.models.school import School


class Stream(Base):
    """
    Academic stream definition.

    Attributes
    ----------
    id : int
        Auto-incrementing primary key.
    school_id : int
        FK → ``schools.school_id``.  Multi-tenancy key.
    code : str | None
        Short code, e.g. "SCI", "COM", "ARTS".  Unique per school.
    name : str
        Human-readable label, e.g. "Science".
    description : str | None
        Optional long description.
    is_active : bool | None
        Soft-active flag.
    created_at : datetime | None
        Row creation timestamp.
    updated_at : datetime | None
        Last modification timestamp.
    """

    __tablename__ = "streams"

    __table_args__ = (
        UniqueConstraint("school_id", "code", name="uq_school_stream_code"),
    )

    # ------------------------------------------------------------------
    # Primary key
    # ------------------------------------------------------------------
    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )

    # ------------------------------------------------------------------
    # Multi-tenancy
    # ------------------------------------------------------------------
    school_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("schools.school_id"),
        nullable=False,
        index=True,
        comment="Tenant isolation key",
    )

    # ------------------------------------------------------------------
    # Core fields
    # ------------------------------------------------------------------
    code: Mapped[str | None] = mapped_column(
        String(20),
        nullable=True,
        comment="Short code, e.g. 'SCI', 'COM'. Unique per school.",
    )
    name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        comment="Human-readable stream name, e.g. 'Science'",
    )
    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="Optional long description",
    )
    is_active: Mapped[bool | None] = mapped_column(
        Boolean,
        nullable=True,
        server_default="true",
        comment="Whether this stream is currently active",
    )

    # ------------------------------------------------------------------
    # Timestamps
    # ------------------------------------------------------------------
    created_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        server_default=func.now(),
    )
    updated_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        server_default=func.now(),
        onupdate=func.now(),
    )

    # ------------------------------------------------------------------
    # Relationships
    # ------------------------------------------------------------------
    school: Mapped[School] = relationship(
        "School",
        lazy="noload",
    )

    # ------------------------------------------------------------------
    # Dunder methods
    # ------------------------------------------------------------------
    def __repr__(self) -> str:
        return (
            f"<Stream(id={self.id}, school_id={self.school_id}, "
            f"code={self.code!r}, name={self.name!r})>"
        )