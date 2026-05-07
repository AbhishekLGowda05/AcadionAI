"""Weekly recurring schedule slots for PUC subject offerings."""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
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
    from app.modules.puc.models.subject_offering import PucSubjectOffering


class PucSchedule(Base):
    __tablename__ = "puc_schedule"
    __table_args__ = (
        UniqueConstraint(
            "school_id",
            "academic_year_id",
            "offering_id",
            "day_of_week",
            "period_number",
            name="uq_puc_schedule_slot",
        ),
        Index("idx_puc_sched_school_day", "school_id", "day_of_week", "period_number"),
        Index("idx_puc_sched_offering", "offering_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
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
    offering_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("puc_subject_offerings.id", ondelete="CASCADE"),
        nullable=False,
    )
    day_of_week: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    period_number: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    start_time: Mapped[dt.time | None] = mapped_column(Time, nullable=True)
    end_time: Mapped[dt.time | None] = mapped_column(Time, nullable=True)
    room_number: Mapped[str | None] = mapped_column(String(50), nullable=True)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="true",
    )
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(),
    )
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(),
        onupdate=func.now(),
    )

    school: Mapped[School] = relationship("School", lazy="noload")
    academic_year: Mapped[AcademicYear] = relationship(
        "AcademicYear",
        lazy="noload",
    )
    offering: Mapped[PucSubjectOffering] = relationship(
        "PucSubjectOffering",
        back_populates="schedule_slots",
        lazy="noload",
    )

    def __repr__(self) -> str:
        return (
            f"<PucSchedule(id={self.id}, offering_id={self.offering_id}, "
            f"day_of_week={self.day_of_week})>"
        )


__all__ = ["PucSchedule"]
