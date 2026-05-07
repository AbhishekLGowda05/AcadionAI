"""Roster membership linking students to a PUC subject offering."""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Index, Integer, UniqueConstraint, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.modules.academic.models.subjects import Subject
    from app.modules.core.models.academic_year import AcademicYear
    from app.modules.core.models.school import School
    from app.modules.puc.models.subject_offering import PucSubjectOffering
    from app.modules.student_management.models.student import Student


class PucOfferingStudent(Base):
    __tablename__ = "puc_offering_students"
    __table_args__ = (
        UniqueConstraint(
            "offering_id",
            "student_id",
            name="uq_puc_offering_student",
        ),
        Index(
            "uq_puc_student_active_offering",
            "student_id",
            "subject_id",
            "academic_year_id",
            unique=True,
            postgresql_where=text("is_active = true"),
        ),
        Index("idx_puc_os_student", "student_id"),
        Index("idx_puc_os_school", "school_id"),
        Index(
            "idx_puc_os_offering_active",
            "offering_id",
            "is_active",
            postgresql_where=text("is_active = true"),
        ),
        Index(
            "idx_puc_os_student_subject_year",
            "student_id",
            "subject_id",
            "academic_year_id",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    offering_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("puc_subject_offerings.id", ondelete="CASCADE"),
        nullable=False,
    )
    student_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("students.student_id", ondelete="CASCADE"),
        nullable=False,
    )
    school_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("schools.school_id", ondelete="CASCADE"),
        nullable=False,
    )
    subject_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("subjects.subject_id", ondelete="RESTRICT"),
        nullable=False,
    )
    academic_year_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("academic_years.id", ondelete="CASCADE"),
        nullable=False,
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="true",
    )
    enrolled_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(),
    )

    school: Mapped[School] = relationship("School", lazy="noload")
    offering: Mapped[PucSubjectOffering] = relationship(
        "PucSubjectOffering",
        back_populates="offering_students",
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
            f"<PucOfferingStudent(id={self.id}, offering_id={self.offering_id}, "
            f"student_id={self.student_id})>"
        )


__all__ = ["PucOfferingStudent"]
