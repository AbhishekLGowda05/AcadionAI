"""
Module & SchoolModule Models — Platform Module Management

``Module`` defines the set of available modules (Academics, Finance, LMS, etc.)
in the platform catalogue.

``SchoolModule`` records which modules each school has enabled, on which plan,
and with what settings.

Design notes:
- ``Module`` is a global table — NOT school-scoped.
- ``SchoolModule`` is school-scoped and carries subscription metadata
  (plan tier, expiry, auto-renewal).
"""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING, Any
from uuid import UUID

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.modules.core.models.feature_flag import FeatureFlag
    from app.modules.core.models.school import School


class Module(Base):
    """
    Platform module catalogue entry (e.g. "academics", "finance", "lms").

    Attributes
    ----------
    id : int
        Auto-incrementing primary key.
    slug : str
        Unique URL-safe identifier. CHECK: ``^[a-z][a-z0-9_]*$``.
    name : str
        Human-readable module name.
    description : str | None
        What the module does.
    category : str | None
        Grouping category.
    base_cost_monthly : Decimal
        Base subscription cost per month.
    is_ai_powered : bool
        Whether this module uses AI features (affects quota).
    default_enabled : bool
        Whether the module is enabled by default for new schools.
    created_at : datetime
        Row creation timestamp.
    """

    __tablename__ = "modules"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )
    slug: Mapped[str] = mapped_column(
        String,
        nullable=False,
        unique=True,
        comment="URL-safe identifier — CHECK: ^[a-z][a-z0-9_]*$",
    )
    name: Mapped[str] = mapped_column(
        String,
        nullable=False,
    )
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    category: Mapped[str | None] = mapped_column(String, nullable=True)
    base_cost_monthly: Mapped[float] = mapped_column(
        Numeric,
        nullable=False,
        server_default="0.00",
        comment="Base subscription cost per month",
    )
    is_ai_powered: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default="false",
        comment="Whether this module consumes AI quota",
    )
    default_enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default="false",
    )
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    # ------------------------------------------------------------------
    # Relationships
    # ------------------------------------------------------------------
    feature_flags: Mapped[list[FeatureFlag]] = relationship(
        "FeatureFlag",
        back_populates="module",
        lazy="noload",
    )
    school_modules: Mapped[list[SchoolModule]] = relationship(
        "SchoolModule",
        back_populates="module",
        lazy="noload",
    )

    def __repr__(self) -> str:
        return f"<Module(id={self.id}, slug={self.slug!r})>"


class SchoolModule(Base):
    """
    Links a school to an enabled module with subscription metadata.

    Attributes
    ----------
    id : int
        Auto-incrementing primary key.
    school_id : int
        FK → ``schools.school_id``.
    module_id : int
        FK → ``modules.id``.
    enabled : bool
        Whether the module is currently active for this school.
    plan : str | None
        Subscription tier (basic / pro / enterprise / trial / custom).
    settings : dict
        Per-school module configuration overrides.
    enabled_at : datetime | None
        When the module was enabled.
    expires_at : datetime | None
        Subscription expiry.
    auto_renew : bool
        Whether to auto-renew on expiry.
    enabled_by : UUID | None
        FK → ``profiles.user_id``.
    created_at, updated_at : datetime
        Row timestamps.
    """

    __tablename__ = "school_modules"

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
    module_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("modules.id"),
        nullable=False,
        index=True,
    )
    enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default="false",
    )
    plan: Mapped[str | None] = mapped_column(
        String,
        nullable=True,
        comment="CHECK: basic | pro | enterprise | trial | custom",
    )
    settings: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        server_default="{}",
        comment="Per-school module configuration overrides",
    )
    enabled_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True,
    )
    expires_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True,
    )
    auto_renew: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default="true",
    )
    enabled_by: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("profiles.user_id"),
        nullable=True,
    )
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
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
        back_populates="school_modules",
        lazy="noload",
    )
    module: Mapped[Module] = relationship(
        "Module",
        back_populates="school_modules",
        lazy="selectin",
    )

    def __repr__(self) -> str:
        return (
            f"<SchoolModule(id={self.id}, school_id={self.school_id}, "
            f"module_id={self.module_id}, enabled={self.enabled})>"
        )
