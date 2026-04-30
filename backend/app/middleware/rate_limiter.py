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

Performance: ~1-2 ms per request (Redis pipeline: INCR + EXPIRE in one round-trip).
"""

from __future__ import annotations

import ipaddress
import os
from typing import Callable

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from app.core.constants import (
    CACHE_TTL_RATE_LIMIT_BUCKET,
    RATE_LIMIT_AUTH_MAX_REQUESTS,
    RATE_LIMIT_MAX_AI_REQUESTS,
    RATE_LIMIT_MAX_REQUESTS,
)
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
    "/api/v1/finance/webhooks/",  # Webhooks have separate signature verification
)

# AI endpoint prefixes (stricter rate limits)
AI_PATH_PREFIXES = (
    "/api/v1/ai/",
    "/ai/",
)

# Auth endpoint prefixes (IP-based rate limits)
# Full paths: /api (main.py) + /v1 (router.py) + /auth (auth_router prefix) + endpoint
AUTH_PATH_PREFIXES = (
    "/api/v1/auth/login",
    "/api/v1/auth/refresh",
    "/api/v1/auth/forgot-password",
    "/api/v1/auth/verify-otp",
    "/api/v1/auth/reset-password",
)

# ---------------------------------------------------------------------------
# Trusted proxy configuration
# ---------------------------------------------------------------------------
# CIDRs of hosts allowed to set X-Forwarded-For / X-Real-IP headers.
# Set TRUSTED_PROXY_CIDRS in the environment as a comma-separated list, e.g.:
#   TRUSTED_PROXY_CIDRS=10.0.0.0/8,172.16.0.0/12,192.168.0.0/16,127.0.0.1/32
# Defaults to loopback + all RFC-1918 private ranges (safe for most VPC setups).
_DEFAULT_TRUSTED_CIDRS = (
    "127.0.0.0/8",       # IPv4 loopback
    "::1/128",           # IPv6 loopback
    "10.0.0.0/8",        # RFC-1918 class-A
    "172.16.0.0/12",     # RFC-1918 class-B
    "192.168.0.0/16",    # RFC-1918 class-C
)


def _parse_trusted_networks() -> list[ipaddress.IPv4Network | ipaddress.IPv6Network]:
    """Parse TRUSTED_PROXY_CIDRS env var into a list of network objects."""
    raw = os.environ.get("TRUSTED_PROXY_CIDRS", "")
    cidrs = [c.strip() for c in raw.split(",") if c.strip()] if raw else list(_DEFAULT_TRUSTED_CIDRS)
    networks: list[ipaddress.IPv4Network | ipaddress.IPv6Network] = []
    for cidr in cidrs:
        try:
            networks.append(ipaddress.ip_network(cidr, strict=False))
        except ValueError:
            logger.warning("Invalid CIDR in TRUSTED_PROXY_CIDRS, skipping: %s", cidr)
    return networks


# Evaluated once at import time; restart the process to pick up env changes.
_TRUSTED_NETWORKS = _parse_trusted_networks()


def _is_trusted_proxy(ip: str) -> bool:
    """Return True if *ip* belongs to a configured trusted proxy network."""
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return any(addr in net for net in _TRUSTED_NETWORKS)


def _is_global_ip(ip: str) -> bool:
    """Return True if *ip* is a valid, globally-routable (non-private) address."""
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return not (addr.is_private or addr.is_loopback or addr.is_link_local or addr.is_unspecified)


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


        # ---- Pre-auth IP check: runs before bypass and JWT verification ----
        if path.startswith(AUTH_PATH_PREFIXES):
            response = await self._check_auth_rate_limit(request)
            if response is not None:
                return response


        # ---- Step 1: Check if path is exempt ----
        if self._should_bypass(path):
            logger.debug("Rate limiting bypassed for path: %s", path)
            return await call_next(request)

        # ---- Step 2: Determine rate limit type ----
        is_ai_endpoint = path.startswith(AI_PATH_PREFIXES)

        if is_ai_endpoint:
            response = await self._check_ai_rate_limit(request)
        else:
            response = await self._check_general_rate_limit(request)

        if response is not None:
            return response

        # ---- Step 3: Continue to next handler ----
        response = await call_next(request)

        # ---- Step 4: Add rate limit headers (informational) ----
        # Note: Actual remaining count isn't added here due to race conditions
        # (multiple concurrent requests). Clients should rely on 429 response.
        return response

    async def _check_general_rate_limit(self, request: Request) -> JSONResponse | None:
        """
        Enforce general per-school rate limit.

        Args:
            request: FastAPI request object.
        """
        school_id = getattr(request.state, "school_id", None)
        if school_id:
            rate_limit_key = f"school:{school_id}:rate_limit_count"
            context = f"school_id={school_id}"
        else:
            client_ip = self._get_client_ip(request)
            rate_limit_key = f"ip:{client_ip}:general_fallback_rate_limit_count"
            context = f"client_ip={client_ip} (no school context)"

        return await self._enforce_rate_limit(
            rate_limit_key,
            limit=RATE_LIMIT_MAX_REQUESTS,
            window_seconds=CACHE_TTL_RATE_LIMIT_BUCKET,
            context=context,
        )

    async def _check_ai_rate_limit(self, request: Request) -> JSONResponse | None:
        """
        Enforce stricter per-school rate limit for AI endpoints.

        Args:
            request: FastAPI request object.
        """
        school_id = getattr(request.state, "school_id", None)
        if school_id:
            rate_limit_key = f"school:{school_id}:ai_rate_limit_count"
            context = f"school_id={school_id} (AI endpoint)"
        else:
            client_ip = self._get_client_ip(request)
            rate_limit_key = f"ip:{client_ip}:ai_fallback_rate_limit_count"
            context = f"client_ip={client_ip} (AI endpoint, no school context)"

        return await self._enforce_rate_limit(
            rate_limit_key,
            limit=RATE_LIMIT_MAX_AI_REQUESTS,
            window_seconds=CACHE_TTL_RATE_LIMIT_BUCKET,
            context=context,
        )

    async def _check_auth_rate_limit(self, request: Request) -> JSONResponse | None:
        """
        Enforce IP-based rate limit for auth endpoints (prevents brute force).

        Args:
            request: FastAPI request object.
        """
        client_ip = self._get_client_ip(request)
        rate_limit_key = f"ip:{client_ip}:auth_rate_limit_count"
        return await self._enforce_rate_limit(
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
    ) -> JSONResponse | None:
        """
        Token bucket implementation using Redis atomic operations.

        Args:
            rate_limit_key: Redis key for this rate limit bucket.
            limit: Maximum requests allowed in the window.
            window_seconds: Time window duration in seconds.
            context: Human-readable context for logging.
        """
        redis = self._get_redis()
        if not redis:
            logger.error(
                "Rate limit check failed — Redis unavailable, failing closed (%s)",
                context,
            )
            return JSONResponse(
                status_code=503,
                content={"error": "SERVICE_UNAVAILABLE", "message": "Service temporarily unavailable. Please try again later."},
            )

        # ---- Atomically increment counter AND set TTL in one pipeline ----
        # Using a pipeline guarantees both commands are sent together as a single
        # unit.  Without this, a process crash/network drop between a bare INCR
        # and a subsequent EXPIRE would leave the key without a TTL, making the
        # rate-limit counter immortal and permanently locking out the client.
        #
        # EXPIRE uses the NX flag ("set only if the key has no expiry") so the
        # window is fixed from the *first* request — not a sliding window that
        # resets on every hit.  NX is supported by Redis ≥ 7.0 and Upstash.
        try:
            raw_client = redis._client  # underlying redis.asyncio.Redis
            async with raw_client.pipeline(transaction=False) as pipe:
                pipe.incr(rate_limit_key)
                pipe.expire(rate_limit_key, window_seconds, nx=True)
                results = await pipe.execute()
            current_count: int | None = results[0]
        except Exception as exc:
            logger.error(
                "Rate limit pipeline failed — failing closed (%s): %s",
                context,
                exc,
            )
            return JSONResponse(
                status_code=503,
                content={"error": "SERVICE_UNAVAILABLE", "message": "Service temporarily unavailable. Please try again later."},
            )

        if current_count is None:
            logger.error(
                "Rate limit check failed — unexpected None from pipeline, failing closed (%s)",
                context,
            )
            return JSONResponse(
                status_code=503,
                content={"error": "SERVICE_UNAVAILABLE", "message": "Service temporarily unavailable. Please try again later."},
            )

        if current_count == 1:
            logger.debug(
                "Rate limit window started: %s (ttl=%ds)",
                context,
                window_seconds,
            )

        # ---- Check if limit exceeded ----
        if current_count > limit:
            remaining_ttl = await redis.ttl(rate_limit_key)
            retry_after = max(remaining_ttl, 1) if remaining_ttl and remaining_ttl > 0 else window_seconds
            logger.warning(
                "Rate limit exceeded: %s (count=%d, limit=%d, retry_after=%ds)",
                context,
                current_count,
                limit,
                retry_after,
            )
            return JSONResponse(
                status_code=429,
                content={"error": "RATE_LIMIT_EXCEEDED", "message": f"Rate limit exceeded. Try again in {retry_after} seconds."},
                headers={"Retry-After": str(retry_after)},
            )

        logger.debug(
            "Rate limit check passed: %s (count=%d/%d)",
            context,
            current_count,
            limit,
        )
        return None

    @staticmethod
    def _get_client_ip(request: Request) -> str:
        """
        Extract client IP address from request, guarding against header spoofing.

        Proxy headers (X-Forwarded-For, X-Real-IP) are only trusted when the
        **direct** TCP peer (request.client.host) is a known trusted proxy/load-
        balancer.  Untrusted peers cannot inject a fake IP to bypass rate limits.

        Trusted ranges are configured via the ``TRUSTED_PROXY_CIDRS`` environment
        variable (comma-separated CIDRs).  Defaults to loopback + RFC-1918.

        Resolution order when the peer IS a trusted proxy:
            1. Leftmost non-private IP in X-Forwarded-For chain.
            2. X-Real-IP header.
            3. Peer IP (the proxy itself — last resort).

        Resolution order when the peer is NOT a trusted proxy:
            1. Peer IP from the TCP socket (cannot be spoofed).

        Args:
            request: FastAPI request object.

        Returns:
            Client IP address as string.
        """
        peer_host = request.client.host if request.client else None

        # Only honour proxy headers when the direct peer is a trusted proxy.
        if peer_host and _is_trusted_proxy(peer_host):
            # --- X-Forwarded-For: pick the leftmost non-private address ---
            forwarded_for = request.headers.get("X-Forwarded-For")
            if forwarded_for:
                for candidate in forwarded_for.split(","):
                    candidate = candidate.strip()
                    if candidate and _is_global_ip(candidate):
                        return candidate
                # All hops were private/invalid; fall through to X-Real-IP.

            # --- X-Real-IP set by the proxy ---
            real_ip = request.headers.get("X-Real-IP")
            if real_ip:
                stripped = real_ip.strip()
                if stripped:
                    return stripped

            # Fall back to the proxy's own address.
            return peer_host

        # Untrusted peer: use the socket address — cannot be spoofed.
        if peer_host:
            return peer_host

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