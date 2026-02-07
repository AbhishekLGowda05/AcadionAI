"""
AI Quota Guard — Multi-Layer Protection for Expensive AI Operations

Implements dependency-layer checks (Layers 1–5 and 8) that run **before** any
AI service call.  Layers 6–7 and 9–12 are handled in the AI service itself.

Protection layers implemented here:
    Layer 1: Module check (inherited via ``require_module``).
    Layer 2: Feature flag check (e.g. ``ai_timetable`` must be enabled).
    Layer 3: JWT verification (inherited via ``get_current_user``).
    Layer 4: School status check (reject suspended schools).
    Layer 5: Per-school rate limiting (token bucket, 5 req / min default).
    Layer 8: Global circuit breaker (trip at $50 spent in 5 minutes).

Usage::

    from app.dependencies.ai_guard import ai_quota_guard

    @router.post("/ai/generate-timetable")
    async def generate_timetable(
        ctx: dict = Depends(ai_quota_guard("timetable", "ai_timetable")),
    ):
        # ctx contains user, school_config, module_config
        # All 6 protection layers have already passed
        ...
"""

from __future__ import annotations

from typing import Any, Callable

from app.core.constants import (
    CACHE_TTL_RATE_LIMIT_BUCKET,
    CIRCUIT_BREAKER_PANIC_THRESHOLD_USD,
    CIRCUIT_BREAKER_RECOVERY_SECONDS,
    RATE_LIMIT_MAX_AI_REQUESTS,
)
from app.core.exceptions import (
    CircuitBreakerOpenError,
    FeatureNotEnabledError,
    RateLimitExceededError,
)
from app.core.logging import get_logger
from app.dependencies.module_guard import require_module
from app.infrastructure.redis_client import RedisClient, get_redis

from fastapi import Depends

logger = get_logger(__name__)


# ======================================================================
# Layer 5: Rate Limiting — Token Bucket Algorithm
# ======================================================================

async def _check_rate_limit(
    school_id: str,
    redis: RedisClient,
) -> None:
    """
    Enforce per-school AI request rate limit using an atomic counter.

    Algorithm:
        - Redis key ``school:{id}:ai_rate_limit_bucket`` stores the request count
          in the current window.
        - Each AI request atomically increments the counter.
        - If the counter exceeds the limit, the request is rejected.
        - The key has a TTL of ``CACHE_TTL_RATE_LIMIT_BUCKET`` seconds (60s);
          when it expires the window resets.
        - Uses INCR (atomic) to avoid race conditions between concurrent requests.

    Args:
        school_id: School identifier.
        redis: Redis client.

    Raises:
        RateLimitExceededError (429): If the request count exceeds the limit.
    """
    rate_limit_key = f"school:{school_id}:ai_rate_limit_count"

    # Atomically increment — returns the NEW count after increment
    current_count = await redis.incr(rate_limit_key)

    if current_count is None:
        # Redis is down — fail open (allow the request but log a warning)
        logger.warning(
            "Rate limit check skipped — Redis unavailable (school_id=%s)",
            school_id,
        )
        return

    if current_count == 1:
        # First request in this window — set the TTL
        await redis.expire(rate_limit_key, CACHE_TTL_RATE_LIMIT_BUCKET)
        logger.debug(
            "Rate limit window started for school_id=%s (ttl=%ds)",
            school_id,
            CACHE_TTL_RATE_LIMIT_BUCKET,
        )

    if current_count > RATE_LIMIT_MAX_AI_REQUESTS:
        remaining_ttl = await redis.ttl(rate_limit_key)
        retry_after = max(remaining_ttl, 1)
        logger.warning(
            "Rate limit exceeded for school_id=%s (count=%d, limit=%d, retry_after=%ds)",
            school_id,
            current_count,
            RATE_LIMIT_MAX_AI_REQUESTS,
            retry_after,
        )
        raise RateLimitExceededError(retry_after=retry_after)

    logger.debug(
        "Rate limit check passed for school_id=%s (count=%d/%d)",
        school_id,
        current_count,
        RATE_LIMIT_MAX_AI_REQUESTS,
    )


# ======================================================================
# Layer 8: Circuit Breaker — Global Emergency Stop
# ======================================================================

async def _check_circuit_breaker(redis: RedisClient) -> None:
    """
    Global circuit breaker that trips when AI spend exceeds the panic threshold.

    Checks:
        1. ``global:circuit_breaker:state`` — if ``"OPEN"``, reject immediately.
        2. ``global:ai_spend_5min`` — rolling 5-minute spend.  If over threshold,
           trip the circuit and reject.

    The circuit auto-recovers after ``CIRCUIT_BREAKER_RECOVERY_SECONDS`` (10 min)
    because the state key is set with a TTL.

    Raises:
        CircuitBreakerOpenError (503): If the circuit is open.
    """
    # Check explicit circuit state
    circuit_state = await redis.get("global:circuit_breaker:state")
    if circuit_state == "OPEN":
        logger.warning("Circuit breaker is OPEN — rejecting AI request")
        raise CircuitBreakerOpenError(
            recovery_seconds=CIRCUIT_BREAKER_RECOVERY_SECONDS,
        )

    # Check rolling spend
    spend_5min = await redis.get_float("global:ai_spend_5min")
    if spend_5min > CIRCUIT_BREAKER_PANIC_THRESHOLD_USD:
        # Trip the circuit
        await redis.set(
            "global:circuit_breaker:state",
            "OPEN",
            ttl=CIRCUIT_BREAKER_RECOVERY_SECONDS,
        )
        logger.critical(
            "CIRCUIT BREAKER TRIPPED — 5-min AI spend $%.2f exceeds $%.2f threshold",
            spend_5min,
            CIRCUIT_BREAKER_PANIC_THRESHOLD_USD,
        )
        raise CircuitBreakerOpenError(
            recovery_seconds=CIRCUIT_BREAKER_RECOVERY_SECONDS,
            details={"spend_5min_usd": spend_5min},
        )


# ======================================================================
# ai_quota_guard — Public dependency factory
# ======================================================================

def ai_quota_guard(module_slug: str, feature_flag: str) -> Callable:
    """
    Dependency factory: gate an AI route behind 6 protection layers.

    Args:
        module_slug: Parent module that must be enabled (e.g. ``"timetable"``).
        feature_flag: Specific AI feature flag (e.g. ``"ai_timetable"``).

    Returns:
        An async dependency that resolves to the same context dict as
        ``require_module`` (user + school_config + module_config) if all
        checks pass.

    Raises:
        ModuleNotEnabledError (403): Module not subscribed.
        FeatureNotEnabledError (403): Feature flag disabled.
        AuthenticationError (401): Bad JWT.
        RateLimitExceededError (429): Too many requests this minute.
        CircuitBreakerOpenError (503): Global emergency stop active.

    Example::

        @router.post("/ai/generate-timetable")
        async def generate(ctx: dict = Depends(ai_quota_guard("timetable", "ai_timetable"))):
            ...
    """
    # Resolve the module-level check first
    _require_module = require_module(module_slug)

    async def _ai_guard(
        ctx: dict[str, Any] = Depends(_require_module),
        redis: RedisClient = Depends(get_redis),
    ) -> dict[str, Any]:
        user = ctx["user"]
        school_config = ctx["school_config"]
        school_id = user["school_id"]

        # ---- Layer 2: Feature flag check ----
        feature_flags = school_config.get("feature_flags", {})
        if not feature_flags.get(feature_flag):
            logger.warning(
                "Feature '%s' not enabled for school_id=%s",
                feature_flag,
                school_id,
            )
            raise FeatureNotEnabledError(feature_name=feature_flag)

        # ---- Layer 4: School status check ----
        if school_config.get("is_suspended"):
            logger.warning("School suspended — blocking AI request (school_id=%s)", school_id)
            raise FeatureNotEnabledError(
                feature_name="AI services",
                required_plan="active subscription",
            )

        # ---- Layer 5: Rate limiting ----
        await _check_rate_limit(school_id, redis)

        # ---- Layer 8: Circuit breaker ----
        await _check_circuit_breaker(redis)

        logger.debug(
            "AI guard passed all layers: user_id=%s school_id=%s feature=%s",
            user["user_id"],
            school_id,
            feature_flag,
        )
        return ctx

    return _ai_guard
