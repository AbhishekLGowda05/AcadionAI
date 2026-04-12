"""
Exam model — maps to ``exams`` table.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    Numeric,
    String,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Exam(Base):
    __tablename__ = "exams"
    __table_args__ = (
        CheckConstraint("end_date >= start_date", name="check_exam_dates"),
        Index("idx_exams_school_year", "school_id", "academic_year_id"),
        Index("idx_exams_type", "exam_type_id"),
    )

    id: Mapped[int] = mapped_column(
        BigInteger, Identity(always=True), primary_key=True,
    )
    school_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("schools.school_id"), nullable=False,
    )
    academic_year_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("academic_years.id"), nullable=False, index=True,
    )
    exam_type_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("exam_types.exam_type_id"), nullable=True,
    )
    exam_name: Mapped[str] = mapped_column(String(255), nullable=False)
    start_date: Mapped[dt.date] = mapped_column(Date, nullable=False)
    end_date: Mapped[dt.date] = mapped_column(Date, nullable=False)
    is_active: Mapped[bool | None] = mapped_column(
        Boolean, server_default="true",
    )
    is_published: Mapped[bool | None] = mapped_column(
        Boolean, server_default="false",
    )
    created_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now(),
    )
    updated_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(),
    )
    total_marks: Mapped[Decimal | None] = mapped_column(
        Numeric,
        nullable=True,
    )
    passing_marks: Mapped[Decimal | None] = mapped_column(
        Numeric,
        nullable=True,
    )

    # ── relationships ──────────────────────────────────────────
    exam_type: Mapped["ExamType | None"] = relationship(
        "ExamType", back_populates="exams", lazy="selectin",
    )
    class_mappings: Mapped[list["ExamClassMapping"]] = relationship(
        "ExamClassMapping", back_populates="exam", lazy="selectin",
    )
    marks: Mapped[list["Mark"]] = relationship(
        "Mark", back_populates="exam", lazy="selectin",
    )
    subject_scopes: Mapped[list["ExamSubjectScope"]] = relationship(
        "ExamSubjectScope",
        back_populates="exam",
        lazy="selectin",
    )