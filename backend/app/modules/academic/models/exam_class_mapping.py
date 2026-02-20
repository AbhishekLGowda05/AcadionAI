"""
ExamClassMapping model — maps to ``exam_class_mapping`` table.
"""

from __future__ import annotations

import datetime as dt

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class ExamClassMapping(Base):
    __tablename__ = "exam_class_mapping"
    __table_args__ = (
        UniqueConstraint("exam_id", "class_id", name="unique_exam_class_pair"),
        Index("idx_exam_mapping_lookup", "exam_id", "class_id"),
    )

    id: Mapped[int] = mapped_column(
        BigInteger, primary_key=True, autoincrement=True,
    )
    exam_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("exams.id"), nullable=False,
    )
    class_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("classes.class_id"), nullable=False, index=True,
    )
    is_active: Mapped[bool | None] = mapped_column(
        Boolean, server_default="true",
    )
    created_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now(),
    )

    # ── relationships ──────────────────────────────────────────
    exam: Mapped["Exam"] = relationship(
        "Exam", back_populates="class_mappings", lazy="selectin",
    )