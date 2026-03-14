"""
StudentAchievement Model — Student Awards & Recognition

Maps to the ``student_achievements`` table which tracks awards, prizes,
and achievements for students.

Key DDL facts (from live Supabase):
  - PK is ``id`` (bigint), NOT ``achievement_id``
  - Date column is ``date_awarded``, NOT ``date_achieved``
  - ``academic_year_id`` is NOT NULL
  - ``is_verified`` defaults to TRUE
  - No ``level``, ``verified_by``, or ``verified_at`` columns
"""

from __future__ import annotations

import datetime as dt
import uuid as _uuid
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.modules.student_management.models.student import Student


class StudentAchievement(Base):
    """
    Student achievement / award record.

    Maps to ``student_achievements`` table (real DDL from Supabase).
    """

    __tablename__ = "student_achievements"

    # PK
    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True,
        comment="Auto-incrementing bigint primary key",
    )

    # Tenant & student link
    school_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("schools.school_id"),
        nullable=False,
        comment="FK → schools.school_id — tenant isolation key",
    )
    student_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("students.student_id"),
        nullable=False,
        comment="FK → students.student_id",
    )
    academic_year_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("academic_years.id"),
        nullable=False,
        comment="FK → academic_years.id — REQUIRED field",
    )

    # Achievement details
    title: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
        comment="Achievement title (max 200 chars)",
    )
    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="Detailed description of the achievement",
    )
    achievement_type: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True,
        comment="Type: academic, sports, cultural, co-curricular, other",
    )
    date_awarded: Mapped[dt.date | None] = mapped_column(
        Date,
        nullable=True,
        server_default=func.current_date(),
        comment="Date the achievement was awarded (defaults to today)",
    )
    points_awarded: Mapped[int] = mapped_column(
        Integer,
        default=0,
        comment="Points awarded (admin-set, not auto-calculated)",
    )
    is_verified: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        comment="Whether the achievement is verified (defaults TRUE in DB)",
    )
    awarded_by_user_id: Mapped[_uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("profiles.user_id"),
        nullable=True,
        comment="FK → profiles.user_id — who awarded this",
    )

    # Timestamps
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        comment="Row creation timestamp",
    )
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
        comment="Last modification timestamp",
    )

    # Category & certificates
    category_id: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
        comment="FK to achievement_categories (nullable)",
    )
    certificate_issued: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        comment="Whether a certificate has been issued",
    )
    certificate_number: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True,
        comment="Certificate number if issued",
    )
    certificate_url: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
        comment="URL to the certificate document",
    )

    # Relationship
    student: Mapped["Student"] = relationship(
        "Student",
        back_populates="achievements",
        lazy="select",
    )

    def __repr__(self) -> str:
        return (
            f"<StudentAchievement(id={self.id}, student_id={self.student_id}, "
            f"title={self.title!r})>"
        )
