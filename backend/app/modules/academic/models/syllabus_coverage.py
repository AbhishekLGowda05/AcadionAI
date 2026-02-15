"""
SyllabusCoverage Model

Tracks chapter/topic-level coverage against a ``CurriculumStructure``
for a specific class and teacher.  This is the "diary" of what has
actually been taught.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    Date,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    import datetime as dt

    from app.modules.academic.models.classes import Class
    from app.modules.academic.models.curriculum_structure import CurriculumStructure
    from app.modules.core.models.school import School


class SyllabusCoverage(Base):
    """Topic-level teaching diary linked to a curriculum."""

    __tablename__ = "syllabus_coverage"

    # ------------------------------------------------------------------
    # Primary key
    # ------------------------------------------------------------------
    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    # ------------------------------------------------------------------
    # Tenant & references
    # ------------------------------------------------------------------
    school_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("schools.school_id"),
        nullable=False,
        comment="Tenant isolation key",
    )
    curriculum_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("curriculum_structure.id"),
        nullable=False,
        comment="FK to curriculum_structure.id",
    )
    class_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("classes.class_id"),
        nullable=False,
        comment="FK to classes.class_id",
    )
    teacher_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("teachers.teacher_id"),
        nullable=False,
        comment="FK to teachers — deferred until Teacher module exists",
    )

    # ------------------------------------------------------------------
    # Coverage details
    # ------------------------------------------------------------------
    unit_number: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
        comment="Unit index within the curriculum",
    )
    chapter_number: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
        comment="Chapter index within the unit",
    )
    topic_name: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
        comment="Specific topic covered",
    )
    status: Mapped[str] = mapped_column(
        String(50),
        server_default="not_started",
        comment="not_started | in_progress | completed | skipped",
    )
    completion_date: Mapped[dt.date | None] = mapped_column(
        Date,
        nullable=True,
        comment="Date when the topic was completed",
    )
    linked_teaching_plan_ids: Mapped[list[int] | None] = mapped_column(
        ARRAY(Integer),
        nullable=True,
        comment="IDs of related teaching_plans (denormalised for convenience)",
    )
    remarks: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="Teacher remarks / notes",
    )

    # ------------------------------------------------------------------
    # Timestamps
    # ------------------------------------------------------------------
    updated_at: Mapped[dt.datetime | None] = mapped_column(
        server_default=func.now(),
        onupdate=func.now(),
    )

    # ------------------------------------------------------------------
    # Relationships
    # ------------------------------------------------------------------
    school: Mapped[School] = relationship(
        "School", foreign_keys=[school_id], lazy="noload",
    )
    curriculum: Mapped[CurriculumStructure] = relationship(
        "CurriculumStructure", foreign_keys=[curriculum_id], lazy="noload",
    )
    class_: Mapped[Class] = relationship(
        "Class", foreign_keys=[class_id], lazy="noload",
    )
    # NOTE: teacher relationship deferred until Teacher model exists

    # ------------------------------------------------------------------
    # Constraints
    # ------------------------------------------------------------------
    __table_args__ = (
        CheckConstraint(
            "status IN ('not_started', 'in_progress', 'completed', 'skipped')",
            name="syllabus_coverage_status_check",
        ),
    )

    def __repr__(self) -> str:
        return (
            f"<SyllabusCoverage(id={self.id}, curriculum_id={self.curriculum_id}, "
            f"class_id={self.class_id}, status='{self.status}')>"
        )