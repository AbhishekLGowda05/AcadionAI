"""
TeachingPlan Model

A concrete lesson/topic plan created by a teacher for a specific
class + subject + academic year.  Tracks planning, execution, and
supervisor review status.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    import datetime as dt

    from app.modules.academic.models.classes import Class
    from app.modules.academic.models.subjects import Subject
    from app.modules.core.models.academic_year import AcademicYear
    from app.modules.core.models.school import School


class TeachingPlan(Base):
    """Concrete lesson plan tied to a teacher, class, and year."""

    __tablename__ = "teaching_plans"

    # ------------------------------------------------------------------
    # Primary key
    # ------------------------------------------------------------------
    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    # ------------------------------------------------------------------
    # Tenant & scoping
    # ------------------------------------------------------------------
    school_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("schools.school_id"),
        nullable=False,
        comment="Tenant isolation key",
    )
    teacher_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("teachers.teacher_id"),
        nullable=False,
        comment="FK to teachers — deferred until Teacher module exists",
    )
    academic_year_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("academic_years.id"),
        nullable=False,
        comment="Scopes plan to an academic year",
    )
    subject_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("subjects.subject_id"),
        nullable=False,
        comment="FK to subjects.subject_id",
    )
    class_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("classes.class_id"),
        nullable=True,
        comment="FK to classes — optional, plan may span classes",
    )

    # ------------------------------------------------------------------
    # Plan details
    # ------------------------------------------------------------------
    plan_title: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        comment="Title of the teaching plan / lesson",
    )
    topic: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
        comment="Topic covered in this plan entry",
    )
    planned_date: Mapped[dt.date | None] = mapped_column(
        Date,
        nullable=True,
        comment="Date the lesson is planned for",
    )
    actual_date: Mapped[dt.date | None] = mapped_column(
        Date,
        nullable=True,
        comment="Date the lesson was actually delivered",
    )
    duration_minutes: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
        comment="Planned lesson duration in minutes",
    )
    learning_objectives: Mapped[list[str] | None] = mapped_column(
        ARRAY(String),
        nullable=True,
        comment="List of learning objectives",
    )
    teaching_methods: Mapped[list[str] | None] = mapped_column(
        ARRAY(String),
        nullable=True,
        comment="Methods: lecture, group-work, lab, etc.",
    )
    resources_required: Mapped[list[str] | None] = mapped_column(
        ARRAY(String),
        nullable=True,
        comment="Materials / resources needed",
    )

    # ------------------------------------------------------------------
    # Status & review
    # ------------------------------------------------------------------
    status: Mapped[str] = mapped_column(
        String(50),
        server_default="planned",
        comment="planned | in_progress | completed | postponed",
    )
    completion_percentage: Mapped[int] = mapped_column(
        Integer,
        server_default="0",
        comment="0–100 completion tracker",
    )
    supervisor_review_status: Mapped[str] = mapped_column(
        String(50),
        server_default="pending",
        comment="pending | approved | changes_requested",
    )
    supervisor_comments: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="Feedback from the supervisor",
    )
    supervisor_id: Mapped[Any | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("profiles.user_id"),
        nullable=True,
        comment="FK to profiles.user_id — reviewing supervisor",
    )
    attachment_urls: Mapped[list[str] | None] = mapped_column(
        ARRAY(String),
        nullable=True,
        comment="URLs of attached files",
    )

    # ------------------------------------------------------------------
    # Timestamps
    # ------------------------------------------------------------------
    created_at: Mapped[dt.datetime | None] = mapped_column(
        server_default=func.now(),
    )
    updated_at: Mapped[dt.datetime | None] = mapped_column(
        server_default=func.now(),
        onupdate=func.now(),
    )

    # ------------------------------------------------------------------
    # Relationships (lazy, for convenience)
    # ------------------------------------------------------------------
    school: Mapped[School] = relationship(
        "School", foreign_keys=[school_id], lazy="noload",
    )
    academic_year: Mapped[AcademicYear] = relationship(
        "AcademicYear", foreign_keys=[academic_year_id], lazy="noload",
    )
    subject: Mapped[Subject] = relationship(
        "Subject", foreign_keys=[subject_id], lazy="noload",
    )
    # NOTE: teacher relationship deferred until Teacher model exists
    class_: Mapped[Class | None] = relationship(
        "Class", foreign_keys=[class_id], lazy="noload",
    )

    # ------------------------------------------------------------------
    # Constraints & indexes
    # ------------------------------------------------------------------
    __table_args__ = (
        CheckConstraint(
            "status IN ('planned', 'in_progress', 'completed', 'postponed')",
            name="teaching_plans_status_check",
        ),
        CheckConstraint(
            "supervisor_review_status IN ('pending', 'approved', 'changes_requested')",
            name="teaching_plans_supervisor_review_status_check",
        ),
        Index("idx_teaching_plans_teacher", "teacher_id", "planned_date"),
    )

    def __repr__(self) -> str:
        return (
            f"<TeachingPlan(id={self.id}, school_id={self.school_id}, "
            f"teacher_id={self.teacher_id}, title='{self.plan_title}')>"
        )