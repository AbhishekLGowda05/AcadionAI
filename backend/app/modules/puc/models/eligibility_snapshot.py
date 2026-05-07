"""Frozen board exam eligibility snapshot at registration time."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    Text,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.modules.academic.models.subjects import Subject
    from app.modules.core.models.academic_year import AcademicYear
    from app.modules.core.models.school import School
    from app.modules.student_management.models.student import Student


class PucEligibilitySnapshot(Base):
    __tablename__ = "puc_eligibility_snapshots"
    __table_args__ = (
        CheckConstraint(
            "theory_attendance_pct BETWEEN 0 AND 100",
            name="chk_puc_es_theory_pct",
        ),
        CheckConstraint(
            "practical_attendance_pct IS NULL OR "
            "(practical_attendance_pct BETWEEN 0 AND 100)",
            name="chk_puc_es_practical_pct",
        ),
        CheckConstraint(
            "attended_theory_sessions <= total_theory_sessions",
            name="chk_puc_es_attended_theory",
        ),
        CheckConstraint(
            "attended_practical_sessions IS NULL OR total_practical_sessions IS NULL OR "
            "attended_practical_sessions <= total_practical_sessions",
            name="chk_puc_es_attended_practical",
        ),
        Index("idx_puc_es_student_year", "student_id", "academic_year_id"),
        Index("idx_puc_es_school_year", "school_id", "academic_year_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    school_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("schools.school_id", ondelete="CASCADE"),
        nullable=False,
    )
    student_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("students.student_id", ondelete="CASCADE"),
        nullable=False,
    )
    academic_year_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("academic_years.id", ondelete="CASCADE"),
        nullable=False,
    )
    subject_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("subjects.subject_id", ondelete="RESTRICT"),
        nullable=False,
    )
    snapshot_date: Mapped[dt.date] = mapped_column(
        Date, nullable=False, server_default=text("CURRENT_DATE"),
    )
    total_theory_sessions: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default="0",
    )
    attended_theory_sessions: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default="0",
    )
    theory_attendance_pct: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, server_default="0",
    )
    total_practical_sessions: Mapped[int | None] = mapped_column(Integer, nullable=True)
    attended_practical_sessions: Mapped[int | None] = mapped_column(
        Integer, nullable=True,
    )
    practical_attendance_pct: Mapped[Decimal | None] = mapped_column(
        Numeric(5, 2), nullable=True,
    )
    ia_marks_frozen: Mapped[Decimal | None] = mapped_column(
        Numeric(5, 2), nullable=True,
    )
    is_eligible: Mapped[bool] = mapped_column(Boolean, nullable=False)
    ineligibility_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(),
    )

    school: Mapped[School] = relationship("School", lazy="noload")
    academic_year: Mapped[AcademicYear] = relationship(
        "AcademicYear",
        lazy="noload",
    )
    student: Mapped[Student] = relationship("Student", lazy="noload")
    subject: Mapped[Subject] = relationship("Subject", lazy="noload")

    def __repr__(self) -> str:
        return (
            f"<PucEligibilitySnapshot(id={self.id}, student_id={self.student_id}, "
            f"is_eligible={self.is_eligible})>"
        )


__all__ = ["PucEligibilitySnapshot"]
