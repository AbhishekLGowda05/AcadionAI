"""PUC teaching group: subject × teacher × academic year (scheduling anchor)."""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.modules.puc.models.db_enums import PUC_OFFERING_TYPE_DB

if TYPE_CHECKING:
    from app.modules.academic.models.subjects import Subject
    from app.modules.core.models.academic_year import AcademicYear
    from app.modules.core.models.school import School
    from app.modules.hr.models.teacher import Teacher
    from app.modules.puc.models.instructional_session import PucInstructionalSession
    from app.modules.puc.models.offering_student import PucOfferingStudent
    from app.modules.puc.models.schedule import PucSchedule
    from app.modules.puc.models.subject_attendance import PucSubjectAttendance


class PucSubjectOffering(Base):
    __tablename__ = "puc_subject_offerings"
    __table_args__ = (
        Index("idx_puc_off_school_year", "school_id", "academic_year_id"),
        Index("idx_puc_off_teacher", "teacher_id", "academic_year_id"),
        Index("idx_puc_off_subject_year", "subject_id", "academic_year_id"),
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
    subject_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("subjects.subject_id", ondelete="RESTRICT"),
        nullable=False,
    )
    teacher_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("teachers.teacher_id", ondelete="RESTRICT"),
        nullable=False,
    )
    offering_type: Mapped[str] = mapped_column(
        PUC_OFFERING_TYPE_DB,
        nullable=False,
        server_default="theory",
    )
    group_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    group_code: Mapped[str | None] = mapped_column(String(50), nullable=True)
    room_number: Mapped[str | None] = mapped_column(String(50), nullable=True)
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
    academic_year: Mapped[AcademicYear] = relationship(
        "AcademicYear",
        lazy="noload",
    )
    subject: Mapped[Subject] = relationship("Subject", lazy="noload")
    teacher: Mapped[Teacher] = relationship("Teacher", lazy="noload")
    offering_students: Mapped[list[PucOfferingStudent]] = relationship(
        "PucOfferingStudent",
        back_populates="offering",
        cascade="all, delete-orphan",
        lazy="noload",
    )
    schedule_slots: Mapped[list[PucSchedule]] = relationship(
        "PucSchedule",
        back_populates="offering",
        cascade="all, delete-orphan",
        lazy="noload",
    )
    instructional_sessions: Mapped[list[PucInstructionalSession]] = relationship(
        "PucInstructionalSession",
        back_populates="offering",
        cascade="all, delete-orphan",
        lazy="noload",
    )
    attendance_records: Mapped[list[PucSubjectAttendance]] = relationship(
        "PucSubjectAttendance",
        back_populates="offering",
        cascade="all, delete-orphan",
        lazy="noload",
    )

    def __repr__(self) -> str:
        return (
            f"<PucSubjectOffering(id={self.id}, subject_id={self.subject_id}, "
            f"teacher_id={self.teacher_id})>"
        )


__all__ = ["PucSubjectOffering"]
