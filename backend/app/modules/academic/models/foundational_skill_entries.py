"""
FoundationalSkillEntry — maps to ``foundational_skill_entries`` table.

Table does not yet exist in the live database; model is created ahead of
the migration defined in academics.md (Migration 0.7).
"""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.modules.academic.models.classes import Class
    from app.modules.academic.models.exams import Exam


class FoundationalSkillEntry(Base):
    __tablename__ = "foundational_skill_entries"
    __table_args__ = (
        UniqueConstraint(
            "student_id",
            "exam_id",
            "skill_domain",
            "skill_name",
            name="uq_fse_student_exam_domain_skill",
        ),
        CheckConstraint(
            "rating IN ("
            "'achieved', 'in_progress', 'not_yet', "
            "'excellent', 'good', 'satisfactory', 'needs_improvement'"
            ")",
            name="foundational_skill_entries_rating_check",
        ),
        Index("idx_fse_student_exam", "student_id", "exam_id"),
        Index("idx_fse_school_year", "school_id", "academic_year_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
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
    exam_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("exams.id", ondelete="SET NULL"),
        nullable=True,
    )
    class_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("classes.class_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    skill_domain: Mapped[str] = mapped_column(String(150), nullable=False)
    skill_name: Mapped[str] = mapped_column(String(255), nullable=False)
    rating: Mapped[str] = mapped_column(String(32), nullable=False)
    teacher_remarks: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        server_default=func.now(),
    )
    updated_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        server_default=func.now(),
        onupdate=func.now(),
    )

    # ── relationships ──────────────────────────────────────────
    class_: Mapped["Class | None"] = relationship(
        "Class",
        foreign_keys=[class_id],
        lazy="selectin",
    )
    exam: Mapped["Exam | None"] = relationship(
        "Exam",
        foreign_keys=[exam_id],
        lazy="selectin",
    )


__all__ = ["FoundationalSkillEntry"]
