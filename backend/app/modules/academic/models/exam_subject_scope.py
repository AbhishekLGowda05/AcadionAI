"""
ExamSubjectScope — maps to ``exam_subject_scope`` table.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    Numeric,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.modules.academic.models.classes import Class
    from app.modules.academic.models.exams import Exam
    from app.modules.academic.models.subjects import Subject


class ExamSubjectScope(Base):
    __tablename__ = "exam_subject_scope"
    __table_args__ = (
        UniqueConstraint(
            "exam_id",
            "class_id",
            "subject_id",
            name="uq_ess_exam_class_subject",
        ),
        CheckConstraint(
            "max_marks_override IS NULL OR max_marks_override > 0",
            name="exam_subject_scope_max_marks_override_check",
        ),
        Index("idx_ess_exam_class", "exam_id", "class_id"),
        Index("idx_ess_school_year", "school_id", "academic_year_id"),
        Index("idx_ess_subject", "subject_id"),
    )

    id: Mapped[int] = mapped_column(
        BigInteger,
        Identity(always=True),
        primary_key=True,
    )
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
    exam_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("exams.id", ondelete="CASCADE"),
        nullable=False,
    )
    class_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("classes.class_id", ondelete="CASCADE"),
        nullable=False,
    )
    subject_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("subjects.subject_id", ondelete="CASCADE"),
        nullable=False,
    )
    max_marks_override: Mapped[Decimal | None] = mapped_column(
        Numeric,
        nullable=True,
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default="true",
    )
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    exam: Mapped["Exam"] = relationship(
        "Exam",
        back_populates="subject_scopes",
        lazy="selectin",
    )
    class_: Mapped["Class"] = relationship(
        "Class",
        foreign_keys=[class_id],
        lazy="selectin",
    )
    subject: Mapped["Subject"] = relationship(
        "Subject",
        foreign_keys=[subject_id],
        lazy="selectin",
    )
