"""
Communication Module — TicketNumberSequence ORM Model

Maps to ``ticket_number_sequences`` (``20260404100000_communication_module_enhancement``).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Integer, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.mixins import SchoolIsolatedMixin, TimestampMixin
from app.db.base import Base

if TYPE_CHECKING:
    from app.modules.core.models.academic_year import AcademicYear


class TicketNumberSequence(Base, SchoolIsolatedMixin, TimestampMixin):
    """Per-school, per-academic-year ticket number counter."""

    __tablename__ = "ticket_number_sequences"

    __table_args__ = (
        UniqueConstraint(
            "school_id",
            "academic_year_id",
            name="uq_ticket_number_sequences",
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )

    academic_year_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("academic_years.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    prefix: Mapped[str] = mapped_column(
        String(10),
        nullable=False,
        server_default=text("'TCK'"),
    )

    last_sequence: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("0"),
    )

    academic_year: Mapped["AcademicYear"] = relationship(
        "AcademicYear",
        foreign_keys=[academic_year_id],
        lazy="noload",
        back_populates="ticket_number_sequences",
    )

    def __repr__(self) -> str:
        return (
            f"<TicketNumberSequence id={self.id} "
            f"school_id={self.school_id} "
            f"academic_year_id={self.academic_year_id} "
            f"prefix={self.prefix!r} "
            f"last_sequence={self.last_sequence}>"
        )
