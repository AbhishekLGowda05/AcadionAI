"""
ClassPeriod Model

Defines the period/slot structure for a school within an academic year.
For example: "Period 1" from 08:00 to 08:45, "Lunch Break" from 12:30
to 13:00.

Period types include "academic", "break", "lunch", "assembly", etc.
The ``ordering`` column defines the sequence of periods in a day.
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
    Time,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.modules.core.models.academic_year import AcademicYear
    from app.modules.core.models.school import School


class ClassPeriod(Base):
    """
    Period/slot definition for a school's daily timetable structure.

    Attributes
    ----------
    period_id : int
        Auto-incrementing primary key.
    school_id : int
        FK → ``schools.school_id``.  Multi-tenancy key.
    academic_year_id : int
        FK → ``academic_years.id``.  Year scoping.
    name : str
        Period label, e.g. "Period 1", "Lunch Break".
    start_time : time
        Period start time.
    end_time : time
        Period end time.
    type : str | None
        Period type: "academic", "break", "lunch", "assembly", etc.
    ordering : int
        Sequence number defining the order of periods in a day.
    is_active : bool | None
        Whether this period slot is currently active.
    created_at : datetime | None
        Row creation timestamp.
    """

    __tablename__ = "class_periods"

    __table_args__ = (
        UniqueConstraint(
            "school_id",
            "academic_year_id",
            "ordering",
            name="uq_period_ordering",
        ),
    )

    # ------------------------------------------------------------------
    # Primary key
    # ------------------------------------------------------------------
    period_id: Mapped[int] = mapped_column(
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
        comment="Scopes this period definition to an academic year",
    )

    # ------------------------------------------------------------------
    # Core fields
    # ------------------------------------------------------------------
    name: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        comment="Period label, e.g. 'Period 1', 'Lunch Break'",
    )
    start_time: Mapped[dt.time] = mapped_column(
        Time,
        nullable=False,
        comment="Period start time",
    )
    end_time: Mapped[dt.time] = mapped_column(
        Time,
        nullable=False,
        comment="Period end time",
    )
    type: Mapped[str | None] = mapped_column(
        String(20),
        nullable=True,
        server_default="'academic'",
        comment="Period type: academic, break, lunch, assembly, etc.",
    )
    ordering: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        comment="Sequence number for ordering periods in a day",
    )
    is_active: Mapped[bool | None] = mapped_column(
        Boolean,
        nullable=True,
        server_default="true",
        comment="Whether this period slot is currently active",
    )

    # ------------------------------------------------------------------
    # Timestamps
    # ------------------------------------------------------------------
    created_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        server_default=func.now(),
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

    # ------------------------------------------------------------------
    # Dunder methods
    # ------------------------------------------------------------------
    def __repr__(self) -> str:
        return (
            f"<ClassPeriod(period_id={self.period_id}, "
            f"school_id={self.school_id}, name={self.name!r}, "
            f"ordering={self.ordering})>"
        )