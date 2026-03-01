"""
Settings Models — School Settings, User Preferences & Config Cache

``SchoolSetting`` stores per-school key-value configuration pairs.

``UserPreference`` stores per-user preferences (theme, language, timezone,
notification settings).

``SchoolConfigCache`` is a materialized / pre-computed snapshot of a
school's full configuration (modules, quotas, billing) used for fast
reads and cache invalidation.
"""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING, Any
from uuid import UUID

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.modules.core.models.profile import Profile
    from app.modules.core.models.school import School


class SchoolSetting(Base):
    """
    Per-school key-value configuration.

    Attributes
    ----------
    id : int
        Auto-incrementing primary key.
    school_id : int
        FK → ``schools.school_id``.
    setting_key : str
        Configuration key (e.g. ``"sms_provider"``).
    setting_value : dict
        JSON value.
    description : str | None
        Human-readable description of this setting.
    is_encrypted : bool
        Whether the value is stored encrypted.
    updated_by : UUID | None
        FK → ``profiles.user_id`` — who last modified it.
    updated_at : datetime
        Last modification timestamp.
    """

    __tablename__ = "school_settings"
    __table_args__ = (
        UniqueConstraint("school_id", "setting_key", name="uq_school_setting"),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )
    school_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("schools.school_id"),
        nullable=False,
        index=True,
    )
    setting_key: Mapped[str] = mapped_column(
        String,
        nullable=False,
        comment="Configuration key, e.g. 'sms_provider'",
    )
    setting_value: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
    )
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_encrypted: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default="false",
    )
    updated_by: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("profiles.user_id"),
        nullable=True,
    )
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    # ------------------------------------------------------------------
    # Relationships
    # ------------------------------------------------------------------
    school: Mapped[School] = relationship(
        "School",
        back_populates="settings",
        lazy="noload",
    )

    def __repr__(self) -> str:
        return (
            f"<SchoolSetting(id={self.id}, school_id={self.school_id}, "
            f"key={self.setting_key!r})>"
        )


class UserPreference(Base):
    """
    Per-user preferences (theme, language, timezone, notifications).

    The primary key is ``user_id`` (one row per user).

    Attributes
    ----------
    user_id : UUID
        PK / FK → ``profiles.user_id``.
    preferences : dict
        JSON blob with nested structure.
    updated_at : datetime
        Last modification.
    """

    __tablename__ = "user_preferences"

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("profiles.user_id"),
        primary_key=True,
    )
    preferences: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=(
            '{"theme": "light", "language": "en", "timezone": "Asia/Kolkata", '
            '"notifications": {"sms": true, "push": true, "email": true}}'
        ),
    )
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    # ------------------------------------------------------------------
    # Relationships
    # ------------------------------------------------------------------
    user: Mapped[Profile] = relationship(
        "Profile",
        back_populates="preference",
        lazy="noload",
    )

    def __repr__(self) -> str:
        return f"<UserPreference(user_id={self.user_id})>"


class SchoolConfigCache(Base):
    """
    Pre-computed snapshot of a school's full configuration.

    Used by the Redis cache layer for fast reads.  The ``config_json``
    column has a DB CHECK ensuring it contains ``modules``, ``quotas``,
    and ``billing`` keys.

    Attributes
    ----------
    school_id : int
        PK / FK → ``schools.school_id``.
    config_json : dict
        Full configuration snapshot (CHECK: must have modules, quotas, billing).
    config_version : str
        Version tag for cache invalidation (e.g. a hash or timestamp).
    last_updated : datetime
        When the cache was last refreshed.
    cache_invalidated_at : datetime | None
        When the cache was explicitly invalidated.
    """

    __tablename__ = "school_config_cache"

    school_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("schools.school_id"),
        primary_key=True,
    )
    config_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        comment="CHECK: must contain 'modules', 'quotas', and 'billing' keys",
    )
    config_version: Mapped[str] = mapped_column(
        String,
        nullable=False,
        comment="Version tag for cache invalidation",
    )
    last_updated: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    cache_invalidated_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True,
    )

    # ------------------------------------------------------------------
    # Relationships
    # ------------------------------------------------------------------
    school: Mapped[School] = relationship(
        "School",
        back_populates="config_cache",
        lazy="noload",
    )

    def __repr__(self) -> str:
        return (
            f"<SchoolConfigCache(school_id={self.school_id}, "
            f"version={self.config_version!r})>"
        )
