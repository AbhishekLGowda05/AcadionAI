"""
Communication Module — Ticket ORM Model

Maps to ``tickets`` (``20260404100000_communication_module_enhancement``).
"""

from __future__ import annotations

import datetime as dt
import uuid
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Enum as SAEnum,
    ForeignKey,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.mixins import SchoolIsolatedMixin, TimestampMixin
from app.db.base import Base

if TYPE_CHECKING:
    from app.modules.communication.models.ticket_message import TicketMessage
    from app.modules.communication.models.ticket_participant import TicketParticipant
    from app.modules.core.models.academic_year import AcademicYear
    from app.modules.core.models.profile import Profile
    from app.modules.student_management.models.student import Student


class Ticket(Base, SchoolIsolatedMixin, TimestampMixin):
    """Support ticket for structured two-way communication."""

    __tablename__ = "tickets"

    __table_args__ = (
        UniqueConstraint(
            "school_id",
            "ticket_number",
            name="uq_tickets_number_per_school",
        ),
    )

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True,
    )

    ticket_number: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    title: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    category: Mapped[str] = mapped_column(
        SAEnum(
            "academic",
            "fees",
            "attendance",
            "transport",
            "behaviour",
            "health",
            "general",
            name="ticket_category_type",
            create_type=False,
        ),
        nullable=False,
        server_default=text("'general'"),
    )

    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("profiles.user_id", ondelete="RESTRICT"),
        nullable=False,
    )

    assigned_to: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("profiles.user_id", ondelete="SET NULL"),
        nullable=True,
    )

    student_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("students.student_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    academic_year_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("academic_years.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    priority: Mapped[str] = mapped_column(
        SAEnum(
            "low",
            "medium",
            "high",
            "urgent",
            name="ticket_priority",
            create_type=False,
        ),
        nullable=False,
        server_default=text("'medium'"),
    )

    status: Mapped[str] = mapped_column(
        SAEnum(
            "open",
            "in_progress",
            "waiting_on_parent",
            "waiting_on_school",
            "resolved",
            "closed",
            name="ticket_status",
            create_type=False,
        ),
        nullable=False,
        server_default=text("'open'"),
    )

    sla_due_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    first_response_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    resolved_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    resolved_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("profiles.user_id", ondelete="SET NULL"),
        nullable=True,
    )

    resolution_summary: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    rating: Mapped[int | None] = mapped_column(
        SmallInteger,
        nullable=True,
    )

    is_locked: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("false"),
    )

    creator: Mapped["Profile"] = relationship(
        "Profile",
        foreign_keys=[created_by],
        lazy="joined",
        back_populates="created_tickets",
    )

    assignee: Mapped["Profile | None"] = relationship(
        "Profile",
        foreign_keys=[assigned_to],
        lazy="joined",
        back_populates="assigned_tickets",
    )

    resolver: Mapped["Profile | None"] = relationship(
        "Profile",
        foreign_keys=[resolved_by],
        lazy="joined",
        back_populates="resolved_tickets",
    )

    student: Mapped["Student | None"] = relationship(
        "Student",
        foreign_keys=[student_id],
        lazy="joined",
        back_populates="tickets",
    )

    academic_year: Mapped["AcademicYear | None"] = relationship(
        "AcademicYear",
        foreign_keys=[academic_year_id],
        lazy="joined",
        back_populates="tickets",
    )

    messages: Mapped[list["TicketMessage"]] = relationship(
        "TicketMessage",
        back_populates="ticket",
        lazy="selectin",
        cascade="all, delete-orphan",
        order_by="TicketMessage.created_at",
    )

    participants: Mapped[list["TicketParticipant"]] = relationship(
        "TicketParticipant",
        back_populates="ticket",
        lazy="selectin",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        title_preview = (self.title[:30] + "...") if len(self.title) > 30 else self.title
        return (
            f"<Ticket(id={self.id}, school_id={self.school_id}, "
            f"title={title_preview!r}, status={self.status})>"
        )
