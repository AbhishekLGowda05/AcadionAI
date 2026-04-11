"""
Academic Year Model

Represents a school's academic year (e.g. "2025–2026").  Every academic
operation — attendance, exams, fees, timetables — is scoped to an academic
year.

Only one academic year per school should be ``is_active = True`` at any
given time; the application layer enforces this invariant.
"""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING, Any

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.modules.communication.models.announcement import Announcement
    from app.modules.communication.models.ticket import Ticket
    from app.modules.communication.models.ticket_sequence import TicketNumberSequence
    from app.modules.core.models.school import School


class AcademicYear(Base):
    """
    Defines a school's academic year.

    Attributes
    ----------
    id : int
        Auto-incrementing primary key.
    school_id : int
        FK → ``schools.school_id``.  Multi-tenancy key.
    name : str
        Human-readable label, e.g. "2025–2026".
    start_date : date
        First day of the academic year.
    end_date : date
        Last day of the academic year.
    is_active : bool
        Whether this is the current active year for the school.
    meta_data : dict
        Arbitrary metadata (term dates, holidays, etc.).
    created_at : datetime
        Row creation timestamp.
    """

    __tablename__ = "academic_years"

    __table_args__ = (
        UniqueConstraint("school_id", "name", name="uq_school_academic_year"),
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
    name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        comment="Human-readable year label, e.g. '2025–2026'",
    )
    start_date: Mapped[dt.date] = mapped_column(
        Date,
        nullable=False,
        comment="First day of the academic year",
    )
    end_date: Mapped[dt.date] = mapped_column(
        Date,
        nullable=False,
        comment="Last day of the academic year",
    )
    is_active: Mapped[bool | None] = mapped_column(
        Boolean,
        nullable=True,
        server_default="true",
        comment="Only one year per school should be active at a time",
    )
    meta_data: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB,
        nullable=True,
        server_default="{}",
        comment="Arbitrary metadata (term structure, holidays, etc.)",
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
        back_populates="academic_years",
        lazy="noload",
    )

    announcements: Mapped[list["Announcement"]] = relationship(
        "Announcement",
        foreign_keys="[Announcement.academic_year_id]",
        back_populates="academic_year",
        lazy="selectin",
    )
    tickets: Mapped[list["Ticket"]] = relationship(
        "Ticket",
        foreign_keys="[Ticket.academic_year_id]",
        back_populates="academic_year",
        lazy="selectin",
    )
    ticket_number_sequences: Mapped[list["TicketNumberSequence"]] = relationship(
        "TicketNumberSequence",
        foreign_keys="[TicketNumberSequence.academic_year_id]",
        back_populates="academic_year",
        lazy="selectin",
    )

    # ------------------------------------------------------------------
    # Dunder methods
    # ------------------------------------------------------------------
    def __repr__(self) -> str:
        return (
            f"<AcademicYear(id={self.id}, school_id={self.school_id}, "
            f"name={self.name!r}, is_active={self.is_active})>"
        )
