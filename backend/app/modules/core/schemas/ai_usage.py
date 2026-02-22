"""
AI Quota & Usage Schemas — AI Management API Contracts

``SchoolAIQuota`` manages per-school credit limits and spend caps.
``AIUsageRecord`` logs every AI feature invocation.

Schema inventory:
    - ``AIQuotaResponse`` — full quota state (config + current usage)
    - ``AIUsageResponse`` — single AI usage record
    - ``AIUsageSummary``  — aggregated monthly usage summary

Note: Quota creation and updates are handled via Supabase service role
key by the backend developer — no user-facing endpoints for these.
"""

import datetime as dt
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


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
