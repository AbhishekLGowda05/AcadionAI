"""
Teacher, TeacherSubject & EmploymentStatus Models

Core HR models for staff identity and subject assignments.

Tables
------
- ``employment_statuses`` — lookup table for employment status values
- ``teachers`` — master teacher / staff record (soft-deletable)
- ``teacher_subjects`` — many-to-many link between teachers and subjects
"""

from __future__ import annotations

import datetime as dt
import uuid

from sqlalchemy import (
    UUID as SA_UUID,
    Boolean,
    Date,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import ENUM as PG_ENUM, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.mixins import SchoolIsolatedMixin, SoftDeleteMixin, TimestampMixin
from app.db.base import Base

# ── PostgreSQL ENUM (already exists in DB) ────────────────────────────
proficiency_level = PG_ENUM(
    "beginner",
    "intermediate",
    "advanced",
    "expert",
    name="proficiency_level",
    create_type=False,
)


# ======================================================================
# EmploymentStatus
# ======================================================================

class EmploymentStatus(Base, SchoolIsolatedMixin):
    """Lookup table for employment status values (e.g. Full-time, Probation)."""

    __tablename__ = "employment_statuses"

    # PK
    status_id: Mapped[int] = mapped_column(
        Integer, primary_key=True, autoincrement=True,
    )

    # Columns
    status_name: Mapped[str] = mapped_column(String, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool | None] = mapped_column(Boolean, default=True)

    def __repr__(self) -> str:
        return f"<EmploymentStatus id={self.status_id} name={self.status_name!r} school={self.school_id}>"


# ======================================================================
# Teacher
# ======================================================================

class Teacher(Base, SchoolIsolatedMixin, TimestampMixin, SoftDeleteMixin):
    """
    Master teacher / staff record.

    Uses ``SoftDeleteMixin`` — teachers are never hard-deleted.
    ``user_id`` links to the ``profiles`` table (cross-module, string FK only).
    """

    __tablename__ = "teachers"

    __table_args__ = (
        Index("ix_teachers_school_active", "school_id", "is_active"),
        Index("ix_teachers_user_id", "user_id"),
    )

    # PK
    teacher_id: Mapped[int] = mapped_column(
        Integer, primary_key=True, autoincrement=True,
    )

    # Cross-module FK — string only, no relationship
    user_id: Mapped[uuid.UUID] = mapped_column(
        SA_UUID(as_uuid=True),
        ForeignKey("profiles.user_id"),
        nullable=False,
        unique=True,
    )

    # FK → employment_statuses (intra-module)
    employment_status_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("employment_statuses.status_id"),
        nullable=True,
    )

    # Columns
    employee_id: Mapped[str | None] = mapped_column(String, nullable=True)
    hire_date: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    department: Mapped[str | None] = mapped_column(String, nullable=True)
    designation: Mapped[str | None] = mapped_column(String, nullable=True)
    subject_specialization: Mapped[str | None] = mapped_column(String, nullable=True)
    years_of_experience: Mapped[int | None] = mapped_column(Integer, nullable=True)
    qualifications: Mapped[list] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb"),
    )
    certifications: Mapped[list] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb"),
    )
    is_certified: Mapped[bool | None] = mapped_column(Boolean, default=False)
    bio: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool | None] = mapped_column(Boolean, default=True)

    # ── Intra-module relationships ────────────────────────────────────
    subjects: Mapped[list["TeacherSubject"]] = relationship(
        "TeacherSubject",
        back_populates="teacher",
        lazy="selectin",
        cascade="all, delete-orphan",
    )

    employment_status: Mapped["EmploymentStatus | None"] = relationship(
        "EmploymentStatus",
        lazy="joined",
    )

    def __repr__(self) -> str:
        return f"<Teacher id={self.teacher_id} school={self.school_id}>"


# ======================================================================
# TeacherSubject
# ======================================================================

class TeacherSubject(Base, TimestampMixin):
    """
    Link between a teacher and a subject they teach.

    ``subject_id`` is a cross-module FK to ``subjects.subject_id``
    (academic module) — string FK only, no Python import or relationship.
    """

    __tablename__ = "teacher_subjects"

    # PK
    id: Mapped[int] = mapped_column(
        Integer, primary_key=True, autoincrement=True,
    )

    # FK → teachers (intra-module)
    teacher_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("teachers.teacher_id"),
        nullable=False,
    )

    # Cross-module FK — string only, no relationship
    subject_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("subjects.subject_id"),
        nullable=False,
    )

    # Columns
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    proficiency_level: Mapped[str] = mapped_column(
        proficiency_level,
        nullable=False,
        server_default="intermediate",
    )
    years_teaching_subject: Mapped[int | None] = mapped_column(Integer, default=0)
    certification_number: Mapped[str | None] = mapped_column(String, nullable=True)

    # ── Intra-module relationship ─────────────────────────────────────
    teacher: Mapped["Teacher"] = relationship(
        "Teacher",
        back_populates="subjects",
        lazy="joined",
    )

    def __repr__(self) -> str:
        return f"<TeacherSubject id={self.id} teacher={self.teacher_id} subject={self.subject_id}>"
