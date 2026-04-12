"""
Phase 5 — Assessments, Co-Scholastic & Report Cards

Contains: BaselineAssessment, BaselineAssessmentScore,
          CoScholasticArea, CoScholasticGrade,
          ReportCardTemplate, StudentReportCard
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Computed,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.modules.academic.models.exam_types import ExamType


# ======================================================================
# 1. BaselineAssessment
# ======================================================================


class BaselineAssessment(Base):
    """
    baseline_assessments — defines a baseline assessment event.

    PK: id (sequence)
    FK: school_id → schools, academic_year_id → academic_years,
        subject_id → subjects
    """

    __tablename__ = "baseline_assessments"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )
    school_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("schools.school_id"),
        nullable=False,
        index=True,
    )
    academic_year_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("academic_years.id"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(
        String, nullable=False,
    )
    grade_level: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        comment="School grade level -2..12 (Nursery through Class 12)",
    )
    subject_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("subjects.subject_id"),
        nullable=True,
        index=True,
    )
    assessment_date: Mapped[dt.date | None] = mapped_column(
        Date, nullable=True,
    )
    created_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        server_default=func.now(),
    )

    # Relationships
    scores: Mapped[list["BaselineAssessmentScore"]] = relationship(
        "BaselineAssessmentScore",
        back_populates="baseline",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    def __repr__(self) -> str:
        return (
            f"<BaselineAssessment(id={self.id}, "
            f"school_id={self.school_id}, name={self.name!r})>"
        )


# ======================================================================
# 2. BaselineAssessmentScore
# ======================================================================


class BaselineAssessmentScore(Base):
    """
    baseline_assessment_scores — per-student skill scores.

    PK: id (bigint sequence)
    FK: school_id → schools, baseline_id → baseline_assessments,
        student_id → students
    CHECK: proficiency_level IN ('below', 'basic', 'proficient', 'advanced')
    """

    __tablename__ = "baseline_assessment_scores"

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True,
    )
    school_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("schools.school_id"),
        nullable=False,
        index=True,
    )
    baseline_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("baseline_assessments.id"),
        nullable=False,
        index=True,
    )
    student_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("students.student_id"),
        nullable=False,
        index=True,
    )
    skill_area: Mapped[str] = mapped_column(
        String, nullable=False,
    )
    score: Mapped[Decimal | None] = mapped_column(
        Numeric, nullable=True,
    )
    proficiency_level: Mapped[str | None] = mapped_column(
        String, nullable=True,
        comment="below | basic | proficient | advanced",
    )
    created_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        server_default=func.now(),
    )

    # Relationships
    baseline: Mapped["BaselineAssessment"] = relationship(
        "BaselineAssessment",
        back_populates="scores",
        lazy="joined",
    )

    __table_args__ = (
        CheckConstraint(
            "proficiency_level IN ('below', 'basic', 'proficient', 'advanced')",
            name="baseline_assessment_scores_proficiency_level_check",
        ),
    )

    def __repr__(self) -> str:
        return (
            f"<BaselineAssessmentScore(id={self.id}, "
            f"baseline_id={self.baseline_id}, student_id={self.student_id})>"
        )


# ======================================================================
# 3. CoScholasticArea
# ======================================================================


class CoScholasticArea(Base):
    """
    co_scholastic_areas — area definitions for co-scholastic grading.

    PK: id (sequence)
    Unique: (school_id, academic_year_id, area_name)
    FK: school_id → schools, academic_year_id → academic_years
    CHECK: area_type IN ('activity', 'skill', 'behavior')
    """

    __tablename__ = "co_scholastic_areas"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )
    school_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("schools.school_id"),
        nullable=False,
    )
    academic_year_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("academic_years.id"),
        nullable=True,
        index=True,
    )
    area_name: Mapped[str] = mapped_column(
        String, nullable=False,
    )
    area_type: Mapped[str | None] = mapped_column(
        String, nullable=True,
        comment="activity | skill | behavior",
    )
    max_grade: Mapped[str | None] = mapped_column(
        String, nullable=True,
    )
    description: Mapped[str | None] = mapped_column(
        Text, nullable=True,
    )
    display_order: Mapped[int | None] = mapped_column(
        Integer, nullable=True, server_default="0",
    )
    is_active: Mapped[bool | None] = mapped_column(
        Boolean, nullable=True, server_default="true",
    )

    # Relationships
    grades: Mapped[list["CoScholasticGrade"]] = relationship(
        "CoScholasticGrade",
        back_populates="area",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    __table_args__ = (
        UniqueConstraint(
            "school_id", "academic_year_id", "area_name",
            name="unique_area_per_year",
        ),
        Index(
            "idx_co_scholastic_areas_lookup",
            "school_id", "academic_year_id",
        ),
        CheckConstraint(
            "area_type IN ('activity', 'skill', 'behavior')",
            name="co_scholastic_areas_area_type_check",
        ),
    )

    def __repr__(self) -> str:
        return (
            f"<CoScholasticArea(id={self.id}, "
            f"school_id={self.school_id}, area_name={self.area_name!r})>"
        )


# ======================================================================
# 4. CoScholasticGrade
# ======================================================================


class CoScholasticGrade(Base):
    """
    co_scholastic_grades — per-student grades in co-scholastic areas.

    PK: id (bigint sequence)
    Unique: (student_id, exam_id, co_scholastic_area_id)
    FK: school_id → schools, student_id → students,
        academic_year_id → academic_years, exam_id → exams,
        co_scholastic_area_id → co_scholastic_areas,
        assessed_by → profiles
    """

    __tablename__ = "co_scholastic_grades"

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True,
    )
    school_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("schools.school_id"),
        nullable=False,
        index=True,
    )
    student_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("students.student_id"),
        nullable=False,
    )
    academic_year_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("academic_years.id"),
        nullable=False,
        index=True,
    )
    exam_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("exams.id"),
        nullable=True,
        index=True,
    )
    co_scholastic_area_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("co_scholastic_areas.id"),
        nullable=False,
        index=True,
    )
    grade_obtained: Mapped[str | None] = mapped_column(
        String, nullable=True,
    )
    remarks: Mapped[str | None] = mapped_column(
        Text, nullable=True,
    )
    assessed_by: Mapped[UUID | None] = mapped_column(
        PgUUID(as_uuid=True),
        ForeignKey("profiles.user_id"),
        nullable=True,
        index=True,
    )
    assessed_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        server_default=func.now(),
    )

    # Relationships
    area: Mapped["CoScholasticArea"] = relationship(
        "CoScholasticArea",
        back_populates="grades",
        lazy="joined",
    )

    __table_args__ = (
        UniqueConstraint(
            "student_id", "exam_id", "co_scholastic_area_id",
            name="unique_student_area_exam",
        ),
        Index(
            "idx_co_scholastic_grades_student",
            "student_id", "academic_year_id",
        ),
    )

    def __repr__(self) -> str:
        return (
            f"<CoScholasticGrade(id={self.id}, "
            f"student_id={self.student_id}, area_id={self.co_scholastic_area_id})>"
        )


# ======================================================================
# 5. ReportCardTemplate
# ======================================================================


class ReportCardTemplate(Base):
    """
    report_card_templates — school-scoped report card layouts.

    PK: id (sequence)
    Unique: (school_id, name)
    FK: school_id → schools
    """

    __tablename__ = "report_card_templates"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )
    school_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("schools.school_id"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(
        String, nullable=False,
    )
    academic_year_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("academic_years.id"),
        nullable=True,
        index=True,
    )
    layout_config: Mapped[dict | None] = mapped_column(
        JSONB, nullable=True, server_default="'{}'::jsonb",
    )
    background_image_url: Mapped[str | None] = mapped_column(
        String, nullable=True,
    )
    is_active: Mapped[bool | None] = mapped_column(
        Boolean, nullable=True, server_default="true",
    )
    header_content: Mapped[dict | None] = mapped_column(
        JSONB, nullable=True, server_default="'{}'::jsonb",
    )
    footer_content: Mapped[dict | None] = mapped_column(
        JSONB, nullable=True, server_default="'{}'::jsonb",
    )
    is_default: Mapped[bool | None] = mapped_column(
        Boolean, nullable=True, server_default="false",
    )
    created_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        server_default=func.now(),
    )
    exam_type_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("exam_types.exam_type_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    grade_level_min: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    grade_level_max: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    template_schema: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    component_visibility_rules: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    grading_display_type: Mapped[str | None] = mapped_column(String(10), nullable=True)
    include_attendance: Mapped[bool | None] = mapped_column(
        Boolean,
        nullable=True,
        server_default="true",
    )
    include_remarks: Mapped[bool | None] = mapped_column(
        Boolean,
        nullable=True,
        server_default="true",
    )
    include_co_scholastic: Mapped[bool | None] = mapped_column(
        Boolean,
        nullable=True,
        server_default="true",
    )

    exam_type: Mapped["ExamType | None"] = relationship(
        "ExamType",
        foreign_keys=[exam_type_id],
        lazy="selectin",
    )

    __table_args__ = (
        CheckConstraint(
            "grade_level_min IS NULL OR (grade_level_min >= -2 AND grade_level_min <= 12)",
            name="report_card_templates_grade_level_min_check",
        ),
        CheckConstraint(
            "grade_level_max IS NULL OR (grade_level_max >= -2 AND grade_level_max <= 12)",
            name="report_card_templates_grade_level_max_check",
        ),
        CheckConstraint(
            "grading_display_type IS NULL OR grading_display_type IN ('marks', 'grades', 'both')",
            name="report_card_templates_grading_display_type_check",
        ),
        # ✅ UPDATED: Unique constraint includes academic_year_id
        UniqueConstraint(
            "school_id", "academic_year_id", "name",
            name="unique_template_name_year_school",
        ),
        # ✅ ADDED: Partial unique for default per year
        # Only one default template per school per year
        Index(
            "idx_unique_default_per_year",
            "school_id", "academic_year_id",
            unique=True,
            postgresql_where="is_default = true",
        ),
        # ✅ ADDED: Index for common queries
        Index(
            "idx_templates_school_year",
            "school_id", "academic_year_id", "is_active",
        ),
    )

    def __repr__(self) -> str:
        return (
            f"<ReportCardTemplate(id={self.id}, "
            f"school_id={self.school_id}, name={self.name!r})>"
        )


# ======================================================================
# 6. StudentReportCard
# ======================================================================


class StudentReportCard(Base):
    """
    student_report_cards — generated report cards per student per exam.

    PK: id (bigint IDENTITY BY DEFAULT)
    Unique: (student_id, exam_id)
    CHECK: percentage <= 100.00
    FK: school_id → schools, student_id → students, class_id → classes,
        academic_year_id → academic_years, exam_id → exams,
        template_id → report_card_templates,
        published_by → profiles, generated_by → profiles
    """

    __tablename__ = "student_report_cards"

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True,
    )
    school_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("schools.school_id"),
        nullable=False,
    )
    student_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("students.student_id"),
        nullable=False,
    )
    class_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("classes.class_id"),
        nullable=False,
        index=True,
    )
    academic_year_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("academic_years.id"),
        nullable=False,
        index=True,
    )
    exam_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("exams.id"),
        nullable=False,
        index=True,
    )
    template_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("report_card_templates.id"),
        nullable=True,
        index=True,
    )
    total_marks_obtained: Mapped[Decimal | None] = mapped_column(
        Numeric, nullable=True,
    )
    total_max_marks: Mapped[Decimal | None] = mapped_column(
        Numeric, nullable=True,
    )
    percentage: Mapped[Decimal | None] = mapped_column(
        Numeric, nullable=True,
    )
    overall_grade: Mapped[str | None] = mapped_column(
        String, nullable=True,
    )
    grade_point: Mapped[Decimal | None] = mapped_column(
        Numeric, nullable=True,
    )
    rank_in_class: Mapped[int | None] = mapped_column(
        Integer, nullable=True,
    )
    rank_in_section: Mapped[int | None] = mapped_column(
        Integer, nullable=True,
    )
    days_present: Mapped[int | None] = mapped_column(
        Integer, nullable=True, server_default="0",
    )
    days_absent: Mapped[int | None] = mapped_column(
        Integer, nullable=True, server_default="0",
    )
    total_working_days: Mapped[int | None] = mapped_column(
        Integer, Computed(None),  # tells SQLAlchemy this is generated by DB
    )
    attendance_percentage: Mapped[Decimal | None] = mapped_column(
        Numeric, nullable=True,
    )
    class_teacher_remarks: Mapped[str | None] = mapped_column(
        Text, nullable=True,
    )
    principal_remarks: Mapped[str | None] = mapped_column(
        Text, nullable=True,
    )
    is_published: Mapped[bool | None] = mapped_column(
        Boolean, nullable=True, server_default="false",
    )
    published_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True,
    )
    published_by: Mapped[UUID | None] = mapped_column(
        PgUUID(as_uuid=True),
        ForeignKey("profiles.user_id"),
        nullable=True,
        index=True,
    )
    pdf_download_url: Mapped[str | None] = mapped_column(
        String, nullable=True,
    )
    generated_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        server_default=func.now(),
    )
    generated_by: Mapped[UUID | None] = mapped_column(
        PgUUID(as_uuid=True),
        ForeignKey("profiles.user_id"),
        nullable=True,
        index=True,
    )

    __table_args__ = (
        UniqueConstraint(
            "student_id", "exam_id",
            name="unique_student_exam_report",
        ),
        Index(
            "idx_reports_class_exam",
            "school_id", "class_id", "exam_id",
        ),
        Index(
            "idx_reports_student_history",
            "student_id", "academic_year_id",
        ),
        CheckConstraint(
            "percentage <= 100.00",
            name="student_report_cards_percentage_check",
        ),
    )

    def __repr__(self) -> str:
        return (
            f"<StudentReportCard(id={self.id}, "
            f"student_id={self.student_id}, exam_id={self.exam_id})>"
        )