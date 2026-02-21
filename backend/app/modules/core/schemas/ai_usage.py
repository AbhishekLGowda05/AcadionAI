"""
AI Quota & Usage Schemas — AI Management API Contracts

``SchoolAIQuota`` manages per-school credit limits and spend caps.
``AIUsageRecord`` logs every AI feature invocation.

Schema inventory:
    - ``AIQuotaCreate``   — initial quota setup for a school
    - ``AIQuotaUpdate``   — partial update of quota configuration
    - ``AIQuotaResponse`` — full quota state (config + current usage)
    - ``AIUsageResponse`` — single AI usage record
    - ``AIUsageSummary``  — aggregated monthly usage summary
"""

import datetime as dt
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

# ======================================================================
# Quota — Create (initial setup)
# ======================================================================

class AIQuotaCreate(BaseModel):
    """
    Payload for initial AI quota setup for a school.

    ``school_id`` comes from the JWT — never from the client.
    """

    model_config = ConfigDict(strict=True, extra="forbid")

    ai_credits_monthly: int = Field(
        default=1000,
        ge=0,
        description="Total AI credits allocated per month",
    )
    ai_requests_per_minute: int = Field(
        default=5,
        ge=1,
        le=100,
        description="Per-school AI request rate limit",
    )
    concurrent_agent_jobs: int = Field(
        default=2,
        ge=1,
        le=20,
        description="Max simultaneous AI agent jobs",
    )
    monthly_limit_usd: Decimal = Field(
        default=Decimal("100.00"),
        ge=0,
        description="Hard spend cap in USD per month",
    )
    usage_alert_threshold_pct: int = Field(
        default=80,
        ge=50,
        le=100,
        description="Percentage at which to trigger a usage alert",
    )
    reset_day: int = Field(
        default=1,
        ge=1,
        le=28,
        description="Day of month for counter reset (1–28)",
    )
    auto_disable_on_limit: bool = Field(
        default=True,
        description="Block AI requests once limit is reached",
    )


# ======================================================================
# Quota — Update
# ======================================================================

class AIQuotaUpdate(BaseModel):
    """
    Partial update of a school's AI quota configuration.

    Current-month counters (``credits_used_current_month``,
    ``usd_spent_current_month``) are **never** client-writable —
    they are managed by the usage tracking service.
    """

    model_config = ConfigDict(extra="forbid")

    ai_credits_monthly: int | None = Field(default=None, ge=0)
    ai_requests_per_minute: int | None = Field(default=None, ge=1, le=100)
    concurrent_agent_jobs: int | None = Field(default=None, ge=1, le=20)
    monthly_limit_usd: Decimal | None = Field(default=None, ge=0)
    usage_alert_threshold_pct: int | None = Field(
        default=None, ge=50, le=100,
    )
    reset_day: int | None = Field(default=None, ge=1, le=28)
    auto_disable_on_limit: bool | None = None


# ======================================================================
# Quota — Response
# ======================================================================

class AIQuotaResponse(BaseModel):
    """
    Full AI quota state including configuration and current-month counters.
    """

    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: int

    # Configuration
    ai_credits_monthly: int
    ai_requests_per_minute: int
    concurrent_agent_jobs: int
    monthly_limit_usd: Decimal
    usage_alert_threshold_pct: int
    reset_day: int
    auto_disable_on_limit: bool

    # Current-month counters (read-only)
    credits_used_current_month: int
    usd_spent_current_month: Decimal
    last_reset_at: dt.datetime

    # Timestamps
    created_at: dt.datetime
    updated_at: dt.datetime


# ======================================================================
# Usage Record — Response
# ======================================================================

class AIUsageResponse(BaseModel):
    """Single AI usage record (read-only log entry)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: int
    user_id: UUID | None = None
    feature: str
    feature_flag_id: int | None = None
    credits_used: int
    estimated_cost_usd: Decimal
    actual_cost_usd: Decimal | None = None

    # Provider details
    provider: str | None = None
    model: str | None = None

    # Token metrics
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None

    # Performance
    latency_ms: int | None = None

    # Correlation
    request_id: UUID | None = None
    ip_address: str | None = None

    # Status
    status: str
    error_message: str | None = None

    # Timestamp
    created_at: dt.datetime


# ======================================================================
# Usage Summary — Aggregated monthly report
# ======================================================================

class AIUsageSummary(BaseModel):
    """
    Aggregated AI usage summary for a school in a given month.

    Produced by the repository's ``get_monthly_usage_summary`` method.
    """

    model_config = ConfigDict(extra="forbid")

    school_id: int
    year: int
    month: int
    total_requests: int = 0
    successful_requests: int = 0
    failed_requests: int = 0
    total_credits_used: int = 0
    total_cost_usd: Decimal = Decimal("0.00")
    total_prompt_tokens: int = 0
    total_completion_tokens: int = 0
    total_tokens: int = 0
    avg_latency_ms: float | None = None
    unique_users: int = 0
    unique_features: int = 0
