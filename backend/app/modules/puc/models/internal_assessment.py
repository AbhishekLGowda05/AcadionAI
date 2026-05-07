"""PUC internal assessment marks ledger (dynamic component_key)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import TYPE_CHECKING, Any
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.modules.academic.models.subjects import Subject
    from app.modules.core.models.academic_year import AcademicYear
    from app.modules.core.models.school import School
    from app.modules.student_management.models.student import Student


class PucInternalAssessment(Base):
    __tablename__ = "puc_internal_assessments"
    __table_args__ = (
        UniqueConstraint(
            "school_id",
            "student_id",
            "academic_year_id",
            "subject_id",
            "component_key",
            name="uq_puc_ia_component",
        ),
        CheckConstraint("max_marks > 0", name="chk_puc_ia_max_marks"),
        CheckConstraint(
            "marks_obtained IS NULL OR (marks_obtained >= 0 AND marks_obtained <= max_marks)",
            name="chk_puc_ia_marks_obtained",
        ),
        CheckConstraint(
            "component_key ~ '^[a-z0-9_]+$'",
            name="chk_puc_internal_assessments_component_key",
        ),
        Index(
            "idx_puc_ia_student_subject_year",
            "student_id",
            "subject_id",
            "academic_year_id",
        ),
        Index("idx_puc_ia_school_year", "school_id", "academic_year_id"),
        Index(
            "idx_puc_ia_locked",
            "school_id",
            "is_locked",
            postgresql_where=text("is_locked = true"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    school_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("schools.school_id", ondelete="CASCADE"),
        nullable=False,
    )
    student_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("students.student_id", ondelete="CASCADE"),
        nullable=False,
    )
    academic_year_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("academic_years.id", ondelete="CASCADE"),
        nullable=False,
    )
    subject_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("subjects.subject_id", ondelete="RESTRICT"),
        nullable=False,
    )
    component_key: Mapped[str] = mapped_column(String(50), nullable=False)
    max_marks: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    marks_obtained: Mapped[Decimal | None] = mapped_column(
        Numeric(5, 2), nullable=True,
    )
    assessment_date: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    assessed_by: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("profiles.user_id", ondelete="SET NULL"),
        nullable=True,
    )
    remarks: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_locked: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false",
    )
    last_modified_by: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("profiles.user_id", ondelete="SET NULL"),
        nullable=True,
    )
    change_log: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(),
    )
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(),
        onupdate=func.now(),
    )

    school: Mapped[School] = relationship("School", lazy="noload")
    academic_year: Mapped[AcademicYear] = relationship(
        "AcademicYear",
        lazy="noload",
    )
    student: Mapped[Student] = relationship("Student", lazy="noload")
    subject: Mapped[Subject] = relationship("Subject", lazy="noload")

    def __repr__(self) -> str:
        return (
            f"<PucInternalAssessment(id={self.id}, student_id={self.student_id}, "
            f"component_key={self.component_key!r})>"
        )


__all__ = ["PucInternalAssessment"]
