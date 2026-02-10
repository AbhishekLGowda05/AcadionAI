"""
StreamSubject Model — Many-to-Many: Stream ↔ Subject

Defines which subjects belong to which streams, with a flag indicating
whether the subject is compulsory within that stream.

Uses a composite primary key ``(stream_id, subject_id)`` — no surrogate PK.
Tenant isolation is inherited through the stream and subject FKs.
"""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.modules.academic.models.stream import Stream
    from app.modules.academic.models.subject import Subject


class StreamSubject(Base):
    """
    Stream ↔ Subject association with compulsory flag.

    Attributes
    ----------
    stream_id : int
        FK → ``streams.id``.  Part of composite PK.
    subject_id : int
        FK → ``subjects.subject_id``.  Part of composite PK.
    is_compulsory : bool | None
        Whether this subject is compulsory within the stream.
    created_at : datetime | None
        Row creation timestamp.
    """

    __tablename__ = "stream_subjects"

    # ------------------------------------------------------------------
    # Composite primary key
    # ------------------------------------------------------------------
    stream_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("streams.id"),
        primary_key=True,
        comment="FK to streams.id",
    )
    subject_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("subjects.subject_id"),
        primary_key=True,
        comment="FK to subjects.subject_id",
    )

    # ------------------------------------------------------------------
    # Core fields
    # ------------------------------------------------------------------
    is_compulsory: Mapped[bool | None] = mapped_column(
        Boolean,
        nullable=True,
        server_default="true",
        comment="Whether this subject is compulsory within the stream",
    )

    # ------------------------------------------------------------------
    # Timestamps
    # ------------------------------------------------------------------
    created_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        server_default=func.now(),
    )

    # ------------------------------------------------------------------
    # Relationships
    # ------------------------------------------------------------------
    stream: Mapped[Stream] = relationship(
        "Stream",
        lazy="noload",
    )
    subject: Mapped[Subject] = relationship(
        "Subject",
        lazy="noload",
    )

    # ------------------------------------------------------------------
    # Dunder methods
    # ------------------------------------------------------------------
    def __repr__(self) -> str:
        return (
            f"<StreamSubject(stream_id={self.stream_id}, "
            f"subject_id={self.subject_id}, "
            f"is_compulsory={self.is_compulsory})>"
        )