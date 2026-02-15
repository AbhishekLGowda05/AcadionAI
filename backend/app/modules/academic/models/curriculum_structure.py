"""
CurriculumStructure Model

Defines what must be taught for a given grade + subject within an
academic year.  ``structure_data`` (JSONB) holds the unit/chapter
breakdown — its shape is opaque to the ORM layer.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    Boolean,
    ForeignKey,
    Index,
    Integer,
    String,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    import datetime as dt

    from app.modules.academic.models.subjects import Subject
    from app.modules.core.models.academic_year import AcademicYear
    from app.modules.core.models.school import School


class CurriculumStructure(Base):
    """What to teach: grade + subject → structured curriculum."""

    __tablename__ = "curriculum_structure"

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
    academic_year_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("academic_years.id"),
        nullable=False,
        comment="Scopes curriculum to an academic year",
    )
    grade_level: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        comment="Numeric grade level (0–12)",
    )
    subject_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("subjects.subject_id"),
        nullable=False,
        comment="FK to subjects.subject_id",
    )

    # ------------------------------------------------------------------
    # Core fields
    # ------------------------------------------------------------------
    curriculum_name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        comment="Human-readable curriculum label",
    )
    board_affiliation: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
        comment="Board name, e.g. CBSE, ICSE, State",
    )
    structure_data: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        comment="Unit/chapter breakdown as JSON",
    )
    total_estimated_hours: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
        comment="Total teaching hours estimated for the curriculum",
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        server_default="true",
        comment="Whether this curriculum entry is active",
    )

    # ------------------------------------------------------------------
    # Audit
    # ------------------------------------------------------------------
    created_by: Mapped[Any | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("profiles.user_id"),
        nullable=True,
        comment="FK to profiles.user_id — who created this record",
    )
    created_at: Mapped[dt.datetime | None] = mapped_column(
        server_default=func.now(),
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

    # ------------------------------------------------------------------
    # Indexes
    # ------------------------------------------------------------------
    __table_args__ = (
        Index(
            "idx_curriculum_grade",
            "school_id", "grade_level", "subject_id",
        ),
    )

    def __repr__(self) -> str:
        return (
            f"<CurriculumStructure(id={self.id}, school_id={self.school_id}, "
            f"grade={self.grade_level}, subject_id={self.subject_id})>"
        )