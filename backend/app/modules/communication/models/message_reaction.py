"""
Communication Module — MessageReaction ORM Model

Maps to ``message_reactions`` (``20260404100000_communication_module_enhancement``).
"""

from __future__ import annotations

import datetime as dt
import uuid
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, DateTime, ForeignKey, Integer, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.mixins import SchoolIsolatedMixin
from app.db.base import Base

if TYPE_CHECKING:
    from app.modules.communication.models.announcement import Announcement
    from app.modules.core.models.profile import Profile


class MessageReaction(Base, SchoolIsolatedMixin):
    """One emoji reaction per user per announcement."""

    __tablename__ = "message_reactions"

    __table_args__ = (
        UniqueConstraint(
            "message_id",
            "user_id",
            name="uq_message_reactions_user_message",
        ),
    )

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True,
    )

    message_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("announcements.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("profiles.user_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    reaction: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    announcement: Mapped["Announcement"] = relationship(
        "Announcement",
        foreign_keys=[message_id],
        lazy="joined",
        back_populates="reactions",
    )

    user: Mapped["Profile"] = relationship(
        "Profile",
        foreign_keys=[user_id],
        lazy="joined",
        back_populates="message_reactions",
    )

    def __repr__(self) -> str:
        return (
            f"<MessageReaction id={self.id} "
            f"announcement={self.message_id} "
            f"user={self.user_id} "
            f"reaction={self.reaction!r}>"
        )
