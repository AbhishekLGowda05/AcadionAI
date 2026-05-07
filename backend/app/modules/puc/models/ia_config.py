"""School-defined IA component configuration (source of truth for component_key)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, Numeric, SmallInteger, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.modules.academic.models.subjects import Subject
    from app.modules.core.models.academic_year import AcademicYear
    from app.modules.core.models.school import School


class PucIaConfig(Base):
    __tablename__ = "puc_ia_config"
    __table_args__ = (
        UniqueConstraint(
            "school_id",
            "academic_year_id",
            "subject_id",
            "component_key",
            name="uq_puc_ia_config",
        ),
        CheckConstraint("max_marks > 0", name="chk_puc_ia_config_max"),
        CheckConstraint("weightage > 0", name="chk_puc_ia_config_weightage"),
        CheckConstraint(
            "component_key ~ '^[a-z0-9_]+$'",
            name="chk_puc_ia_config_component_key",
        ),
        Index("idx_puc_ia_config_school_year", "school_id", "academic_year_id"),
        Index(
            "idx_puc_ia_config_subject",
            "school_id",
            "academic_year_id",
            "subject_id",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    school_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("schools.school_id", ondelete="CASCADE"),
        nullable=False,
    )
    academic_year_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("academic_years.id", ondelete="CASCADE"),
        nullable=False,
    )
    subject_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("subjects.subject_id", ondelete="CASCADE"),
        nullable=True,
    )
    component_key: Mapped[str] = mapped_column(String(50), nullable=False)
    display_name: Mapped[str] = mapped_column(String(100), nullable=False)
    max_marks: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    weightage: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    display_order: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, server_default="0",
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="true",
    )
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
    subject: Mapped[Subject | None] = relationship("Subject", lazy="noload")

    def __repr__(self) -> str:
        return (
            f"<PucIaConfig(id={self.id}, component_key={self.component_key!r}, "
            f"school_id={self.school_id})>"
        )


__all__ = ["PucIaConfig"]
