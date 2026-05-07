"""Lab experiment / practical compliance records for PUC students."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, Boolean, CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, Numeric, SmallInteger, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.modules.puc.models.db_enums import PUC_EXAMINER_TYPE_DB

if TYPE_CHECKING:
    from app.modules.academic.models.subjects import Subject
    from app.modules.core.models.academic_year import AcademicYear
    from app.modules.core.models.school import School
    from app.modules.student_management.models.student import Student


class PucPracticalRecord(Base):
    __tablename__ = "puc_practical_records"
    __table_args__ = (
        CheckConstraint(
            "marks_obtained IS NULL OR max_marks IS NULL OR "
            "(marks_obtained >= 0 AND marks_obtained <= max_marks)",
            name="chk_puc_pr_marks",
        ),
        CheckConstraint(
            "viva_marks IS NULL OR viva_marks >= 0",
            name="chk_puc_pr_viva",
        ),
        Index(
            "idx_puc_pr_student_subject_year",
            "student_id",
            "subject_id",
            "academic_year_id",
        ),
        Index("idx_puc_pr_school_year", "school_id", "academic_year_id"),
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
    experiment_number: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    experiment_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    date_conducted: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    marks_obtained: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    max_marks: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    record_submitted: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false",
    )
    viva_marks: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    examiner_type: Mapped[str | None] = mapped_column(
        PUC_EXAMINER_TYPE_DB,
        nullable=True,
    )
    remarks: Mapped[str | None] = mapped_column(Text, nullable=True)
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
            f"<PucPracticalRecord(id={self.id}, student_id={self.student_id}, "
            f"subject_id={self.subject_id})>"
        )


__all__ = ["PucPracticalRecord"]
