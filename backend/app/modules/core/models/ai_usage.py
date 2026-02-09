"""
AI Usage Models — Quota Management & Usage Tracking

``SchoolAIQuota`` stores per-school AI credit limits, spend caps, and
current-month counters.

``AIUsageRecord`` logs every AI feature invocation with cost, token counts,
latency, and status.  This is a **partitioned table** — monthly partitions
exist in PostgreSQL, but SQLAlchemy queries the parent table and the DB
routes rows automatically.
"""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import INET, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.modules.core.models.feature_flag import FeatureFlag
    from app.modules.core.models.profile import Profile
    from app.modules.core.models.school import School


class SchoolAIQuota(Base):
    """
    Per-school AI quota configuration and current-month usage counters.

    The ``school_id`` column has a UNIQUE constraint — every school has at
    most one quota row.

    Attributes
    ----------
    id : int
        Auto-incrementing primary key.
    school_id : int
        FK → ``schools.school_id`` (UNIQUE).
    ai_credits_monthly : int
        Total AI credits allocated per month.
    ai_requests_per_minute : int
        Rate-limit for AI requests.
    concurrent_agent_jobs : int
        Max simultaneous AI agent jobs.
    monthly_limit_usd : Decimal
        Hard spend cap in USD.
    usage_alert_threshold_pct : int
        Percentage at which to fire an alert (CHECK: 50–100).
    credits_used_current_month : int
        Rolling counter reset on ``reset_day``.
    usd_spent_current_month : Decimal
        Rolling cost counter.
    last_reset_at : datetime
        When counters were last zeroed.
    reset_day : int
        Day of month for counter reset (CHECK: 1–28).
    auto_disable_on_limit : bool
        Whether to block AI once limit is hit.
    created_at, updated_at : datetime
        Row timestamps.
    """

    __tablename__ = "school_ai_quotas"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )
    school_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("schools.school_id"),
        nullable=False,
        unique=True,
        index=True,
        comment="One quota row per school",
    )
    ai_credits_monthly: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default="0",
        comment="Total AI credits per month",
    )
    ai_requests_per_minute: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default="5",
        comment="Per-school AI rate limit",
    )
    concurrent_agent_jobs: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default="2",
        comment="Max simultaneous AI agent jobs",
    )
    monthly_limit_usd: Mapped[float] = mapped_column(
        Numeric,
        nullable=False,
        server_default="100.00",
        comment="Hard spend cap in USD per month",
    )
    usage_alert_threshold_pct: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default="80",
        comment="CHECK: 50 ≤ value ≤ 100 — percentage to trigger alert",
    )
    credits_used_current_month: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default="0",
    )
    usd_spent_current_month: Mapped[float] = mapped_column(
        Numeric,
        nullable=False,
        server_default="0.00",
    )
    last_reset_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    reset_day: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default="1",
        comment="CHECK: 1 ≤ value ≤ 28 — day of month for counter reset",
    )
    auto_disable_on_limit: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default="true",
        comment="Block AI requests once limit is reached",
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
        back_populates="ai_quota",
        lazy="noload",
    )

    def __repr__(self) -> str:
        return (
            f"<SchoolAIQuota(id={self.id}, school_id={self.school_id}, "
            f"credits={self.ai_credits_monthly})>"
        )


class AIUsageRecord(Base):
    """
    Logs a single AI feature invocation.

    **Partitioned table** — monthly partitions are managed by PostgreSQL.
    The composite PK ``(id, created_at)`` enables partition pruning.

    Attributes
    ----------
    id : int
        Auto-incrementing (from shared sequence).
    school_id : int
        FK → ``schools.school_id``.
    user_id : UUID | None
        FK → ``profiles.user_id`` (NULL for system-initiated calls).
    feature : str
        Feature identifier (e.g. ``"ai_report_card"``).
    feature_flag_id : int | None
        FK → ``feature_flags.id``.
    credits_used : int
        Credits consumed.
    estimated_cost_usd : Decimal
        Pre-call cost estimate.
    actual_cost_usd : Decimal | None
        Post-call actual cost (may differ from estimate).
    provider : str | None
        AI provider (openrouter, openai, etc.).
    model : str | None
        Model identifier.
    prompt_tokens, completion_tokens, total_tokens : int | None
        Token counts.
    latency_ms : int | None
        End-to-end latency in milliseconds.
    request_id : UUID
        Unique request correlation ID.
    ip_address : str | None
        Caller IP (stored as ``inet``).
    status : str
        Outcome (success, error, rate_limited, etc.).
    error_message : str | None
        Error details if status ≠ success.
    created_at : datetime
        Timestamp (part of composite PK for partitioning).
    """

    __tablename__ = "ai_usage_records"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        primary_key=True,
        server_default=func.now(),
        comment="Part of composite PK — enables partition pruning",
    )
    school_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("schools.school_id"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("profiles.user_id"),
        nullable=True,
    )
    feature: Mapped[str] = mapped_column(
        String,
        nullable=False,
        comment="Feature identifier, e.g. 'ai_report_card'",
    )
    feature_flag_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("feature_flags.id"),
        nullable=True,
    )
    credits_used: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default="0",
    )
    estimated_cost_usd: Mapped[float] = mapped_column(
        Numeric,
        nullable=False,
        server_default="0.00",
    )
    actual_cost_usd: Mapped[float | None] = mapped_column(
        Numeric, nullable=True,
    )
    provider: Mapped[str | None] = mapped_column(String, nullable=True)
    model: Mapped[str | None] = mapped_column(String, nullable=True)
    prompt_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    completion_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    request_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        nullable=True,
        comment="Unique request correlation ID (gen_random_uuid default in DB)",
    )
    ip_address: Mapped[str | None] = mapped_column(
        INET, nullable=True,
    )
    status: Mapped[str] = mapped_column(
        String,
        nullable=False,
        comment="success | error | rate_limited | quota_exceeded",
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    # ------------------------------------------------------------------
    # Relationships
    # ------------------------------------------------------------------
    school: Mapped[School] = relationship(
        "School",
        back_populates="ai_usage_records",
        lazy="noload",
    )
    user: Mapped[Profile | None] = relationship(
        "Profile",
        lazy="noload",
    )
    feature_flag: Mapped[FeatureFlag | None] = relationship(
        "FeatureFlag",
        lazy="noload",
    )

    def __repr__(self) -> str:
        return (
            f"<AIUsageRecord(id={self.id}, school_id={self.school_id}, "
            f"feature={self.feature!r}, status={self.status!r})>"
        )
