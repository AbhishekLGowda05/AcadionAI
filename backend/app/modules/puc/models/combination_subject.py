"""Subject line items for a PUC combination (roles, mark caps, periods)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.modules.puc.models.db_enums import PUC_PART_TYPE_DB, PUC_SUBJECT_ROLE_DB

if TYPE_CHECKING:
    from app.modules.academic.models.subjects import Subject
    from app.modules.puc.models.combination import PucCombination


class PucCombinationSubject(Base):
    __tablename__ = "puc_combination_subjects"
    __table_args__ = (
        UniqueConstraint(
            "combination_id",
            "subject_role",
            name="uq_puc_combo_subject_role",
        ),
        UniqueConstraint(
            "combination_id",
            "subject_id",
            name="uq_puc_combo_subject",
        ),
        Index("idx_puc_cs_combo", "combination_id"),
        Index("idx_puc_cs_subject", "subject_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    combination_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("puc_combinations.id", ondelete="CASCADE"),
        nullable=False,
    )
    subject_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("subjects.subject_id", ondelete="RESTRICT"),
        nullable=False,
    )
    part: Mapped[str] = mapped_column(PUC_PART_TYPE_DB, nullable=False)
    subject_role: Mapped[str] = mapped_column(PUC_SUBJECT_ROLE_DB, nullable=False)
    has_practical: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false",
    )
    theory_max_marks: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, server_default="70",
    )
    practical_max_marks: Mapped[Decimal | None] = mapped_column(
        Numeric(5, 2), nullable=True,
    )
    ia_max_marks: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, server_default="20",
    )
    periods_per_week: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, server_default="5",
    )
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(),
    )

    combination: Mapped[PucCombination] = relationship(
        "PucCombination",
        back_populates="combination_subjects",
        lazy="noload",
    )
    subject: Mapped[Subject] = relationship("Subject", lazy="noload")

    def __repr__(self) -> str:
        return (
            f"<PucCombinationSubject(id={self.id}, combination_id={self.combination_id}, "
            f"subject_id={self.subject_id})>"
        )


__all__ = ["PucCombinationSubject"]
