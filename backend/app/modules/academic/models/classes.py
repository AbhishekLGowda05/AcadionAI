"""
Class Model

Represents a class (grade-level + section) within a school's academic year.
For example: "Grade 10 - Section A" in academic year "2025–2026".

Higher grades (11–12) may be linked to a ``stream``.  Each class can have
an assigned class teacher and a room number.

Note: the file is named ``class_.py`` to avoid collision with Python's
built-in ``class`` keyword.
"""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.modules.academic.models.class_subjects import ClassSubject
    from app.modules.academic.models.stream import Stream
    from app.modules.communication.models.announcement import Announcement
    from app.modules.core.models.academic_year import AcademicYear
    from app.modules.core.models.school import School


class Class(Base):
    """
    A class (grade + section) scoped to a school and academic year.

    Attributes
    ----------
    class_id : int
        Auto-incrementing primary key.
    school_id : int
        FK → ``schools.school_id``.  Multi-tenancy key.
    academic_year_id : int
        FK → ``academic_years.id``.  Year scoping.
    grade_level : int
        Numeric grade level (1–12, or 0 for pre-primary).
    section : str
        Section identifier, e.g. "A", "B", "C".
    stream_id : int | None
        FK → ``streams.id``.  Only for grades 11–12.
    class_teacher_id : int | None
        FK → ``teachers.teacher_id``.  Assigned class teacher.
    max_students : int | None
        Maximum student capacity.
    current_strength : int | None
        Current number of enrolled students.
    room_number : str | None
        Physical classroom identifier.
    is_active : bool | None
        Whether this class is currently active.
    created_at : datetime | None
        Row creation timestamp.
    updated_at : datetime | None
        Last modification timestamp.
    """

    __tablename__ = "classes"

    __table_args__ = (
        UniqueConstraint(
            "school_id",
            "academic_year_id",
            "grade_level",
            "section",
            name="uq_class_section",
        ),
    )

    # ------------------------------------------------------------------
    # Primary key
    # ------------------------------------------------------------------
    class_id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )

    # ------------------------------------------------------------------
    # Multi-tenancy & year scoping
    # ------------------------------------------------------------------
    school_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("schools.school_id"),
        nullable=False,
        index=True,
        comment="Tenant isolation key",
    )
    academic_year_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("academic_years.id"),
        nullable=False,
        index=True,
        comment="Scopes this class to an academic year",
    )

    # ------------------------------------------------------------------
    # Core fields
    # ------------------------------------------------------------------
    grade_level: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        comment=(
            "Indian taxonomy: -2=Nursery, -1=LKG, 0=UKG, 1–12=Class 1–12 "
            "(DB: classes_grade_level_check)"
        ),
    )
    section: Mapped[str] = mapped_column(
        String(10),
        nullable=False,
        comment="Section identifier, e.g. 'A', 'B'",
    )
    stream_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("streams.id"),
        nullable=True,
        comment="FK to streams.id — only for grades 11–12",
    )
    class_teacher_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("teachers.teacher_id"),
        nullable=True,
        comment="FK to teachers.teacher_id — assigned class teacher",
    )
    max_students: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
        server_default="40",
        comment="Maximum student capacity",
    )
    current_strength: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
        server_default="0",
        comment="Current number of enrolled students",
    )
    room_number: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True,
        comment="Physical classroom identifier",
    )
    is_active: Mapped[bool | None] = mapped_column(
        Boolean,
        nullable=True,
        server_default="true",
        comment="Whether this class is currently active",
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
    academic_year: Mapped[AcademicYear] = relationship(
        "AcademicYear",
        lazy="noload",
    )
    stream: Mapped[Stream | None] = relationship(
        "Stream",
        lazy="noload",
    )
    class_subjects: Mapped[list[ClassSubject]] = relationship(
        "ClassSubject",
        lazy="noload",
        back_populates="class_",
    )

    announcements: Mapped[list["Announcement"]] = relationship(
        "Announcement",
        foreign_keys="[Announcement.class_id]",
        back_populates="class_",
        lazy="selectin",
    )

    # NOTE: teacher relationship deferred until Teacher model exists
    # in the backend.  The DB FK constraint is still enforced.

    # ------------------------------------------------------------------
    # Dunder methods
    # ------------------------------------------------------------------
    def __repr__(self) -> str:
        return (
            f"<Class(class_id={self.class_id}, school_id={self.school_id}, "
            f"grade_level={self.grade_level}, section={self.section!r})>"
        )