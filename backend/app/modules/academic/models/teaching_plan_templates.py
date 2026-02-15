"""
TeachingPlanTemplate Model

A reusable blueprint for teaching plans.  Teachers or admins create
templates that can be cloned into concrete ``TeachingPlan`` rows each
academic year.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    Boolean,
    ForeignKey,
    Integer,
    String,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    import datetime as dt

    from app.modules.academic.models.subjects import Subject
    from app.modules.core.models.school import School


class TeachingPlanTemplate(Base):
    """Reusable teaching plan blueprint."""

    __tablename__ = "teaching_plan_templates"

    # ------------------------------------------------------------------
    # Primary key
    # ------------------------------------------------------------------
    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    # ------------------------------------------------------------------
    # Tenant
    # ------------------------------------------------------------------
    school_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("schools.school_id"),
        nullable=False,
        comment="Tenant isolation key",
    )

    # ------------------------------------------------------------------
    # Core fields
    # ------------------------------------------------------------------
    template_name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        comment="Human-readable template label",
    )
    subject_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("subjects.subject_id"),
        nullable=True,
        comment="Optional FK — template may be subject-agnostic",
    )
    applicable_grades: Mapped[list[int] | None] = mapped_column(
        ARRAY(Integer),
        nullable=True,
        comment="Grade levels this template applies to",
    )
    template_structure: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        comment="JSON blueprint describing plan structure",
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        server_default="true",
        comment="Whether this template is currently usable",
    )

    # ------------------------------------------------------------------
    # Timestamps
    # ------------------------------------------------------------------
    created_at: Mapped[dt.datetime | None] = mapped_column(
        server_default=func.now(),
    )

    # ------------------------------------------------------------------
    # Relationships
    # ------------------------------------------------------------------
    school: Mapped[School] = relationship(
        "School", foreign_keys=[school_id], lazy="noload",
    )
    subject: Mapped[Subject | None] = relationship(
        "Subject", foreign_keys=[subject_id], lazy="noload",
    )

    def __repr__(self) -> str:
        return (
            f"<TeachingPlanTemplate(id={self.id}, school_id={self.school_id}, "
            f"name='{self.template_name}')>"
        )