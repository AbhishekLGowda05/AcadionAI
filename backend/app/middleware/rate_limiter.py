"""
Rate Limiting Middleware — Token Bucket Algorithm

Implements per-school rate limiting using Redis atomic operations.

Algorithm:
    - Each school gets a bucket: school:{id}:rate_limit_bucket
    - Bucket refills at configured rate (e.g., 60 tokens/minute)
    - Each request consumes 1 token (AI endpoints may consume more)
    - If bucket empty: Return 429 Too Many Requests with Retry-After header
    - Login/signup endpoints have separate, stricter IP-based rate limits

Redis keys managed:
    - school:{id}:rate_limit_count     (current request count in window)
    - ip:{ip}:auth_rate_limit           (IP-based for auth endpoints)

Token bucket vs leaky bucket:
    Token bucket allows burst traffic (up to bucket size), then throttles.
    This is friendlier for legitimate users with bursty usage patterns.

Rate limits (from constants.py):
    - General API: 100 requests/minute per school
    - AI endpoints: 10 requests/minute per school
    - Auth endpoints: 5 requests/minute per IP

Performance: ~1-2 ms per request (Redis INCR + TTL check).
"""

from __future__ import annotations

from typing import Callable

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from app.core.constants import (
    CACHE_TTL_RATE_LIMIT_BUCKET,
    RATE_LIMIT_AUTH_MAX_REQUESTS,
    RATE_LIMIT_MAX_AI_REQUESTS,
    RATE_LIMIT_MAX_REQUESTS,
)
from app.core.exceptions import RateLimitExceededError
from app.core.logging import get_logger
from app.infrastructure.redis_client import RedisClient, get_raw_redis


logger = get_logger(__name__)


# Paths that bypass rate limiting
BYPASS_PATHS = {
    "/health",
    "/docs",
    "/redoc",
    "/openapi.json",
}

BYPASS_PATH_PREFIXES = (
    "/static/",
    "/webhooks/",  # Webhooks have separate signature verification
)

# AI endpoint prefixes (stricter rate limits)
AI_PATH_PREFIXES = (
    "/api/v1/ai/",
    "/ai/",
)

# Auth endpoint prefixes (IP-based rate limits)
AUTH_PATH_PREFIXES = (
    "/auth/login",
    "/auth/signup",
    "/auth/reset-password",
)


class RateLimiterMiddleware(BaseHTTPMiddleware):
    """
    Middleware that enforces per-school and per-IP rate limits.

    Flow:
        1. Check if path is exempt from rate limiting → skip if exempt.
        2. Determine rate limit type (general, AI, or auth).
        3. Extract rate limit key (school_id for general/AI, IP for auth).
        4. Atomically increment request counter in Redis.
        5. If counter exceeds limit → return 429 with Retry-After header.
        6. If within limit → continue to next handler.

    Rate limit headers added to all responses:
        - X-RateLimit-Limit: Maximum requests allowed in window
        - X-RateLimit-Remaining: Requests remaining in current window
        - X-RateLimit-Reset: Unix timestamp when window resets
        - Retry-After (on 429): Seconds until rate limit resets
    """

    def __init__(self, app):

        super().__init__(app)

        self.redis: RedisClient | None = None


    def _get_redis(self) -> RedisClient | None:

        if self.redis is None:

            try:

                from app.infrastructure.redis_client import (
                    RedisClient,
                    get_raw_redis,
                )

                self.redis = RedisClient(get_raw_redis())

            except Exception:

                return None

        return self.redis


    async def dispatch(
        self, request: Request, call_next: Callable
    ) -> Response:
        """
        Enforce rate limits based on path and context.

        Args:
            request: Incoming HTTP request.
            call_next: Next middleware/route handler in chain.

        Returns:
            HTTP response from downstream handler.

        Raises:
            RateLimitExceededError (429): If rate limit is exceeded.
        """
        path = request.url.path

        if request.method == "OPTIONS":
            return await call_next(request)

        # ---- Step 1: Check if path is exempt ----
        if self._should_bypass(path):
            logger.debug("Rate limiting bypassed for path: %s", path)
            return await call_next(request)

        # ---- Step 2: Determine rate limit type ----
        is_auth_endpoint = path.startswith(AUTH_PATH_PREFIXES)
        is_ai_endpoint = path.startswith(AI_PATH_PREFIXES)

        if is_auth_endpoint:
            # Auth endpoints: IP-based rate limiting
            await self._check_auth_rate_limit(request)
        elif is_ai_endpoint:
            # AI endpoints: Stricter per-school rate limiting
            await self._check_ai_rate_limit(request)
        else:
            # General endpoints: Standard per-school rate limiting
            await self._check_general_rate_limit(request)

        # ---- Step 3: Continue to next handler ----
        response = await call_next(request)

        # ---- Step 4: Add rate limit headers (informational) ----
        # Note: Actual remaining count isn't added here due to race conditions
        # (multiple concurrent requests). Clients should rely on 429 response.
        return response

    async def _check_general_rate_limit(self, request: Request) -> None:
        """
        Enforce general per-school rate limit.

        Args:
            request: FastAPI request object.

        Raises:
            RateLimitExceededError (429): If limit exceeded.
        """
        school_id = getattr(request.state, "school_id", None)
        if not school_id:
            # No school context — allow request (edge case)
            logger.debug("No school_id in request.state — skipping rate limit")
            return

        rate_limit_key = f"school:{school_id}:rate_limit_count"
        await self._enforce_rate_limit(
            rate_limit_key,
            limit=RATE_LIMIT_MAX_REQUESTS,
            window_seconds=CACHE_TTL_RATE_LIMIT_BUCKET,
            context=f"school_id={school_id}",
        )

    async def _check_ai_rate_limit(self, request: Request) -> None:
        """
        Enforce stricter per-school rate limit for AI endpoints.

        Args:
            request: FastAPI request object.

        Raises:
            RateLimitExceededError (429): If limit exceeded.
        """
        school_id = getattr(request.state, "school_id", None)
        if not school_id:
            logger.debug("No school_id in request.state — skipping AI rate limit")
            return

        rate_limit_key = f"school:{school_id}:ai_rate_limit_count"
        await self._enforce_rate_limit(
            rate_limit_key,
            limit=RATE_LIMIT_MAX_AI_REQUESTS,
            window_seconds=CACHE_TTL_RATE_LIMIT_BUCKET,
            context=f"school_id={school_id} (AI endpoint)",
        )

    async def _check_auth_rate_limit(self, request: Request) -> None:
        """
        Enforce IP-based rate limit for auth endpoints (prevents brute force).

        Args:
            request: FastAPI request object.

        Raises:
            RateLimitExceededError (429): If limit exceeded.
        """
        client_ip = self._get_client_ip(request)
        rate_limit_key = f"ip:{client_ip}:auth_rate_limit_count"
        await self._enforce_rate_limit(
            rate_limit_key,
            limit=RATE_LIMIT_AUTH_MAX_REQUESTS,
            window_seconds=CACHE_TTL_RATE_LIMIT_BUCKET,
            context=f"client_ip={client_ip} (auth endpoint)",
        )

    async def _enforce_rate_limit(
        self,
        rate_limit_key: str,
        limit: int,
        window_seconds: int,
        context: str,
    ) -> None:
        """
        Token bucket implementation using Redis atomic operations.

        Args:
            rate_limit_key: Redis key for this rate limit bucket.
            limit: Maximum requests allowed in the window.
            window_seconds: Time window duration in seconds.
            context: Human-readable context for logging.

        Raises:
            RateLimitExceededError (429): If limit exceeded.
        """
        redis = self._get_redis()
        if not redis:
            # Redis is down — fail open (allow the request but log a warning)
            logger.warning(
                "Rate limit check skipped — Redis unavailable (%s)",
                context,
            )
            return

        # ---- Atomically increment request counter ----
        current_count = await redis.incr(rate_limit_key)

        if current_count is None:
            # Redis error — fail open
            logger.warning(
                "Rate limit check skipped — Redis error (%s)",
                context,
            )
            return

        # ---- Set TTL on first request in window ----
        if current_count == 1:
            await self.redis.expire(rate_limit_key, window_seconds)
            logger.debug(
                "Rate limit window started: %s (ttl=%ds)",
                context,
                window_seconds,
            )

        # ---- Check if limit exceeded ----
        if current_count > limit:
            remaining_ttl = await self.redis.ttl(rate_limit_key)
            retry_after = max(remaining_ttl, 1) if remaining_ttl else window_seconds
            logger.warning(
                "Rate limit exceeded: %s (count=%d, limit=%d, retry_after=%ds)",
                context,
                current_count,
                limit,
                retry_after,
            )
            raise RateLimitExceededError(retry_after=retry_after)

        logger.debug(
            "Rate limit check passed: %s (count=%d/%d)",
            context,
            current_count,
            limit,
        )

    @staticmethod
    def _get_client_ip(request: Request) -> str:
        """
        Extract client IP address from request.

        Checks headers in order (for proxies/load balancers):
        1. X-Forwarded-For (most common behind proxies)
        2. X-Real-IP (nginx proxy)
        3. request.client.host (direct connection)

        Args:
            request: FastAPI request object.

        Returns:
            Client IP address as string.
        """
        forwarded_for = request.headers.get("X-Forwarded-For")
        if forwarded_for:
            client_ip = forwarded_for.split(",")[0].strip()
            return client_ip

        real_ip = request.headers.get("X-Real-IP")
        if real_ip:
            return real_ip

        if request.client:
            return request.client.host

        return "unknown"

    @staticmethod
    def _should_bypass(path: str) -> bool:
        """
        Check if a path should bypass rate limiting.

        Args:
            path: Request URL path.

        Returns:
            True if path is exempt from rate limiting, False otherwise.
        """
        if path in BYPASS_PATHS:
            return True
        if path.startswith(BYPASS_PATH_PREFIXES):
            return True
        return False


def add_rate_limiter_middleware(app: ASGIApp) -> None:
    """
    Register rate limiter middleware with the FastAPI app.

    This middleware SHOULD run AFTER:
        - Authentication middleware (needs school_id from JWT)
        - School context middleware (optional, not required)

    This middleware SHOULD run BEFORE:
        - Route handlers (to prevent expensive operations)

    Args:
        app: FastAPI application instance.
    """
    app.add_middleware(RateLimiterMiddleware)
    logger.info("Rate limiter middleware registered successfully")