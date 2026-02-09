"""
FeatureFlag & SchoolFeatureFlag Models — Feature Gating

``FeatureFlag`` defines individual features within modules (e.g.
"ai_report_card_generator" under the Academics module).

``SchoolFeatureFlag`` controls per-school enablement of each feature,
supporting manual overrides and audit trails.
"""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, String, Text, func
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.modules.core.models.module import Module
    from app.modules.core.models.school import School


class FeatureFlag(Base):
    """
    Defines a single feature that can be toggled on/off.

    Attributes
    ----------
    id : int
        Auto-incrementing primary key.
    module_id : int | None
        FK → ``modules.id``.  ``NULL`` for cross-module features.
    flag : str
        Unique feature key (e.g. ``"ai_report_card"``).
    description : str | None
        Human-readable description.
    default_enabled : bool
        Default state for new schools.
    requires_credits : bool
        Whether using this feature consumes AI credits.
    estimated_cost_per_use : Decimal
        Estimated cost in USD per invocation.
    """

    __tablename__ = "feature_flags"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )
    module_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("modules.id"),
        nullable=True,
        index=True,
        comment="NULL for cross-module features",
    )
    flag: Mapped[str] = mapped_column(
        String,
        nullable=False,
        comment="Unique feature key, e.g. 'ai_report_card'",
    )
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    default_enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default="false",
    )
    requires_credits: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default="false",
        comment="Whether this feature consumes AI credits",
    )
    estimated_cost_per_use: Mapped[float] = mapped_column(
        Numeric,
        nullable=False,
        server_default="0.00",
        comment="Estimated USD cost per invocation",
    )

    # ------------------------------------------------------------------
    # Relationships
    # ------------------------------------------------------------------
    module: Mapped[Module | None] = relationship(
        "Module",
        back_populates="feature_flags",
        lazy="noload",
    )
    school_feature_flags: Mapped[list[SchoolFeatureFlag]] = relationship(
        "SchoolFeatureFlag",
        back_populates="feature_flag",
        lazy="noload",
    )

    def __repr__(self) -> str:
        return f"<FeatureFlag(id={self.id}, flag={self.flag!r})>"


class SchoolFeatureFlag(Base):
    """
    Per-school enablement of a feature flag.

    Attributes
    ----------
    id : int
        Auto-incrementing primary key.
    school_id : int
        FK → ``schools.school_id``.
    feature_flag_id : int
        FK → ``feature_flags.id``.
    enabled : bool
        Current state.
    manually_disabled : bool
        Whether an admin explicitly disabled it.
    disabled_reason : str | None
        Why it was disabled.
    enabled_by : UUID | None
        FK → ``profiles.user_id`` — who toggled it.
    updated_at : datetime
        Last state change.
    """

    __tablename__ = "school_feature_flags"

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
    feature_flag_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("feature_flags.id"),
        nullable=False,
        index=True,
    )
    enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default="false",
    )
    manually_disabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default="false",
    )
    disabled_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    enabled_by: Mapped[UUID | None] = mapped_column(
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
        back_populates="school_feature_flags",
        lazy="noload",
    )
    feature_flag: Mapped[FeatureFlag] = relationship(
        "FeatureFlag",
        back_populates="school_feature_flags",
        lazy="selectin",
    )

    def __repr__(self) -> str:
        return (
            f"<SchoolFeatureFlag(id={self.id}, school_id={self.school_id}, "
            f"feature_flag_id={self.feature_flag_id}, enabled={self.enabled})>"
        )
