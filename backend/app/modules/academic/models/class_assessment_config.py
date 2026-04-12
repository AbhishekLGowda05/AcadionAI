"""
ClassAssessmentConfig — maps to ``class_assessment_config`` table.
"""

from __future__ import annotations

import datetime as dt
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
    SmallInteger,
    String,
    UniqueConstraint,
    column,
    func,
    literal_column,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, ExcludeConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.modules.academic.models.subject_exam_components import AGGREGATION_STRATEGY_DB

if TYPE_CHECKING:
    from app.modules.academic.models.classes import Class
    from app.modules.academic.models.exam_types import ExamType
    from app.modules.academic.models.grading_scales import GradingScale
    from app.modules.academic.models.subjects import Subject


GRADING_MODE_DB = SAEnum(
    "MARKS",
    "GRADES",
    "HYBRID",
    "RUBRIC",
    "GRADE_POINTS",
    name="grading_mode_enum",
    create_type=False,
)


class ClassAssessmentConfig(Base):
    __tablename__ = "class_assessment_config"
    __table_args__ = (
        UniqueConstraint(
            "school_id",
            "academic_year_id",
            "grade_level_min",
            "grade_level_max",
            "class_id",
            "exam_type_id",
            "subject_id",
            name="uq_cac_scope",
        ),
        CheckConstraint(
            "grade_level_min <= grade_level_max",
            name="chk_cac_grade_range",
        ),
        CheckConstraint(
            "grade_level_min >= -2 AND grade_level_min <= 12",
            name="class_assessment_config_grade_level_min_check",
        ),
        CheckConstraint(
            "grade_level_max >= -2 AND grade_level_max <= 12",
            name="class_assessment_config_grade_level_max_check",
        ),
        Index("idx_cac_school_year", "school_id", "academic_year_id"),
        Index("idx_cac_class_subject_exam", "class_id", "subject_id", "exam_type_id"),
        Index(
            "uq_cac_grade_default",
            "school_id",
            "academic_year_id",
            "grade_level_min",
            "grade_level_max",
            unique=True,
            postgresql_where=text(
                "class_id IS NULL AND exam_type_id IS NULL AND subject_id IS NULL",
            ),
        ),
        ExcludeConstraint(
            (column("school_id"), "="),
            (column("academic_year_id"), "="),
            (
                literal_column("int4range(grade_level_min, grade_level_max, '[]')"),
                "&&",
            ),
            name="excl_cac_global_grade_range",
            using="gist",
            where=text(
                "class_id IS NULL AND exam_type_id IS NULL AND subject_id IS NULL",
            ),
        ),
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
    class_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("classes.class_id", ondelete="CASCADE"),
        nullable=True,
    )
    exam_type_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("exam_types.exam_type_id", ondelete="SET NULL"),
        nullable=True,
    )
    subject_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("subjects.subject_id", ondelete="CASCADE"),
        nullable=True,
    )
    grade_level_min: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    grade_level_max: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    group_label: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        server_default="",
    )
    priority: Mapped[int] = mapped_column(
        SmallInteger,
        nullable=False,
        server_default="0",
    )
    aggregation_strategy: Mapped[str] = mapped_column(
        AGGREGATION_STRATEGY_DB,
        nullable=False,
        server_default=text("'SUM'::aggregation_strategy_enum"),
    )
    grading_mode: Mapped[str] = mapped_column(
        GRADING_MODE_DB,
        nullable=False,
        server_default=text("'MARKS'::grading_mode_enum"),
    )
    grading_scale_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("grading_scales.id", ondelete="SET NULL"),
        nullable=True,
    )
    show_marks_to_parent: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default="true",
    )
    show_rank: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default="false",
    )
    show_grade_point: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default="false",
    )
    show_percentile: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default="false",
    )
    include_co_scholastic: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default="true",
    )
    allow_manual_override: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default="false",
    )
    independent_exams: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default="false",
    )
    formula_config: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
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

    class_: Mapped["Class | None"] = relationship(
        "Class",
        foreign_keys=[class_id],
        lazy="selectin",
    )
    subject: Mapped["Subject | None"] = relationship(
        "Subject",
        foreign_keys=[subject_id],
        lazy="selectin",
    )
    exam_type: Mapped["ExamType | None"] = relationship(
        "ExamType",
        foreign_keys=[exam_type_id],
        lazy="selectin",
    )
    grading_scale: Mapped["GradingScale | None"] = relationship(
        "GradingScale",
        foreign_keys=[grading_scale_id],
        lazy="selectin",
    )
