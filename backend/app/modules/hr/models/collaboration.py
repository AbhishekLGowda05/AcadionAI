"""
Staff Collaboration Models

Social wall (posts, comments, likes), task management,
and inventory assignments.

Tables
------
- ``staff_wall_posts`` — announcements, updates, achievements
- ``staff_wall_comments`` — threaded comments on posts
- ``staff_wall_likes`` — like/reaction on posts (composite PK)
- ``staff_tasks`` — task assignments between staff
- ``staff_inventory_assignments`` — school assets assigned to staff
"""

from __future__ import annotations

import datetime as dt
import uuid

from sqlalchemy import (
    UUID as SA_UUID,
    BigInteger,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.mixins import SchoolIsolatedMixin
from app.db.base import Base


# ======================================================================
# StaffWallPost
# ======================================================================

class StaffWallPost(Base, SchoolIsolatedMixin):
    """Announcement, update, achievement, or question on the staff wall."""

    __tablename__ = "staff_wall_posts"

    # PK
    id: Mapped[int] = mapped_column(
        BigInteger, primary_key=True, autoincrement=True,
    )

    # Columns
    post_type: Mapped[str | None] = mapped_column(
        String, nullable=True,
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)
    image_urls: Mapped[list[str] | None] = mapped_column(
        ARRAY(String), nullable=True,
    )
    document_urls: Mapped[list[str] | None] = mapped_column(
        ARRAY(String), nullable=True,
    )
    visibility: Mapped[str | None] = mapped_column(
        String, default="all",
    )
    target_department: Mapped[str | None] = mapped_column(String, nullable=True)
    is_pinned: Mapped[bool | None] = mapped_column(Boolean, default=False)

    # Cross-module FK — string only, no relationship
    posted_by: Mapped[uuid.UUID | None] = mapped_column(
        SA_UUID(as_uuid=True),
        ForeignKey("profiles.user_id"),
        nullable=True,
    )

    posted_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now(),
    )

    # ── Intra-module relationships ────────────────────────────────────
    comments: Mapped[list["StaffWallComment"]] = relationship(
        "StaffWallComment",
        back_populates="post",
        lazy="selectin",
        cascade="all, delete-orphan",
    )
    likes: Mapped[list["StaffWallLike"]] = relationship(
        "StaffWallLike",
        back_populates="post",
        lazy="selectin",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<StaffWallPost id={self.id} type={self.post_type!r} school={self.school_id}>"


# ======================================================================
# StaffWallComment
# ======================================================================

class StaffWallComment(Base, SchoolIsolatedMixin):
    """Threaded comment on a staff wall post."""

    __tablename__ = "staff_wall_comments"

    # PK
    id: Mapped[int] = mapped_column(
        BigInteger, primary_key=True, autoincrement=True,
    )

    # FK → staff_wall_posts (intra-module)
    post_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("staff_wall_posts.id"),
        nullable=False,
    )

    # Columns
    comment_text: Mapped[str] = mapped_column(Text, nullable=False)

    # Cross-module FK — string only, no relationship
    commented_by: Mapped[uuid.UUID | None] = mapped_column(
        SA_UUID(as_uuid=True),
        ForeignKey("profiles.user_id"),
        nullable=True,
    )

    commented_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now(),
    )

    # ── Intra-module relationship ─────────────────────────────────────
    post: Mapped["StaffWallPost"] = relationship(
        "StaffWallPost",
        back_populates="comments",
        lazy="joined",
    )

    def __repr__(self) -> str:
        return f"<StaffWallComment id={self.id} post={self.post_id}>"


# ======================================================================
# StaffWallLike — Composite Primary Key (no surrogate id)
# ======================================================================

class StaffWallLike(Base, SchoolIsolatedMixin):
    """
    Like / reaction on a staff wall post.

    Uses a **composite primary key** of ``(post_id, user_id)`` —
    there is no surrogate ``id`` column.
    """

    __tablename__ = "staff_wall_likes"

    # Cross-module FK — string only, no relationship (school_id from mixin)

    # Composite PK columns
    post_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("staff_wall_posts.id"),
        primary_key=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        SA_UUID(as_uuid=True),
        ForeignKey("profiles.user_id"),
        primary_key=True,
    )

    # Columns
    liked_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now(),
    )

    # ── Intra-module relationship ─────────────────────────────────────
    post: Mapped["StaffWallPost"] = relationship(
        "StaffWallPost",
        back_populates="likes",
        lazy="joined",
    )

    def __repr__(self) -> str:
        return f"<StaffWallLike post={self.post_id} user={self.user_id}>"


# ======================================================================
# StaffTask
# ======================================================================

class StaffTask(Base, SchoolIsolatedMixin):
    """Task assigned to a staff member with priority and due date tracking."""

    __tablename__ = "staff_tasks"

    __table_args__ = (
        Index("ix_staff_tasks_school_assigned_due", "school_id", "assigned_to", "due_date"),
        Index("ix_staff_tasks_school_status", "school_id", "status"),
    )

    # PK
    id: Mapped[int] = mapped_column(
        BigInteger, primary_key=True, autoincrement=True,
    )

    # Columns
    title: Mapped[str] = mapped_column(String, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Cross-module FKs — string only, no relationships
    assigned_to: Mapped[uuid.UUID] = mapped_column(
        SA_UUID(as_uuid=True),
        ForeignKey("profiles.user_id"),
        nullable=False,
    )
    assigned_by: Mapped[uuid.UUID | None] = mapped_column(
        SA_UUID(as_uuid=True),
        ForeignKey("profiles.user_id"),
        nullable=True,
    )

    # Columns
    priority: Mapped[str | None] = mapped_column(
        String, default="medium",
    )
    status: Mapped[str | None] = mapped_column(
        String, default="assigned",
    )
    due_date: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    completed_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True,
    )
    attachment_urls: Mapped[list[str] | None] = mapped_column(
        ARRAY(String), nullable=True,
    )
    created_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now(),
    )

    def __repr__(self) -> str:
        return f"<StaffTask id={self.id} title={self.title!r} status={self.status!r}>"


# ======================================================================
# StaffInventoryAssignment
# ======================================================================

class StaffInventoryAssignment(Base, SchoolIsolatedMixin):
    """
    Tracks school assets (laptops, projectors, etc.) assigned to staff.

    ``inventory_item_id`` is a cross-module FK to ``inventory_items.id``
    (inventory module) — string FK only, no Python import or relationship.
    """

    __tablename__ = "staff_inventory_assignments"

    # PK
    id: Mapped[int] = mapped_column(
        Integer, primary_key=True, autoincrement=True,
    )

    # Cross-module FKs — string only, no relationships
    user_id: Mapped[uuid.UUID] = mapped_column(
        SA_UUID(as_uuid=True),
        ForeignKey("profiles.user_id"),
        nullable=False,
    )
    inventory_item_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("inventory_items.id"),
        nullable=True,
    )

    # Columns
    inventory_serial_number: Mapped[str | None] = mapped_column(String, nullable=True)
    assigned_date: Mapped[dt.date | None] = mapped_column(
        Date, server_default=func.current_date(),
    )
    return_date: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str | None] = mapped_column(
        String, default="assigned",
    )

    def __repr__(self) -> str:
        return f"<StaffInventoryAssignment id={self.id} user={self.user_id} item={self.inventory_item_id}>"
