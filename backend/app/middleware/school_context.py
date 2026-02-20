"""
School Context Middleware

Runs after auth middleware on protected routes.

Responsibilities:
- Extract school_id from verified JWT claims (request.state)
- Load school config from Redis cache (or DB on cache miss)
- Attach school config to request.state.school_config
- Validate school is active (not suspended/deleted)
- Log school context for structured logging

This makes school config available to all downstream dependencies
without repeated cache/DB lookups per request.

Performance:
- Cache hit: ~1 ms (Redis GET + JSON parse)
- Cache miss: ~50 ms (DB query + Redis SET)
- Target cache hit rate: > 95% (1-hour TTL)

Benefits:
- Eliminates N+1 queries for school config
- Enables module/feature flag checks at route level
- Provides school metadata for audit logging
- Supports multi-tenancy isolation
"""

from __future__ import annotations

from typing import Any, Callable

from fastapi import Request, Response
from sqlalchemy import text
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from app.core.constants import CACHE_TTL_SCHOOL_CONFIG
from app.core.exceptions import SchoolNotFoundError, SchoolSuspendedError
from app.core.logging import get_logger
from app.infrastructure.redis_client import RedisClient, get_raw_redis

logger = get_logger(__name__)


# Paths that bypass school context loading (already authenticated, but no school needed)
BYPASS_PATHS = {
    "/health",
    "/docs",
    "/redoc",
    "/openapi.json",
}

BYPASS_PATH_PREFIXES = (
    "/auth/",
    "/webhooks/",
    "/static/",
)


class SchoolContextMiddleware(BaseHTTPMiddleware):
    """
    Middleware that loads school configuration and attaches it to request.state.

    Flow:
        1. Check if path needs school context → skip if not needed.
        2. Extract school_id from request.state (set by auth middleware).
        3. Try to load school config from Redis cache.
        4. On cache miss → query database → cache result.
        5. Validate school is active and not suspended.
        6. Attach school_config to request.state.

    After this middleware, all protected routes can access:
        - request.state.school_config (dict with modules, features, settings)
    """

    def __init__(self, app: ASGIApp) -> None:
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
        Load school configuration if request is to a protected endpoint.

        Args:
            request: Incoming HTTP request.
            call_next: Next middleware/route handler in chain.

        Returns:
            HTTP response from downstream handler.

        Raises:
            SchoolNotFoundError (404): If school doesn't exist.
            SchoolSuspendedError (403): If school is suspended.
        """
        # ---- Step 1: Check if path needs school context ----
        if self._should_bypass(request.url.path):
            logger.debug("Bypassing school context for path: %s", request.url.path)
            return await call_next(request)

        # ---- Step 2: Extract school_id from auth context ----
        school_id = getattr(request.state, "school_id", None)
        if not school_id:
            # Auth middleware should have set this — if missing, auth failed
            logger.warning(
                "school_id missing from request.state — auth middleware may have failed"
            )
            return await call_next(request)

        # ---- Step 3: Load school config (cache-first) ----
        try:
            school_config = await self._get_school_config(school_id)
        except SchoolNotFoundError:
            logger.warning("School not found: school_id=%s", school_id)
            raise  # Re-raise to be handled by exception handler
        except Exception as exc:
            logger.error(
                "Failed to load school config for school_id=%s: %s",
                school_id,
                exc,
                exc_info=True,
            )
            # Fail open (allow request) — log error for investigation
            logger.warning(
                "Continuing without school config due to error (school_id=%s)",
                school_id,
            )
            return await call_next(request)

        # ---- Step 4: Validate school status ----
        if not school_config.get("is_active"):
            logger.warning("School is inactive: school_id=%s", school_id)
            raise SchoolSuspendedError(
                school_id=school_id,
                reason="School account is inactive",
            )

        if school_config.get("is_suspended"):
            logger.warning("School is suspended: school_id=%s", school_id)
            raise SchoolSuspendedError(
                school_id=school_id,
                reason="School account is suspended due to policy violation or payment issue",
            )

        # ---- Step 5: Attach school config to request.state ----
        request.state.school_config = school_config

        logger.debug(
            "School context loaded: school_id=%s plan=%s modules=%d",
            school_id,
            school_config.get("plan_tier"),
            len(school_config.get("modules", {})),
        )

        # ---- Step 6: Continue to next middleware/handler ----
        return await call_next(request)

    async def _get_school_config(self, school_id: str) -> dict[str, Any]:
        """
        Retrieve school configuration with Redis-first, DB-fallback pattern.

        1. Check Redis cache (key: school:{id}:config).
        2. On miss → load from DB → cache for CACHE_TTL_SCHOOL_CONFIG seconds.
        3. On Redis failure → silently fall back to DB and log a warning.

        Args:
            school_id: School identifier from JWT.

        Returns:
            School config dict.

        Raises:
            SchoolNotFoundError: If school doesn't exist in database.
        """
        cache_key = f"school:{school_id}:config"

        # ---- Try cache first ----
        redis = self._get_redis()
        if not redis:

            return await self._load_school_config_from_db(school_id)

        config = await redis.get_json(cache_key)

        if config is not None:
            logger.debug("School config cache HIT (school_id=%s)", school_id)
            return config

        # ---- Cache miss — load from DB ----
        logger.debug(
            "School config cache MISS (school_id=%s) — querying database",
            school_id,
        )
        # ⚠️ BUG: Missing this line!

        config = await self._load_school_config_from_db(school_id)  # ADD THIS!

        # ---- Populate cache (best-effort) ----
        if redis:
            cached = await self.redis.set_json(
                cache_key, config, ttl=CACHE_TTL_SCHOOL_CONFIG
            )
            if cached:
                logger.debug(
                    "School config cached (school_id=%s, ttl=%ds)",
                    school_id,
                    CACHE_TTL_SCHOOL_CONFIG,
                )
            else:
                logger.warning(
                    "Failed to cache school config (school_id=%s) — Redis unavailable",
                    school_id,
                )

        return config

    async def _load_school_config_from_db(
        self, school_id: str
    ) -> dict[str, Any]:
        """
        Query the database for the full school configuration.

        Fetches:
        - School record (name, plan, status, suspension flag)
        - Enabled modules (via school_modules join)
        - Feature flag overrides (via school_feature_flags join)

        Args:
            school_id: School identifier from JWT.

        Returns:
            Config dict ready to cache in Redis.

        Raises:
            SchoolNotFoundError: If no school row matches the ID.
        """
        from app.db.session import AsyncSessionLocal

        if AsyncSessionLocal is None:
            logger.error("Database session maker not initialized")
            raise SchoolNotFoundError(school_id=str(school_id))

        async with AsyncSessionLocal() as db:
            # ---- School base info ----
            school_row = await db.execute(
                text("""
                    SELECT school_id, name, is_suspended, is_active
                    FROM schools
                    WHERE school_id = :school_id
                    LIMIT 1
                """),
                {"school_id": school_id},
            )
            school = school_row.mappings().first()
            if not school:
                raise SchoolNotFoundError(school_id=str(school_id))

            config: dict[str, Any] = {
                "school_id": str(school["school_id"]),  # ✅ Fixed
                "school_name": school["name"],
                "is_suspended": bool(school["is_suspended"]),
                "is_active": bool(school["is_active"]),
                "modules": {},
                "feature_flags": {},
            }

            # ---- Enabled modules ----
            modules_result = await db.execute(
                text("""
                    SELECT m.slug, m.name, sm.enabled, sm.settings
                    FROM school_modules sm
                    JOIN modules m ON m.id = sm.module_id
                    WHERE sm.school_id = :school_id
                """),
                {"school_id": school_id},
            )
            for row in modules_result.mappings():
                config["modules"][row["slug"]] = {
                    "name": row["name"],
                    "enabled": bool(row["enabled"]),
                    "config": row["settings"] or {},
                }

            flags_result = await db.execute(
                text("""
                    SELECT ff.flag, sff.enabled
                    FROM school_feature_flags sff
                    JOIN feature_flags ff ON ff.id = sff.feature_flag_id
                    WHERE sff.school_id = :school_id
                """),
                {"school_id": school_id},
            )
            for row in flags_result.mappings():
                config["feature_flags"][row["flag"]] = bool(row["enabled"])
            
            logger.debug("School config loaded from DB for school_id=%s", school_id)
            
            return config

    @staticmethod
    def _should_bypass(path: str) -> bool:
        """
        Check if a path should bypass school context loading.

        Args:
            path: Request URL path.

        Returns:
            True if path doesn't need school context, False otherwise.
        """
        if path in BYPASS_PATHS:
            return True
        if path.startswith(BYPASS_PATH_PREFIXES):
            return True
        return False


def add_school_context_middleware(app: ASGIApp) -> None:
    """
    Register school context middleware with the FastAPI app.

    This middleware MUST run AFTER:
        - Authentication middleware (needs school_id from JWT)

    This middleware SHOULD run BEFORE:
        - Route handlers (so school_config is available)

    Args:
        app: FastAPI application instance.
    """
    app.add_middleware(SchoolContextMiddleware)
    logger.info("School context middleware registered successfully")