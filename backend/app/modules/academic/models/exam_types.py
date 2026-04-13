"""
ExamType model — maps to ``exam_types`` table.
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
    Enum as SAEnum,
    ForeignKey,
    Identity,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


ASSESSMENT_CATEGORY_DB = SAEnum(
    "formative",
    "summative",
    "unit_test",
    "practical",
    "other",
    name="assessment_category_type",
    create_type=False,
)


class ExamType(Base):
    __tablename__ = "exam_types"
    __table_args__ = (
        CheckConstraint(
            "weightage IS NULL OR (weightage >= 0 AND weightage <= 100)",
            name="exam_types_weightage_check",
        ),
        CheckConstraint(
            "term_number IS NULL OR (term_number = ANY (ARRAY[1, 2]))",
            name="exam_types_term_number_check",
        ),
        CheckConstraint(
            "sequence_order IS NULL OR (sequence_order >= 1 AND sequence_order <= 20)",
            name="exam_types_sequence_order_check",
        ),
    )

    exam_type_id: Mapped[int] = mapped_column(
        BigInteger, Identity(always=True), primary_key=True,
    )
    school_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("schools.school_id"), nullable=False, index=True,
    )
    type_name: Mapped[str] = mapped_column(String(255), nullable=False)
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    weightage: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="true",
    )
    created_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now(),
    )
    term_number: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    sequence_order: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    assessment_category: Mapped[str] = mapped_column(
        ASSESSMENT_CATEGORY_DB,
        nullable=False,
        server_default=text("'formative'::assessment_category_type"),
    )

    # ── relationships ──────────────────────────────────────────
    exams: Mapped[list["Exam"]] = relationship(
        "Exam", back_populates="exam_type", lazy="selectin",
    )
    subject_exam_components: Mapped[list["SubjectExamComponent"]] = relationship(
        "SubjectExamComponent",
        back_populates="exam_type",
        lazy="selectin",
    )