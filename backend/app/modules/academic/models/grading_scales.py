"""
GradingScale model — maps to ``grading_scales`` table.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class GradingScale(Base):
    __tablename__ = "grading_scales"
    __table_args__ = (
        CheckConstraint(
            "scale_type IN ('percentage', 'gpa', 'letter', 'custom')",
            name="grading_scales_scale_type_check",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    school_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("schools.school_id"), nullable=False, index=True,
    )
    academic_year_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("academic_years.id"), nullable=True, index=True,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    scale_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    min_value: Mapped[Decimal | None] = mapped_column(Numeric, nullable=True)
    max_value: Mapped[Decimal | None] = mapped_column(Numeric, nullable=True)
    is_active: Mapped[bool | None] = mapped_column(
        Boolean, server_default="true",
    )
    created_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now(),
    )