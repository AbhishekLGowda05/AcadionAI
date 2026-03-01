"""
StudentMeasurement Model — Student Uniform / Body Measurements

Maps to the ``student_measurements`` table which stores uniform sizing
data for students (shirt, trouser/skirt, and shoe sizes).

This is a **uniform sizing** table, not a health/medical measurements table.
Each student has at most one active measurement record (enforced by the
UNIQUE constraint on ``student_id``).

Tenant Isolation Strategy
-------------------------
The ``student_measurements`` table has a direct ``school_id`` column
(FK → schools.school_id).  Multi-tenancy is enforced via
``SchoolIsolatedMixin`` at the ORM level and Supabase RLS at the DB level.
"""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING

from sqlalchemy import (
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.core.mixins import SchoolIsolatedMixin

if TYPE_CHECKING:
    from app.modules.student_management.models.student import Student


class StudentMeasurement(Base, SchoolIsolatedMixin):
    """
    Uniform sizing / body measurements for a student.

    Each student has at most one measurement record (UNIQUE on student_id).
    When measurements are updated, the existing record is modified in place.

    Attributes
    ----------
    id : int
        Auto-incrementing primary key.
    school_id : int
        FK → ``schools.school_id``.  Tenant isolation key
        (via SchoolIsolatedMixin).
    student_id : int
        FK → ``students.student_id``.  NOT NULL, UNIQUE — one record
        per student.
    shirt_size : str | None
        Shirt size (e.g. 'S', 'M', 'L', '32', etc.).
    trouser_skirt_size : str | None
        Trouser or skirt size.
    shoe_size : str | None
        Shoe size.
    measured_date : date | None
        Date when measurements were taken.  Default: CURRENT_DATE.
    updated_at : datetime | None
        Last modification timestamp.  Default: now().
    """

    __tablename__ = "student_measurements"

    __table_args__ = (
        Index("ix_student_measurements_student_id", "student_id"),
        Index("ix_student_measurements_school_id", "school_id"),
        {
            "comment": (
                "Uniform sizing / body measurements for students. "
                "One record per student (UNIQUE on student_id). "
                "Tenant isolation via school_id FK."
            ),
        },
    )

    # ------------------------------------------------------------------
    # Primary key
    # ------------------------------------------------------------------
    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
        comment="Auto-incrementing primary key",
    )

    # ------------------------------------------------------------------
    # school_id is inherited from SchoolIsolatedMixin
    # ------------------------------------------------------------------

    # ------------------------------------------------------------------
    # Student link
    # ------------------------------------------------------------------
    student_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("students.student_id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
        comment="FK → students.student_id — one measurement record per student (UNIQUE)",
    )

    # ------------------------------------------------------------------
    # Sizing data
    # ------------------------------------------------------------------
    shirt_size: Mapped[str | None] = mapped_column(
        String,
        nullable=True,
        comment="Shirt size (e.g. 'S', 'M', 'L', '32')",
    )
    trouser_skirt_size: Mapped[str | None] = mapped_column(
        String,
        nullable=True,
        comment="Trouser or skirt size",
    )
    shoe_size: Mapped[str | None] = mapped_column(
        String,
        nullable=True,
        comment="Shoe size",
    )

    # ------------------------------------------------------------------
    # Measurement date
    # ------------------------------------------------------------------
    measured_date: Mapped[dt.date | None] = mapped_column(
        Date,
        nullable=True,
        server_default=func.current_date(),
        comment="Date when measurements were taken. Default: CURRENT_DATE",
    )

    # ------------------------------------------------------------------
    # Timestamp
    # ------------------------------------------------------------------
    updated_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        server_default=func.now(),
        onupdate=func.now(),
        comment="Last modification timestamp (UTC, refreshed on every UPDATE)",
    )

    # ------------------------------------------------------------------
    # Relationships
    # ------------------------------------------------------------------
    student: Mapped["Student"] = relationship(
        "Student",
        back_populates="measurements",
        lazy="joined",
    )

    # ------------------------------------------------------------------
    # Dunder methods
    # ------------------------------------------------------------------
    def __repr__(self) -> str:
        return (
            f"<StudentMeasurement(id={self.id}, student_id={self.student_id}, "
            f"measured_date={self.measured_date})>"
        )
