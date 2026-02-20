"""
GradeDefinition model — maps to ``grade_definitions`` table.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class GradeDefinition(Base):
    __tablename__ = "grade_definitions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    school_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("schools.school_id"), nullable=False, index=True,
    )
    academic_year_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("academic_years.id"), nullable=True, index=True,
    )
    scale_id: Mapped[int] = mapped_column(
        ForeignKey("grading_scales.id", ondelete="CASCADE"),
        nullable=False,
    )
    grade_name: Mapped[str] = mapped_column(String(20), nullable=False)
    min_percentage: Mapped[Decimal] = mapped_column(Numeric, nullable=False)
    max_percentage: Mapped[Decimal] = mapped_column(Numeric, nullable=False)
    grade_point: Mapped[Decimal | None] = mapped_column(Numeric, nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_pass: Mapped[bool | None] = mapped_column(
        Boolean, server_default="true",
    )
    created_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now(),
    )