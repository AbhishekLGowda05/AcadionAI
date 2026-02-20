# ...existing code...

# ======================================================================
# Phase 4 — Objective Exams Domain
# ======================================================================

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import UUID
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
    Date,
    Computed,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.dialects.postgresql import JSONB, UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base



class QuestionBank(Base):
    """
    question_bank — school-scoped question repository.

    PK: question_id (sequence)
    Unique: none (questions identified by PK only)
    CHECK: complexity_level IN ('easy', 'medium', 'hard')
    FK: school_id → schools, subject_id → subjects
    """

    __tablename__ = "question_bank"

    question_id: Mapped[int] = mapped_column(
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
    subject_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("subjects.subject_id"),
        nullable=True,
        index=True,
    )
    topic_tags: Mapped[list[str] | None] = mapped_column(
        ARRAY(String), nullable=True,
    )
    complexity_level: Mapped[str | None] = mapped_column(
        String, nullable=True,
        comment="easy | medium | hard",
    )
    question_text: Mapped[str] = mapped_column(
        Text, nullable=False,
    )
    question_type: Mapped[str] = mapped_column(
        String, nullable=False, server_default="mcq",
    )
    options: Mapped[dict | None] = mapped_column(
        JSONB, nullable=True,
    )
    marks_default: Mapped[Decimal | None] = mapped_column(
        Numeric, nullable=True, server_default="1.00",
    )
    created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        server_default=func.now(),
    )
    correct_answer: Mapped[str | None] = mapped_column(
        String,
        nullable=True,
        comment="Correct option key like A, B, C, D",
    )   

    __table_args__ = (
        CheckConstraint(
            "complexity_level IN ('easy', 'medium', 'hard')",
            name="question_bank_complexity_level_check",
        ),
    )

    def __repr__(self) -> str:
        return (
            f"<QuestionBank(question_id={self.question_id}, "
            f"school_id={self.school_id}, type={self.question_type})>"
        )


class ObjectiveExam(Base):
    """
    objective_exams — school-scoped objective/MCQ exam definitions.

    PK: exam_id (sequence)
    Unique: exam_key (globally unique exam access code)
    FK: school_id → schools, academic_year_id → academic_years,
        created_by → profiles
    """

    __tablename__ = "objective_exams"

    exam_id: Mapped[int] = mapped_column(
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
    academic_year_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("academic_years.id"),
        nullable=True,
        index=True,
    )
    title: Mapped[str] = mapped_column(
        String, nullable=False,
    )
    exam_key: Mapped[str | None] = mapped_column(
        String, nullable=True, unique=True,
    )
    duration_minutes: Mapped[int | None] = mapped_column(
        Integer, nullable=True,
    )
    total_marks: Mapped[Decimal | None] = mapped_column(
        Numeric, nullable=True,
    )
    is_published: Mapped[bool | None] = mapped_column(
        Boolean, nullable=True, server_default="false",
    )
    created_by: Mapped[UUID | None] = mapped_column(
        PgUUID(as_uuid=True),
        ForeignKey("profiles.user_id"),
        nullable=True,
        index=True,
    )
    created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        server_default=func.now(),
    )
    subject_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("subjects.subject_id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    class_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("classes.class_id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    exam_date: Mapped[datetime.date] = mapped_column(
        Date,
        nullable=False,
    )

    passing_marks: Mapped[Decimal | None] = mapped_column(
        Numeric,
        nullable=True,
    )

    instructions: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    # Relationships
    questions: Mapped[list["ObjectiveExamQuestion"]] = relationship(
        "ObjectiveExamQuestion",
        back_populates="exam",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    def __repr__(self) -> str:
        return (
            f"<ObjectiveExam(exam_id={self.exam_id}, "
            f"school_id={self.school_id}, title={self.title!r})>"
        )


class ObjectiveExamQuestion(Base):
    """
    objective_exam_questions — links questions to objective exams.

    PK: id (sequence)
    Unique: (exam_id, question_id)
    FK: exam_id → objective_exams, question_id → question_bank
    """

    __tablename__ = "objective_exam_questions"

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True,
    )
    exam_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("objective_exams.exam_id"),
        nullable=False,
    )
    question_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("question_bank.question_id"),
        nullable=False,
        index=True,
    )
    question_order: Mapped[int | None] = mapped_column(
        Integer, nullable=True,
    )
    marks_assigned: Mapped[Decimal | None] = mapped_column(
        Numeric, nullable=True,
    )

    # Relationships
    exam: Mapped["ObjectiveExam"] = relationship(
        "ObjectiveExam",
        back_populates="questions",
        lazy="joined",
    )

    __table_args__ = (
        UniqueConstraint(
            "exam_id", "question_id",
            name="unique_exam_question",
        ),
    )

    def __repr__(self) -> str:
        return (
            f"<ObjectiveExamQuestion(id={self.id}, "
            f"exam_id={self.exam_id}, question_id={self.question_id})>"
        )


class StudentObjectiveAnswer(Base):
    """
    student_objective_answers — partitioned (RANGE on answered_at).

    PK: (id, answered_at) — composite due to partitioning
    No FK constraints — referential integrity enforced at application layer.
    Partition scheme: monthly (student_objective_answers_YYYY_MM)
    """

    __tablename__ = "student_objective_answers"

    id: Mapped[int] = mapped_column(
        BigInteger,
        autoincrement=True,
        primary_key=True,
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
        index=True,
    )
    exam_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("objective_exams.exam_id"),
        nullable=False,
    )
    question_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("question_bank.question_id"),
        nullable=False,
        index=True,
    )
    selected_option_id: Mapped[str | None] = mapped_column(
        String, nullable=True,
    )
    is_correct: Mapped[bool | None] = mapped_column(
        Boolean, nullable=True,
    )
    marks_obtained: Mapped[Decimal | None] = mapped_column(
        Numeric, nullable=True,
    )
    answered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        primary_key=True,
    )

    __table_args__ = (
        UniqueConstraint("school_id", "student_id", "exam_id", "question_id"),
        Index("idx_student_exam", "student_id", "exam_id"),
        {
            "postgresql_partition_by": "RANGE (answered_at)",
        },
    )

    def __repr__(self) -> str:
        return (
            f"<StudentObjectiveAnswer(id={self.id}, "
            f"student_id={self.student_id}, exam_id={self.exam_id})>"
        )


class ObjectiveExamResult(Base):
    """
    objective_exam_results — aggregated results per student per exam.

    PK: id (sequence)
    Unique: (exam_id, student_id)
    FK: exam_id → objective_exams, school_id → schools,
        student_id → students
    """

    __tablename__ = "objective_exam_results"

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
    exam_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("objective_exams.exam_id"),
        nullable=False,
    )
    student_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("students.student_id"),
        nullable=False,
        index=True,
    )
    total_questions: Mapped[int | None] = mapped_column(
        Integer, nullable=True,
    )
    attempted_questions: Mapped[int | None] = mapped_column(
        Integer, nullable=True,
    )
    correct_answers: Mapped[int | None] = mapped_column(
        Integer, nullable=True,
    )
    wrong_answers: Mapped[int | None] = mapped_column(
        Integer, nullable=True,
    )
    marks_obtained: Mapped[Decimal | None] = mapped_column(
        Numeric, nullable=True,
    )
    total_max_marks: Mapped[Decimal | None] = mapped_column(
        Numeric, nullable=True,
    )
    percentage: Mapped[Decimal | None] = mapped_column(
    Numeric(precision=10, scale=2),
    Computed(
        """
            CASE
                WHEN (total_max_marks > (0)::numeric) THEN ((marks_obtained / total_max_marks) * (100)::numeric)
            ELSE (0)::numeric
            END""",
        persisted=True
    ),
)
    rank_in_class: Mapped[int | None] = mapped_column(
        Integer, nullable=True,
    )
    evaluated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        server_default=func.now(),
    )

    __table_args__ = (
        UniqueConstraint(
            "exam_id", "student_id",
            name="unique_student_exam_result",
        ),
        Index(
            "idx_obj_results_exam_rank",
            "exam_id",
            marks_obtained.desc(),
        ),
    )

    def __repr__(self) -> str:
        return (
            f"<ObjectiveExamResult(id={self.id}, "
            f"exam_id={self.exam_id}, student_id={self.student_id})>"
        )