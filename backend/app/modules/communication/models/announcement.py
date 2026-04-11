"""
Communication Module — Announcement ORM Model

Maps to the ``announcements`` table (base schema + migration
``20260404100000_communication_module_enhancement``).
"""

from __future__ import annotations

import datetime as dt
import uuid
from typing import TYPE_CHECKING

from sqlalchemy import ARRAY, Boolean, DateTime, ForeignKey, Integer, String, Text, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.mixins import SchoolIsolatedMixin
from app.db.base import Base

if TYPE_CHECKING:
    from app.modules.academic.models.classes import Class
    from app.modules.academic.models.subjects import Subject
    from app.modules.communication.models.message_reaction import MessageReaction
    from app.modules.core.models.academic_year import AcademicYear
    from app.modules.core.models.profile import Profile


class Announcement(Base, SchoolIsolatedMixin):
    """School broadcast message (one-way)."""

    __tablename__ = "announcements"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )

    title: Mapped[str] = mapped_column(
        String,
        nullable=False,
    )

    content: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    attachment_urls: Mapped[list[str] | None] = mapped_column(
        ARRAY(Text),
        nullable=True,
    )

    target_audience: Mapped[str | None] = mapped_column(
        String,
        nullable=True,
    )

    target_grade_levels: Mapped[list[int] | None] = mapped_column(
        ARRAY(Integer),
        nullable=True,
    )

    class_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("classes.class_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    subject_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("subjects.subject_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    academic_year_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("academic_years.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("true"),
    )

    priority: Mapped[str | None] = mapped_column(
        String,
        nullable=True,
        server_default=text("'normal'"),
    )

    requires_approval: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("false"),
    )

    approval_status: Mapped[str | None] = mapped_column(
        String,
        nullable=True,
        server_default=text("'draft'"),
    )

    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("profiles.user_id", ondelete="SET NULL"),
        nullable=True,
    )

    published_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("profiles.user_id", ondelete="SET NULL"),
        nullable=True,
    )

    reaction_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("0"),
    )

    view_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("0"),
    )

    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    class_: Mapped["Class | None"] = relationship(
        "Class",
        foreign_keys=[class_id],
        lazy="joined",
        back_populates="announcements",
    )

    subject: Mapped["Subject | None"] = relationship(
        "Subject",
        foreign_keys=[subject_id],
        lazy="joined",
        back_populates="announcements",
    )

    academic_year: Mapped["AcademicYear | None"] = relationship(
        "AcademicYear",
        foreign_keys=[academic_year_id],
        lazy="joined",
        back_populates="announcements",
    )

    creator: Mapped["Profile | None"] = relationship(
        "Profile",
        foreign_keys=[created_by],
        lazy="joined",
        back_populates="created_announcements",
    )

    approver: Mapped["Profile | None"] = relationship(
        "Profile",
        foreign_keys=[approved_by],
        lazy="joined",
        back_populates="approved_announcements",
    )

    reactions: Mapped[list["MessageReaction"]] = relationship(
        "MessageReaction",
        back_populates="announcement",
        lazy="selectin",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return (
            f"<Announcement id={self.id} school={self.school_id} "
            f"title={self.title!r} status={self.approval_status!r} "
            f"audience={self.target_audience!r}>"
        )
