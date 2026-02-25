"""
ClassHistory Model — Student Class Assignment History

Maps to the ``class_history`` table which records every class assignment
or transfer for a student within an academic year.  This table forms an
immutable audit trail of student movements between classes.

Design Decisions
----------------
- **No SoftDeleteMixin** — class history records are immutable audit trails.
  They must never be logically deleted.  If a record is incorrect, a new
  corrected record is created and the old one can have a ``notes`` entry
  explaining the correction.
- **Has SchoolIsolatedMixin** — the database table has a ``school_id``
  column (FK → schools.school_id), confirmed in ``database.txt``.

Tenant Isolation Strategy
-------------------------
The ``class_history`` table has a direct ``school_id`` column.
Multi-tenancy is enforced via ``SchoolIsolatedMixin`` at the ORM level
and Supabase RLS at the database level.
"""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.core.mixins import SchoolIsolatedMixin

if TYPE_CHECKING:
    from app.modules.student_management.models.student import Student


class ClassHistory(Base, SchoolIsolatedMixin):
    """
    Immutable record of a student's class assignment or transfer.

    One record is created each time a student is assigned to or moved
    between classes.  The ``is_current`` flag marks the student's active
    class assignment; older records have ``is_current = False``.

    This table is append-only from the application perspective.
    Service layer enforces that existing records are never updated or
    deleted — only new records are inserted.

    Attributes
    ----------
    id : int
        Auto-incrementing BIGINT primary key.
    student_id : int
        FK → ``students.student_id``.  NOT NULL.
    class_id : int
        FK → ``classes.class_id``.  The class the student was assigned to.
        NOT NULL.
    academic_year_id : int
        FK → ``academic_years.id``.  The academic year of this assignment.
        NOT NULL.
    school_id : int
        FK → ``schools.school_id``.  Tenant isolation key
        (via SchoolIsolatedMixin).
    moved_from_class_id : int | None
        FK → ``classes.class_id``.  The class the student moved from
        (NULL for initial assignment).
    moved_at : datetime | None
        Timestamp when the class change occurred.  Default: now().
    reason : str | None
        Reason for the class change (e.g. 'promoted', 'section_transfer',
        'stream_change').
    notes : str | None
        Admin notes about the class change.
    is_current : bool | None
        Whether this is the student's current class assignment.
        Default: True.  Previous assignments are set to False.
    created_by : UUID | None
        FK → ``profiles.user_id``.  Admin who performed the action.
    """

    __tablename__ = "class_history"

    __table_args__ = (
        Index("ix_class_history_student_id", "student_id"),
        Index("ix_class_history_class_id", "class_id"),
        Index("ix_class_history_academic_year_id", "academic_year_id"),
        Index("ix_class_history_school_id", "school_id"),
        {
            "comment": (
                "Immutable class assignment audit trail. One record per class "
                "assignment or transfer. Never soft-deleted. "
                "Service layer enforces append-only writes."
            ),
        },
    )

    # ------------------------------------------------------------------
    # Primary key
    # ------------------------------------------------------------------
    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True,
        comment="Auto-incrementing BIGINT primary key",
    )

    # ------------------------------------------------------------------
    # Student link
    # ------------------------------------------------------------------
    student_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("students.student_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="FK → students.student_id — the student being assigned",
    )

    # ------------------------------------------------------------------
    # Class assignment
    # ------------------------------------------------------------------
    class_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("classes.class_id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
        comment="FK → classes.class_id — the class the student was assigned to",
    )
    academic_year_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("academic_years.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
        comment="FK → academic_years.id — the academic year of this assignment",
    )

    # ------------------------------------------------------------------
    # school_id is inherited from SchoolIsolatedMixin
    # ------------------------------------------------------------------

    # ------------------------------------------------------------------
    # Transfer details
    # ------------------------------------------------------------------
    moved_from_class_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("classes.class_id", ondelete="SET NULL"),
        nullable=True,
        comment="FK → classes.class_id — class the student moved from (NULL for initial assignment)",
    )
    moved_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        server_default=func.now(),
        comment="Timestamp when the class change occurred",
    )
    reason: Mapped[str | None] = mapped_column(
        String,
        nullable=True,
        comment="Reason for the class change (e.g. promoted, section_transfer, stream_change)",
    )
    notes: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="Admin notes about the class change",
    )
    is_current: Mapped[bool | None] = mapped_column(
        Boolean,
        nullable=True,
        server_default="true",
        comment="Whether this is the student's current class assignment",
    )

    # ------------------------------------------------------------------
    # Created by
    # ------------------------------------------------------------------
    created_by: Mapped[str | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("profiles.user_id", ondelete="SET NULL"),
        nullable=True,
        comment="FK → profiles.user_id — admin who performed the class assignment",
    )

    # ------------------------------------------------------------------
    # Relationships
    # ------------------------------------------------------------------
    student: Mapped["Student"] = relationship(
        "Student",
        back_populates="class_history",
        lazy="joined",
    )

    # ------------------------------------------------------------------
    # Dunder methods
    # ------------------------------------------------------------------
    def __repr__(self) -> str:
        return (
            f"<ClassHistory(id={self.id}, student_id={self.student_id}, "
            f"class_id={self.class_id}, academic_year_id={self.academic_year_id}, "
            f"is_current={self.is_current})>"
        )
