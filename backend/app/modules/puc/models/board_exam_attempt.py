"""Board exam attempt marks (up to 3 per subject per year)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Computed,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    UniqueConstraint,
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


class PucBoardExamAttempt(Base):
    __tablename__ = "puc_board_exam_attempts"
    __table_args__ = (
        UniqueConstraint(
            "school_id",
            "student_id",
            "academic_year_id",
            "subject_id",
            "attempt_number",
            name="uq_puc_bea_attempt",
        ),
        CheckConstraint("puc_year IN (1, 2)", name="chk_puc_bea_puc_year"),
        CheckConstraint(
            "attempt_number BETWEEN 1 AND 3",
            name="chk_puc_bea_attempt_number",
        ),
        CheckConstraint(
            "theory_marks IS NULL OR (theory_marks >= 0 AND theory_marks <= theory_max)",
            name="chk_puc_bea_theory_marks",
        ),
        CheckConstraint(
            "practical_marks IS NULL OR practical_max IS NULL OR "
            "(practical_marks >= 0 AND practical_marks <= practical_max)",
            name="chk_puc_bea_practical_marks",
        ),
        CheckConstraint(
            "ia_marks IS NULL OR (ia_marks >= 0 AND ia_marks <= ia_max)",
            name="chk_puc_bea_ia_marks",
        ),
        Index("idx_puc_bea_student_year", "student_id", "academic_year_id"),
        Index("idx_puc_bea_school_year", "school_id", "academic_year_id"),
        Index(
            "idx_puc_bea_best",
            "student_id",
            "academic_year_id",
            "is_best_attempt",
            postgresql_where=text("is_best_attempt = true"),
        ),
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
    puc_year: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    attempt_number: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    theory_marks: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    theory_max: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, server_default="70",
    )
    practical_marks: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    practical_max: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    ia_marks: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    ia_max: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, server_default="20",
    )
    total_marks: Mapped[Decimal] = mapped_column(
        Numeric(7, 2),
        Computed(
            "COALESCE(theory_marks, 0) + COALESCE(practical_marks, 0) + COALESCE(ia_marks, 0)",
            persisted=True,
        ),
    )
    total_max: Mapped[Decimal] = mapped_column(
        Numeric(7, 2),
        Computed(
            "theory_max + COALESCE(practical_max, 0) + ia_max",
            persisted=True,
        ),
    )
    is_pass: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    result_date: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    hall_ticket_no: Mapped[str | None] = mapped_column(String(50), nullable=True)
    is_best_attempt: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false",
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
    student: Mapped[Student] = relationship("Student", lazy="noload")
    subject: Mapped[Subject] = relationship("Subject", lazy="noload")

    def __repr__(self) -> str:
        return (
            f"<PucBoardExamAttempt(id={self.id}, student_id={self.student_id}, "
            f"attempt_number={self.attempt_number})>"
        )


__all__ = ["PucBoardExamAttempt"]
