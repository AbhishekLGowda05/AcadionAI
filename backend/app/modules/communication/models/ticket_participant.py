"""
Communication Module — TicketParticipant ORM Model

Maps to ``ticket_participants`` (``20260404100000_communication_module_enhancement``).
"""

from __future__ import annotations

import datetime as dt
import uuid
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, Boolean, DateTime, Enum as SAEnum, ForeignKey, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.mixins import SchoolIsolatedMixin
from app.db.base import Base

if TYPE_CHECKING:
    from app.modules.communication.models.ticket import Ticket
    from app.modules.core.models.profile import Profile


class TicketParticipant(Base, SchoolIsolatedMixin):
    """User participating in a ticket thread."""

    __tablename__ = "ticket_participants"

    __table_args__ = (
        UniqueConstraint(
            "ticket_id",
            "user_id",
            name="uq_ticket_participants_user_ticket",
        ),
    )

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True,
    )

    ticket_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("tickets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("profiles.user_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    added_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("profiles.user_id", ondelete="SET NULL"),
        nullable=True,
    )

    participant_role: Mapped[str] = mapped_column(
        SAEnum(
            "creator",
            "assignee",
            "observer",
            "collaborator",
            name="ticket_participant_role",
            create_type=False,
        ),
        nullable=False,
        server_default=text("'observer'"),
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("true"),
    )

    removed_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    added_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    ticket: Mapped["Ticket"] = relationship(
        "Ticket",
        foreign_keys=[ticket_id],
        lazy="joined",
        back_populates="participants",
    )

    user: Mapped["Profile"] = relationship(
        "Profile",
        foreign_keys=[user_id],
        lazy="joined",
        back_populates="ticket_participations",
    )

    adder: Mapped["Profile | None"] = relationship(
        "Profile",
        foreign_keys=[added_by],
        lazy="joined",
        back_populates="added_ticket_participants",
    )

    def __repr__(self) -> str:
        return (
            f"<TicketParticipant id={self.id} "
            f"ticket_id={self.ticket_id} "
            f"user_id={self.user_id} "
            f"role={self.participant_role!r} "
            f"is_active={self.is_active}>"
        )
