"""
SubjectExamComponent — maps to ``subject_exam_components`` table.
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
    from app.modules.academic.models.exam_types import ExamType
    from app.modules.academic.models.subjects import Subject


AGGREGATION_STRATEGY_DB = SAEnum(
    "SUM",
    "WEIGHTED",
    "BEST_OF",
    "AVERAGE",
    "FORMULA",
    name="aggregation_strategy_enum",
    create_type=False,
)

COMPONENT_TYPE_DB = SAEnum(
    "theory",
    "practical",
    "internal",
    "project",
    "oral",
    "portfolio",
    "activity",
    "other",
    name="component_type_enum",
    create_type=False,
)


class SubjectExamComponent(Base):
    __tablename__ = "subject_exam_components"
    __table_args__ = (
        UniqueConstraint(
            "school_id",
            "subject_id",
            "exam_type_id",
            "grade_level_min",
            "grade_level_max",
            "component_name",
            name="uq_sec_school_subj_et_grade_comp",
        ),
        CheckConstraint(
            "grade_level_min <= grade_level_max",
            name="chk_sec_grade_range",
        ),
        CheckConstraint(
            "min_passing_marks IS NULL OR min_passing_marks <= max_marks",
            name="chk_sec_passing_lte_max",
        ),
        CheckConstraint("max_marks > 0", name="subject_exam_components_max_marks_check"),
        CheckConstraint(
            "weightage IS NULL OR (weightage >= 0 AND weightage <= 100)",
            name="subject_exam_components_weightage_check",
        ),
        CheckConstraint(
            "grade_level_min >= -2 AND grade_level_min <= 12",
            name="subject_exam_components_grade_level_min_check",
        ),
        CheckConstraint(
            "grade_level_max >= -2 AND grade_level_max <= 12",
            name="subject_exam_components_grade_level_max_check",
        ),
        Index("idx_sec_school_subject", "school_id", "subject_id"),
        Index("idx_sec_school_subject_exam_type", "school_id", "subject_id", "exam_type_id"),
        Index(
            "idx_sec_exam_type",
            "exam_type_id",
            postgresql_where="exam_type_id IS NOT NULL",
        ),
        Index("idx_sec_subject_et", "subject_id", "exam_type_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    school_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("schools.school_id", ondelete="CASCADE"),
        nullable=False,
    )
    subject_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("subjects.subject_id", ondelete="CASCADE"),
        nullable=False,
    )
    exam_type_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("exam_types.exam_type_id", ondelete="CASCADE"),
        nullable=True,
    )
    component_name: Mapped[str] = mapped_column(String(100), nullable=False)
    component_type: Mapped[str] = mapped_column(
        COMPONENT_TYPE_DB,
        nullable=False,
        server_default=text("'theory'::component_type_enum"),
    )
    max_marks: Mapped[Decimal] = mapped_column(
        Numeric(6, 2),
        nullable=False,
        server_default="100",
    )
    min_passing_marks: Mapped[Decimal | None] = mapped_column(
        Numeric(6, 2),
        nullable=True,
    )
    weightage: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    calculation_type: Mapped[str] = mapped_column(
        AGGREGATION_STRATEGY_DB,
        nullable=False,
        server_default=text("'SUM'::aggregation_strategy_enum"),
    )
    grade_level_min: Mapped[int] = mapped_column(
        SmallInteger,
        nullable=False,
        server_default="1",
    )
    grade_level_max: Mapped[int] = mapped_column(
        SmallInteger,
        nullable=False,
        server_default="12",
    )
    display_order: Mapped[int] = mapped_column(
        SmallInteger,
        nullable=False,
        server_default="0",
    )
    is_external_examiner: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default="false",
    )
    is_mandatory: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default="true",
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
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    subject: Mapped["Subject"] = relationship(
        "Subject",
        foreign_keys=[subject_id],
        lazy="selectin",
    )
    exam_type: Mapped["ExamType | None"] = relationship(
        "ExamType",
        foreign_keys=[exam_type_id],
        back_populates="subject_exam_components",
        lazy="selectin",
    )
    marks: Mapped[list["Mark"]] = relationship(
        "Mark",
        back_populates="component",
        lazy="selectin",
    )
