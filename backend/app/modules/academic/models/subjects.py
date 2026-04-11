"""
Subject Model

Represents a school-wide subject definition (e.g. Mathematics, Physics,
English).  Subjects are not year-scoped — they are reusable master data.

Subjects are linked to classes via ``class_subjects`` and to streams via
``stream_subjects``.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.modules.communication.models.announcement import Announcement
    from app.modules.core.models.school import School


class Subject(Base):
    """
    School-wide subject definition.

    Attributes
    ----------
    subject_id : int
        Auto-incrementing primary key.
    school_id : int
        FK → ``schools.school_id``.  Multi-tenancy key.
    name : str
        Subject name, e.g. "Mathematics".
    short_code : str | None
        Short code, e.g. "MATH", "PHY".  Unique per school.
    description : str | None
        Optional long description.
    category : str | None
        Subject category, e.g. "Science", "Language", "Social Studies".
    is_active : bool | None
        Whether this subject is currently offered.
    is_compulsory : bool | None
        Whether this subject is compulsory by default.
    total_periods_per_week : int | None
        Default periods per week allocation.
    credit_hours : Decimal | None
        Credit hours for the subject (higher education use).
    created_at : datetime | None
        Row creation timestamp.
    updated_at : datetime | None
        Last modification timestamp.
    """

    __tablename__ = "subjects"

    __table_args__ = (
        UniqueConstraint("school_id", "short_code", name="uq_school_subject_code"),
    )

    # ------------------------------------------------------------------
    # Primary key
    # ------------------------------------------------------------------
    subject_id: Mapped[int] = mapped_column(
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
    name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        comment="Subject name, e.g. 'Mathematics'",
    )
    short_code: Mapped[str | None] = mapped_column(
        String(20),
        nullable=True,
        comment="Short code, e.g. 'MATH'. Unique per school.",
    )
    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="Optional long description",
    )
    category: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
        comment="Subject category, e.g. 'Science', 'Language'",
    )
    is_active: Mapped[bool | None] = mapped_column(
        Boolean,
        nullable=True,
        server_default="true",
        comment="Whether this subject is currently offered",
    )
    is_compulsory: Mapped[bool | None] = mapped_column(
        Boolean,
        nullable=True,
        server_default="true",
        comment="Whether this subject is compulsory by default",
    )
    total_periods_per_week: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
        comment="Default periods per week allocation",
    )
    credit_hours: Mapped[Decimal | None] = mapped_column(
        Numeric,
        nullable=True,
        comment="Credit hours (higher education use)",
    )
    language_level: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
        comment="1 = first language, 2 = second, 3 = third; NULL for non-language subjects",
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

    announcements: Mapped[list["Announcement"]] = relationship(
        "Announcement",
        foreign_keys="[Announcement.subject_id]",
        back_populates="subject",
        lazy="selectin",
    )

    # ------------------------------------------------------------------
    # Dunder methods
    # ------------------------------------------------------------------
    def __repr__(self) -> str:
        return (
            f"<Subject(subject_id={self.subject_id}, school_id={self.school_id}, "
            f"name={self.name!r}, short_code={self.short_code!r})>"
        )