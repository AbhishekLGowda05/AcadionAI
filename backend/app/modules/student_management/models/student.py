"""
Student Model — Core Student Identity Record

Maps to the ``students`` table which stores the core identity and enrollment
data for every student in the system.

Tenant Isolation Strategy
-------------------------
The ``students`` table has a direct ``school_id`` column (FK → schools.school_id).
Multi-tenancy is enforced via ``SchoolIsolatedMixin`` at the ORM level and
Supabase RLS at the database level.

Additionally, ``user_id`` (FK → profiles.user_id) links the student to their
Supabase Auth account and profile, providing a secondary isolation chain:
``students.user_id → profiles.user_id → profiles.school_id``.

Note on Cross-Module References
---------------------------------
The academic module references the ``students`` table via string-based
ForeignKey constraints (e.g. ``ForeignKey("students.student_id")``) and
does NOT import this model directly, avoiding circular imports.
"""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    Date,
    Enum as SAEnum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.core.mixins import SchoolIsolatedMixin, TimestampMixin

if TYPE_CHECKING:
    from app.modules.communication.models.ticket import Ticket
    from app.modules.student_management.models.student_contact import StudentContact
    from app.modules.student_management.models.student_document import StudentDocument
    from app.modules.student_management.models.student_measurement import StudentMeasurement
    from app.modules.student_management.models.class_history import ClassHistory
    from app.modules.student_management.models.student_achievement import StudentAchievement


class Student(Base, SchoolIsolatedMixin, TimestampMixin):
    """
    Core student identity record.

    Each row represents one student enrolled (or previously enrolled) in a
    school.  Personal details (first_name, last_name, gender, date_of_birth,
    address, etc.) live on the linked ``profiles`` table — this table stores
    enrollment and academic metadata only.

    Attributes
    ----------
    student_id : int
        Auto-incrementing primary key.
    user_id : UUID
        FK → ``profiles.user_id`` (which is also ``auth.users.id``).
        NOT NULL and UNIQUE — one auth account maps to one student.
    school_id : int
        FK → ``schools.school_id``.  Tenant isolation key (via SchoolIsolatedMixin).
    current_class_id : int | None
        FK → ``classes.class_id``.  The student's currently assigned class.
    proctor_teacher_id : int | None
        FK → ``teachers.teacher_id``.  Assigned proctor/mentor teacher.
    admission_number : str | None
        School-scoped admission number.  Uniqueness per-school enforced by
        service layer (not a global DB UNIQUE constraint).
    roll_number : str | None
        Current roll number within the class.
    enrollment_date : date | None
        Date of first enrollment.
    admission_class : int | None
        Grade level at which the student was first admitted.
    previous_school : str | None
        Name of the school the student transferred from (if applicable).
    academic_status : str
        PostgreSQL ENUM (``academic_status``): active, inactive,
        graduated, transferred, expelled, suspended, on_leave.  Default: 'active'.
    blood_group : str | None
        Blood group (e.g. 'A+', 'O-').
    allergies : str | None
        Known allergies — free text for medical reference.
    medical_conditions : str | None
        Chronic or notable medical conditions.
    special_needs : str | None
        Any special educational or physical needs.
    notes : str | None
        General admin notes about the student.
    is_active : bool | None
        Whether the student record is currently active.  Default: True.
    """

    __tablename__ = "students"

    __table_args__ = (
        Index("ix_students_user_id", "user_id"),
        Index("ix_students_current_class_id", "current_class_id"),
        Index("ix_students_school_id", "school_id"),
        {
            "comment": (
                "Core student identity and enrollment record. "
                "Personal details (name, DOB, address) live on profiles. "
                "Tenant isolation via school_id FK."
            )
        },
    )

    # ------------------------------------------------------------------
    # Primary key
    # ------------------------------------------------------------------
    student_id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
        comment="Auto-incrementing primary key",
    )

    # ------------------------------------------------------------------
    # Auth link
    # ------------------------------------------------------------------
    user_id: Mapped[str] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("profiles.user_id"),
        nullable=False,
        unique=True,
        index=True,
        comment="FK → profiles.user_id / auth.users.id — one account per student",
    )

    # ------------------------------------------------------------------
    # school_id is inherited from SchoolIsolatedMixin
    # ------------------------------------------------------------------

    # ------------------------------------------------------------------
    # Class & teacher assignment
    # ------------------------------------------------------------------
    current_class_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("classes.class_id"),
        nullable=True,
        index=True,
        comment="FK → classes.class_id — currently assigned class",
    )
    proctor_teacher_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("teachers.teacher_id"),
        nullable=True,
        comment="FK → teachers.teacher_id — assigned proctor/mentor teacher",
    )

    # ------------------------------------------------------------------
    # Enrollment details
    # ------------------------------------------------------------------
    admission_number: Mapped[str | None] = mapped_column(
        String,
        nullable=True,
        comment="School-scoped admission number; uniqueness enforced by service layer",
    )
    roll_number: Mapped[str | None] = mapped_column(
        String,
        nullable=True,
        comment="Current roll number within the class",
    )
    enrollment_date: Mapped[dt.date | None] = mapped_column(
        Date,
        nullable=True,
        comment="Date of first enrollment",
    )
    admission_class: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
        comment="Grade level at which the student was first admitted",
    )
    previous_school: Mapped[str | None] = mapped_column(
        String,
        nullable=True,
        comment="Name of previous school (transfer students)",
    )

    # ------------------------------------------------------------------
    # Status
    # ------------------------------------------------------------------
    academic_status: Mapped[str | None] = mapped_column(
        SAEnum(
            "active", "inactive", "graduated", "transferred",
            "expelled", "suspended", "on_leave",
            name="academic_status",
            create_type=False,
        ),
        nullable=True,
        server_default="active",
        comment=(
            "PostgreSQL ENUM: active, inactive, graduated, transferred, "
            "expelled, suspended, on_leave. Default: 'active'"
        ),
    )

    # ------------------------------------------------------------------
    # Medical / health
    # ------------------------------------------------------------------
    blood_group: Mapped[str | None] = mapped_column(
        String,
        nullable=True,
        comment="Blood group, e.g. 'A+', 'O-'",
    )
    allergies: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="Known allergies — free text for medical reference",
    )
    medical_conditions: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="Chronic or notable medical conditions",
    )
    special_needs: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="Any special educational or physical needs",
    )

    # ------------------------------------------------------------------
    # Administrative
    # ------------------------------------------------------------------
    notes: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="General admin notes about the student",
    )
    is_active: Mapped[bool | None] = mapped_column(
        Boolean,
        nullable=True,
        server_default="true",
        comment="Whether the student record is currently active",
    )

    # ------------------------------------------------------------------
    # Timestamps — inherited from TimestampMixin:
    #   created_at: Mapped[dt.datetime]
    #   updated_at: Mapped[dt.datetime]
    # ------------------------------------------------------------------

    # ------------------------------------------------------------------
    # Relationships — children owned by this module
    # ------------------------------------------------------------------

    # To StudentContact (owned child — cascade delete)
    contacts: Mapped[list["StudentContact"]] = relationship(
        "StudentContact",
        back_populates="student",
        lazy="selectin",
        cascade="all, delete-orphan",
        order_by="StudentContact.is_primary_contact.desc()",
    )

    # To StudentDocument (owned child — cascade delete)
    documents: Mapped[list["StudentDocument"]] = relationship(
        "StudentDocument",
        back_populates="student",
        lazy="noload",
        cascade="all, delete-orphan",
    )

    # To StudentMeasurement (owned child — cascade delete)
    measurements: Mapped[list["StudentMeasurement"]] = relationship(
        "StudentMeasurement",
        back_populates="student",
        lazy="noload",
        cascade="all, delete-orphan",
    )

    # To ClassHistory — NO cascade delete (history records are permanent audit trails)
    class_history: Mapped[list["ClassHistory"]] = relationship(
        "ClassHistory",
        back_populates="student",
        lazy="noload",
    )

    # To StudentAchievement (owned child — no cascade delete, achievements are records)
    achievements: Mapped[list["StudentAchievement"]] = relationship(
        "StudentAchievement",
        back_populates="student",
        lazy="noload",
    )

    tickets: Mapped[list["Ticket"]] = relationship(
        "Ticket",
        foreign_keys="[Ticket.student_id]",
        back_populates="student",
        lazy="selectin",
    )

    # ------------------------------------------------------------------
    # Dunder methods
    # ------------------------------------------------------------------
    def __repr__(self) -> str:
        return (
            f"<Student(student_id={self.student_id}, user_id={self.user_id}, "
            f"school_id={self.school_id}, academic_status={self.academic_status!r})>"
        )
