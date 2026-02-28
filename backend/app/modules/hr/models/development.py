"""
Professional Development & Feedback Models

Staff training records and 360-degree feedback cycles.

Tables
------
- ``staff_professional_development`` — workshops, certifications, courses
- ``staff_feedback_cycles`` — named review periods
- ``staff_feedback`` — individual feedback entries within a cycle
"""

from __future__ import annotations

import datetime as dt
import uuid

from sqlalchemy import (
    UUID as SA_UUID,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.mixins import SchoolIsolatedMixin
from app.db.base import Base


# ======================================================================
# StaffProfessionalDevelopment
# ======================================================================

class StaffProfessionalDevelopment(Base, SchoolIsolatedMixin):
    """Records professional development activities for staff members."""

    __tablename__ = "staff_professional_development"

    # PK
    id: Mapped[int] = mapped_column(
        Integer, primary_key=True, autoincrement=True,
    )

    # Cross-module FK — string only, no relationship
    user_id: Mapped[uuid.UUID] = mapped_column(
        SA_UUID(as_uuid=True),
        ForeignKey("profiles.user_id"),
        nullable=False,
    )

    # Columns
    activity_type: Mapped[str | None] = mapped_column(
        String, nullable=True,
    )
    title: Mapped[str] = mapped_column(String, nullable=False)
    organizer: Mapped[str | None] = mapped_column(String, nullable=True)
    start_date: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    end_date: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    duration_hours: Mapped[int | None] = mapped_column(Integer, nullable=True)
    skills_gained: Mapped[list[str] | None] = mapped_column(
        ARRAY(String), nullable=True,
    )
    certificate_url: Mapped[str | None] = mapped_column(String, nullable=True)
    status: Mapped[str | None] = mapped_column(
        String, default="completed",
    )
    created_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now(),
    )

    def __repr__(self) -> str:
        return f"<StaffProfessionalDevelopment id={self.id} title={self.title!r}>"


# ======================================================================
# StaffFeedbackCycle
# ======================================================================

class StaffFeedbackCycle(Base, SchoolIsolatedMixin):
    """Named review period during which feedback is collected."""

    __tablename__ = "staff_feedback_cycles"

    # PK
    id: Mapped[int] = mapped_column(
        Integer, primary_key=True, autoincrement=True,
    )

    # Columns
    cycle_name: Mapped[str] = mapped_column(String, nullable=False)
    start_date: Mapped[dt.date] = mapped_column(Date, nullable=False)
    end_date: Mapped[dt.date] = mapped_column(Date, nullable=False)
    is_active: Mapped[bool | None] = mapped_column(Boolean, default=True)
    created_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now(),
    )

    # ── Intra-module relationships ────────────────────────────────────
    feedbacks: Mapped[list["StaffFeedback"]] = relationship(
        "StaffFeedback",
        back_populates="cycle",
        lazy="selectin",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<StaffFeedbackCycle id={self.id} name={self.cycle_name!r} school={self.school_id}>"


# ======================================================================
# StaffFeedback
# ======================================================================

class StaffFeedback(Base, SchoolIsolatedMixin):
    """
    Individual feedback entry within a review cycle.

    ``ratings`` is a JSONB column storing structured scores,
    e.g. ``{"punctuality": 4, "communication": 5}``.
    """

    __tablename__ = "staff_feedback"

    # NOTE: uq_staff_feedback_cycle_reviewer_reviewee must be manually applied to the
    # existing DB via: ALTER TABLE staff_feedback ADD CONSTRAINT
    # uq_staff_feedback_cycle_reviewer_reviewee UNIQUE (cycle_id, reviewee_id, reviewer_id);
    # The model is pre-configured for when this is applied.
    __table_args__ = (
        UniqueConstraint(
            "cycle_id", "reviewee_id", "reviewer_id",
            name="uq_staff_feedback_cycle_reviewer_reviewee",
        ),
        Index("ix_staff_feedback_school_cycle", "school_id", "cycle_id"),
    )

    # PK
    id: Mapped[int] = mapped_column(
        Integer, primary_key=True, autoincrement=True,
    )

    # FK → staff_feedback_cycles (intra-module)
    cycle_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("staff_feedback_cycles.id"),
        nullable=False,
    )

    # Cross-module FKs — string only, no relationships
    reviewee_id: Mapped[uuid.UUID] = mapped_column(
        SA_UUID(as_uuid=True),
        ForeignKey("profiles.user_id"),
        nullable=False,
    )
    reviewer_id: Mapped[uuid.UUID] = mapped_column(
        SA_UUID(as_uuid=True),
        ForeignKey("profiles.user_id"),
        nullable=False,
    )

    # Columns
    feedback_type: Mapped[str | None] = mapped_column(
        String, nullable=True,
    )
    ratings: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    qualitative_feedback: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_submitted: Mapped[bool | None] = mapped_column(Boolean, default=False)
    submitted_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True,
    )

    # ── Intra-module relationship ─────────────────────────────────────
    cycle: Mapped["StaffFeedbackCycle"] = relationship(
        "StaffFeedbackCycle",
        back_populates="feedbacks",
        lazy="joined",
    )

    def __repr__(self) -> str:
        return f"<StaffFeedback id={self.id} cycle={self.cycle_id} reviewee={self.reviewee_id}>"
