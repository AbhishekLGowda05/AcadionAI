"""
ExamType model — maps to ``exam_types`` table.
"""

from __future__ import annotations

import datetime as dt

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class ExamType(Base):
    __tablename__ = "exam_types"
    __table_args__ = (
        UniqueConstraint("school_id", "type_name", name="exam_types_school_name_unique"),
    )

    exam_type_id: Mapped[int] = mapped_column(
        BigInteger, primary_key=True, autoincrement=True,
    )
    school_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("schools.school_id"), nullable=False, index=True,
    )
    type_name: Mapped[str] = mapped_column(String(255), nullable=False)
    code: Mapped[str | None] = mapped_column(String(50), nullable=True)
    weightage: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_active: Mapped[bool | None] = mapped_column(
        Boolean, server_default="true",
    )
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now(),
    )

    # ── relationships ──────────────────────────────────────────
    exams: Mapped[list["Exam"]] = relationship(
        "Exam", back_populates="exam_type", lazy="selectin",
    )