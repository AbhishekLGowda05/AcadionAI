"""Per-student PUC subject enrollment for an academic year."""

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
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.modules.puc.models.db_enums import PUC_SUBJECT_ROLE_DB

if TYPE_CHECKING:
    from app.modules.academic.models.subjects import Subject
    from app.modules.core.models.academic_year import AcademicYear
    from app.modules.core.models.school import School
    from app.modules.puc.models.combination import PucCombination
    from app.modules.student_management.models.student import Student


class PucStudentSubject(Base):
    __tablename__ = "puc_student_subjects"
    __table_args__ = (
        UniqueConstraint(
            "school_id",
            "student_id",
            "academic_year_id",
            "subject_id",
            name="uq_puc_student_subject_year",
        ),
        Index("idx_puc_ss_student_year", "student_id", "academic_year_id"),
        Index(
            "idx_puc_ss_school_year_combo",
            "school_id",
            "academic_year_id",
            "combination_id",
        ),
        Index(
            "idx_puc_ss_subject_year",
            "school_id",
            "academic_year_id",
            "subject_id",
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
    combination_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("puc_combinations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    subject_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("subjects.subject_id", ondelete="RESTRICT"),
        nullable=False,
    )
    subject_role: Mapped[str] = mapped_column(PUC_SUBJECT_ROLE_DB, nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="true",
    )
    enrolled_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(),
    )
    withdrawn_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True,
    )

    school: Mapped[School] = relationship("School", lazy="noload")
    combination: Mapped[PucCombination] = relationship(
        "PucCombination",
        back_populates="student_subjects",
        lazy="noload",
    )
    academic_year: Mapped[AcademicYear] = relationship(
        "AcademicYear",
        lazy="noload",
    )
    student: Mapped[Student] = relationship("Student", lazy="noload")
    subject: Mapped[Subject] = relationship("Subject", lazy="noload")

    def __repr__(self) -> str:
        return (
            f"<PucStudentSubject(id={self.id}, student_id={self.student_id}, "
            f"subject_id={self.subject_id})>"
        )


__all__ = ["PucStudentSubject"]
