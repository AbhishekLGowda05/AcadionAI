"""
Mark model — maps to ``marks`` table.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Mark(Base):
    __tablename__ = "marks"
    __table_args__ = (
        UniqueConstraint(
            "student_id", "exam_id", "subject_id",
            name="unique_student_exam_subject",
        ),
        CheckConstraint(
            "marks_obtained <= max_marks", name="check_marks_validity",
        ),
        CheckConstraint(
            "entry_mode IN ('manual', 'bulk_upload', 'objective_exam')",
            name="marks_entry_mode_check",
        ),
        Index("idx_marks_report_card", "student_id", "exam_id"),
        Index("idx_marks_subject_analysis", "school_id", "subject_id", "exam_id"),
    )

    id: Mapped[int] = mapped_column(
        BigInteger, primary_key=True, autoincrement=True,
    )
    school_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("schools.school_id"), nullable=False,
    )
    student_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("students.student_id"), nullable=False,
    )
    exam_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("exams.id"), nullable=False, index=True,
    )
    subject_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("subjects.subject_id"), nullable=False, index=True,
    )
    marks_obtained: Mapped[Decimal | None] = mapped_column(
        Numeric, server_default="0.00",
    )
    max_marks: Mapped[Decimal] = mapped_column(
        Numeric, nullable=False, server_default="100.00",
    )
    grade_obtained: Mapped[str | None] = mapped_column(String(20), nullable=True)
    grade_point: Mapped[Decimal | None] = mapped_column(Numeric, nullable=True)
    remarks: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_absent: Mapped[bool | None] = mapped_column(
        Boolean, server_default="false",
    )
    entry_mode: Mapped[str | None] = mapped_column(
        String(50), server_default="'manual'",
    )
    created_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now(),
    )
    updated_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(),
    )

    # ── relationships ──────────────────────────────────────────
    exam: Mapped["Exam"] = relationship(
        "Exam", back_populates="marks", lazy="selectin",
    )