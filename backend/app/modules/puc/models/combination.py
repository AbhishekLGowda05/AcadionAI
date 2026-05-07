"""PUC sanctioned subject combination (per school, per academic year)."""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.modules.academic.models.stream import Stream
    from app.modules.core.models.academic_year import AcademicYear
    from app.modules.core.models.school import School
    from app.modules.puc.models.combination_subject import PucCombinationSubject
    from app.modules.puc.models.student_subject import PucStudentSubject


class PucCombination(Base):
    __tablename__ = "puc_combinations"
    __table_args__ = (
        UniqueConstraint(
            "school_id",
            "academic_year_id",
            "code",
            name="uq_puc_combination_code",
        ),
        Index("idx_puc_comb_school_year", "school_id", "academic_year_id"),
        Index("idx_puc_comb_stream", "stream_id"),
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
    stream_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("streams.id", ondelete="RESTRICT"),
        nullable=False,
    )
    code: Mapped[str] = mapped_column(String(10), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    is_sanctioned: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="true",
    )
    max_students: Mapped[int | None] = mapped_column(Integer, nullable=True)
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
    stream: Mapped[Stream] = relationship("Stream", lazy="noload")
    academic_year: Mapped[AcademicYear] = relationship(
        "AcademicYear",
        lazy="noload",
    )
    combination_subjects: Mapped[list[PucCombinationSubject]] = relationship(
        "PucCombinationSubject",
        back_populates="combination",
        cascade="all, delete-orphan",
        lazy="noload",
    )
    student_subjects: Mapped[list[PucStudentSubject]] = relationship(
        "PucStudentSubject",
        back_populates="combination",
        cascade="all, delete-orphan",
        lazy="noload",
    )

    def __repr__(self) -> str:
        return (
            f"<PucCombination(id={self.id}, school_id={self.school_id}, "
            f"code={self.code!r})>"
        )


__all__ = ["PucCombination"]
