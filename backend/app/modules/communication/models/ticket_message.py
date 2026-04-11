"""
Communication Module — TicketMessage ORM Model

Maps to ``ticket_messages`` (``20260404100000_communication_module_enhancement``).
"""

from __future__ import annotations

import datetime as dt
import uuid
from typing import TYPE_CHECKING, Any

from sqlalchemy import ARRAY, BigInteger, Boolean, DateTime, Enum as SAEnum, ForeignKey, String, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.mixins import SchoolIsolatedMixin
from app.db.base import Base

if TYPE_CHECKING:
    from app.modules.communication.models.ticket import Ticket
    from app.modules.core.models.profile import Profile


class TicketMessage(Base, SchoolIsolatedMixin):
    """Single message in a ticket thread."""

    __tablename__ = "ticket_messages"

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

    sender_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("profiles.user_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    message_type: Mapped[str] = mapped_column(
        SAEnum(
            "user_message",
            "internal_note",
            "system_event",
            name="ticket_message_type",
            create_type=False,
        ),
        nullable=False,
        server_default=text("'user_message'"),
    )

    message: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    attachment_urls: Mapped[list[str] | None] = mapped_column(
        ARRAY(Text),
        nullable=True,
    )

    is_read: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("false"),
    )

    read_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    event_type: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    event_metadata: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB,
        nullable=True,
    )

    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    ticket: Mapped["Ticket"] = relationship(
        "Ticket",
        foreign_keys=[ticket_id],
        lazy="joined",
        back_populates="messages",
    )

    sender: Mapped["Profile | None"] = relationship(
        "Profile",
        foreign_keys=[sender_id],
        lazy="joined",
        back_populates="ticket_messages",
    )

    def __repr__(self) -> str:
        preview = self.message[:50] + "..." if len(self.message) > 50 else self.message
        return (
            f"<TicketMessage id={self.id} ticket_id={self.ticket_id} "
            f"sender_id={self.sender_id} preview={preview!r}>"
        )
