"""PUC Calendar Event model — controls holidays and special days."""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.modules.puc.models.db_enums import PUC_CALENDAR_EVENT_TYPE_DB

if TYPE_CHECKING:
    from app.modules.academic.models.academic_year import AcademicYear
    from app.modules.core.models.school import School


class PucCalendarEvent(Base):
    """Represents a school calendar event (holiday, partial day, or special day).

    Used by session generation to skip full-day holidays automatically.
    One event_type per (school_id, event_date) — unique constraint prevents
    duplicate holiday entries for the same date.
    """

    __tablename__ = "puc_calendar_events"
    __table_args__ = (
        UniqueConstraint(
            "school_id",
            "event_date",
            "event_type",
            name="uq_puc_cal_school_date_type",
        ),
        Index("idx_puc_cal_school_year", "school_id", "academic_year_id"),
        Index("idx_puc_cal_school_date", "school_id", "event_date"),
    )

    event_id: Mapped[int] = mapped_column(
        BigInteger, primary_key=True, autoincrement=True,
    )
    school_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("schools.school_id", ondelete="CASCADE"),
        nullable=False,
    )
    academic_year_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("academic_years.id", ondelete="CASCADE"),
        nullable=False,
    )
    event_date: Mapped[dt.date] = mapped_column(Date, nullable=False)
    event_type: Mapped[str] = mapped_column(
        PUC_CALENDAR_EVENT_TYPE_DB, nullable=False, server_default="holiday",
    )
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="true",
    )
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(),
    )
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    school: Mapped[School] = relationship("School", lazy="noload")
    academic_year: Mapped[AcademicYear] = relationship("AcademicYear", lazy="noload")

    def __repr__(self) -> str:
        return (
            f"<PucCalendarEvent(event_id={self.event_id}, "
            f"event_date={self.event_date}, event_type={self.event_type})>"
        )


__all__ = ["PucCalendarEvent"]
