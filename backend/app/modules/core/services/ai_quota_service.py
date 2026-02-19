"""
AI Quota Service — Quota Management & Usage Tracking

Manages per-school AI credit quotas and records individual AI
feature invocations.

Business rules
--------------
- Each school has at most **one** ``SchoolAIQuota`` row (UNIQUE on
  ``school_id``).
- Usage counters (``credits_used_current_month``, ``usd_spent_current_month``)
  are atomically incremented — never client-writable.
- ``AIUsageRecord`` is a **partitioned table**.  Every INSERT must
  include an explicit ``created_at`` so PostgreSQL routes to the
  correct monthly partition.
- Redis key ``school:{id}:ai_quota`` caches the remaining credits
  counter to avoid hitting the DB on every AI guard check.
- ``QuotaExceededError`` is raised when a school's credits are exhausted
  and ``auto_disable_on_limit`` is ``True``.

Transaction ownership
---------------------
This service **commits** on success and **rolls back** on failure.
"""

from __future__ import annotations

import datetime as dt
import logging
from typing import TYPE_CHECKING, Any
from uuid import UUID

from app.core.constants import CACHE_TTL_AI_QUOTA
from app.core.exceptions import (
    DuplicateResourceError,
    QuotaExceededError,
    ResourceNotFoundError,
)
from app.modules.core.repositories import AIQuotaRepository, AuditRepository
from app.modules.core.schemas import (
    AIQuotaCreate,
    AIQuotaResponse,
    AIQuotaUpdate,
    AIUsageResponse,
    AIUsageSummary,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from app.infrastructure.redis_client import RedisClient

logger = logging.getLogger(__name__)


class AIQuotaService:
    """Manages AI credit quotas and usage records."""

    __slots__ = ("session", "quota_repo", "audit_repo", "redis")

    def __init__(
        self,
        session: AsyncSession,
        redis: RedisClient | None = None,
    ) -> None:
        self.session = session
        self.quota_repo = AIQuotaRepository(session)
        self.audit_repo = AuditRepository(session)
        self.redis = redis

    # ==================================================================
    # Quota CRUD
    # ==================================================================

    async def get_quota(
        self, current_user: dict[str, Any],
    ) -> AIQuotaResponse:
        """Get the AI quota configuration for the caller's school."""
        school_id: int = current_user["school_id"]
        quota = await self.quota_repo.get_quota(school_id)
        if quota is None:
            raise ResourceNotFoundError(
                resource_type="SchoolAIQuota",
                resource_id=str(school_id),
            )
        return AIQuotaResponse.model_validate(quota)

    async def create_quota(
        self,
        payload: AIQuotaCreate,
        current_user: dict[str, Any],
    ) -> AIQuotaResponse:
        """Create the initial AI quota for the caller's school."""
        school_id: int = current_user["school_id"]
        user_id = UUID(current_user["user_id"])

        try:
            quota = await self.quota_repo.create_quota(
                school_id,
                payload.model_dump(),
            )

            await self.audit_repo.log_action({
                "school_id": school_id,
                "user_id": user_id,
                "action": "CREATE",
                "table_name": "school_ai_quotas",
                "record_id": str(quota.id),
                "new_data": payload.model_dump(mode="json"),
            })

            await self.session.commit()

            # Seed Redis counter
            if self.redis:
                remaining = quota.ai_credits_monthly - quota.credits_used_current_month
                await self.redis.setex(
                    f"school:{school_id}:ai_quota",
                    CACHE_TTL_AI_QUOTA,
                    remaining,
                )

            logger.info("AI quota created for school %d by %s", school_id, user_id)
            return AIQuotaResponse.model_validate(quota)
        except DuplicateResourceError:
            raise
        except Exception:
            await self.session.rollback()
            logger.exception("Failed to create AI quota for school %d", school_id)
            raise

    async def update_quota(
        self,
        payload: AIQuotaUpdate,
        current_user: dict[str, Any],
    ) -> AIQuotaResponse:
        """Update the AI quota configuration for the caller's school."""
        school_id: int = current_user["school_id"]
        user_id = UUID(current_user["user_id"])

        updates = payload.model_dump(exclude_unset=True)
        if not updates:
            raise ResourceNotFoundError(
                resource_type="SchoolAIQuota",
                resource_id=str(school_id),
            )

        try:
            quota = await self.quota_repo.update_quota(school_id, updates)
            if quota is None:
                raise ResourceNotFoundError(
                    resource_type="SchoolAIQuota",
                    resource_id=str(school_id),
                )

            await self.audit_repo.log_action({
                "school_id": school_id,
                "user_id": user_id,
                "action": "UPDATE",
                "table_name": "school_ai_quotas",
                "record_id": str(quota.id),
                "changes": updates,
            })

            await self.session.commit()

            # Refresh Redis counter
            if self.redis:
                remaining = quota.ai_credits_monthly - quota.credits_used_current_month
                await self.redis.setex(
                    f"school:{school_id}:ai_quota",
                    CACHE_TTL_AI_QUOTA,
                    remaining,
                )

            logger.info("AI quota updated for school %d by %s", school_id, user_id)
            return AIQuotaResponse.model_validate(quota)
        except ResourceNotFoundError:
            raise
        except Exception:
            await self.session.rollback()
            logger.exception("Failed to update AI quota for school %d", school_id)
            raise

    # ==================================================================
    # Usage Recording
    # ==================================================================

    async def record_usage(
        self,
        feature: str,
        credits_used: int,
        current_user: dict[str, Any],
        *,
        estimated_cost_usd: float = 0.0,
        actual_cost_usd: float | None = None,
        provider: str | None = None,
        model: str | None = None,
        prompt_tokens: int | None = None,
        completion_tokens: int | None = None,
        total_tokens: int | None = None,
        latency_ms: int | None = None,
        request_id: UUID | None = None,
        ip_address: str | None = None,
        feature_flag_id: int | None = None,
        status: str = "success",
        error_message: str | None = None,
    ) -> AIUsageResponse:
        """
        Record a single AI feature invocation and decrement quota.

        Raises ``QuotaExceededError`` if the school has exhausted its
        credits and ``auto_disable_on_limit`` is True.
        """
        school_id: int = current_user["school_id"]
        user_id = UUID(current_user["user_id"])

        # Check quota
        quota = await self.quota_repo.get_quota(school_id)
        if quota is None:
            raise ResourceNotFoundError(
                resource_type="SchoolAIQuota",
                resource_id=str(school_id),
            )

        remaining = quota.ai_credits_monthly - quota.credits_used_current_month
        if remaining < credits_used and quota.auto_disable_on_limit:
            raise QuotaExceededError(
                current_usage=float(quota.credits_used_current_month),
                monthly_limit=float(quota.ai_credits_monthly),
                details={
                    "school_id": school_id,
                    "remaining": remaining,
                    "requested": credits_used,
                },
            )

        cost_usd = actual_cost_usd if actual_cost_usd is not None else estimated_cost_usd
        now = dt.datetime.now(dt.timezone.utc)

        try:
            # Log the usage record (explicit created_at for partitioned table)
            record = await self.quota_repo.log_usage({
                "school_id": school_id,
                "user_id": user_id,
                "feature": feature,
                "feature_flag_id": feature_flag_id,
                "credits_used": credits_used,
                "estimated_cost_usd": estimated_cost_usd,
                "actual_cost_usd": actual_cost_usd,
                "provider": provider,
                "model": model,
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": total_tokens,
                "latency_ms": latency_ms,
                "request_id": request_id,
                "ip_address": ip_address,
                "status": status,
                "error_message": error_message,
                "created_at": now,
            })

            # Increment quota counters atomically
            await self.quota_repo.increment_usage(
                school_id, credits_used, cost_usd,
            )

            await self.session.commit()

            # Decrement Redis counter
            if self.redis:
                cache_key = f"school:{school_id}:ai_quota"
                current = await self.redis.get_int(cache_key)
                if current is not None:
                    new_val = max(0, current - credits_used)
                    await self.redis.setex(cache_key, CACHE_TTL_AI_QUOTA, new_val)

            logger.debug(
                "AI usage recorded: school=%d feature=%s credits=%d",
                school_id, feature, credits_used,
            )
            return AIUsageResponse.model_validate(record)
        except (QuotaExceededError, ResourceNotFoundError):
            raise
        except Exception:
            await self.session.rollback()
            logger.exception(
                "Failed to record AI usage for school %d", school_id,
            )
            raise

    # ==================================================================
    # Usage Queries
    # ==================================================================

    async def list_usage(
        self,
        current_user: dict[str, Any],
        limit: int = 100,
        offset: int = 0,
        start_date: dt.datetime | None = None,
        end_date: dt.datetime | None = None,
    ) -> list[AIUsageResponse]:
        """List AI usage records for the caller's school."""
        school_id: int = current_user["school_id"]
        records = await self.quota_repo.list_usage_records(
            school_id,
            limit=limit,
            offset=offset,
            start_date=start_date,
            end_date=end_date,
        )
        return [AIUsageResponse.model_validate(r) for r in records]

    async def get_monthly_summary(
        self,
        year: int,
        month: int,
        current_user: dict[str, Any],
    ) -> AIUsageSummary:
        """Get aggregated AI usage for a specific month."""
        school_id: int = current_user["school_id"]
        raw = await self.quota_repo.get_monthly_usage_summary(
            school_id, year, month,
        )
        return AIUsageSummary(
            school_id=school_id,
            year=year,
            month=month,
            total_requests=raw.get("total_requests", 0),
            total_credits_used=raw.get("total_credits", 0),
            total_cost_usd=raw.get("total_cost_usd", 0.0),
        )

    async def get_remaining_credits(
        self,
        current_user: dict[str, Any],
    ) -> int:
        """
        Get remaining AI credits for the caller's school.

        Checks Redis first, falls back to the database.
        """
        school_id: int = current_user["school_id"]

        # Redis fast-path
        if self.redis:
            cached = await self.redis.get_int(f"school:{school_id}:ai_quota")
            if cached is not None:
                return cached

        # DB fallback
        quota = await self.quota_repo.get_quota(school_id)
        if quota is None:
            return 0

        remaining = max(
            0,
            quota.ai_credits_monthly - quota.credits_used_current_month,
        )

        # Seed cache
        if self.redis:
            await self.redis.setex(
                f"school:{school_id}:ai_quota",
                CACHE_TTL_AI_QUOTA,
                remaining,
            )

        return remaining

    async def check_quota_available(
        self,
        credits_needed: int,
        current_user: dict[str, Any],
    ) -> bool:
        """Check if the caller's school has enough quota for a request."""
        school_id: int = current_user["school_id"]
        return await self.quota_repo.check_quota_available(
            school_id, credits_needed,
        )

    async def reset_monthly_usage(
        self,
        school_id: int,
    ) -> None:
        """
        Reset monthly usage counters (called by the scheduler worker).

        This is an internal method — no ``current_user`` required.
        """
        try:
            await self.quota_repo.reset_monthly_usage(school_id)
            await self.session.commit()

            # Reset Redis counter
            if self.redis:
                quota = await self.quota_repo.get_quota(school_id)
                if quota is not None:
                    await self.redis.setex(
                        f"school:{school_id}:ai_quota",
                        CACHE_TTL_AI_QUOTA,
                        quota.ai_credits_monthly,
                    )

            logger.info("Monthly AI usage reset for school %d", school_id)
        except Exception:
            await self.session.rollback()
            logger.exception(
                "Failed to reset monthly AI usage for school %d", school_id,
            )
            raise
