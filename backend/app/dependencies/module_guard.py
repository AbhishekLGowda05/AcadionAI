"""
Module Access Enforcement Dependency

Factory dependency that gates route handlers behind module subscription checks.

Flow:
    1. Authenticate user (via ``get_current_user``).
    2. Load school configuration from Redis cache (1-hour TTL).
    3. On cache miss → query database, cache the result.
    4. Verify the requested module is enabled for this school.
    5. Return enriched context (user + school config) to the route handler.

If the module is not enabled, a ``403 MODULE_NOT_ENABLED`` response is returned
**before** any business logic executes.

Performance:
    - Cache hit path:  ~2 ms
    - Cache miss path:  ~50 ms (single DB query + Redis SET)
    - Target hit rate:  > 95 %

Usage::

    from app.dependencies.module_guard import require_module

    @router.get("/finance/invoices")
    async def list_invoices(ctx: dict = Depends(require_module("finance"))):
        school_id = ctx["user"]["school_id"]
        ...
"""

from __future__ import annotations

from typing import Any, Callable

from fastapi import Depends, Request
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.constants import CACHE_TTL_SCHOOL_CONFIG
from app.core.exceptions import ModuleNotEnabledError, SchoolNotFoundError
from app.core.logging import get_logger
from app.db.session import get_db
from app.dependencies.auth import get_current_user
from app.infrastructure.redis_client import RedisClient, get_redis

logger = get_logger(__name__)


# ======================================================================
# Internal: Load school config from database
# ======================================================================

async def _load_school_config_from_db(
    school_id: int,
    db: AsyncSession,
) -> dict[str, Any]:
    """
    Query the database for the full school configuration.

    Fetches:
    - School record (name, plan, status, suspension flag).
    - Enabled modules (via ``school_modules`` join).

    Args:
        school_id: School identifier from JWT.
        db: Active database session.

    Returns:
        Config dict ready to cache in Redis.

    Raises:
        SchoolNotFoundError: If no school row matches the ID.
    """
    # ---------- School base info ----------
    school_row = await db.execute(
        text("""
            SELECT school_id, name, is_active, is_suspended, configuration
            FROM schools
            WHERE school_id = :school_id
            LIMIT 1
        """),
        {"school_id": school_id},
    )
    school = school_row.mappings().first()
    if not school:
        raise SchoolNotFoundError(school_id=str(school_id))

    configuration = school["configuration"] or {}
    config: dict[str, Any] = {
        "school_id": school["school_id"],
        "school_name": school["name"],
        "plan_tier": configuration.get("plan_tier"),
        "is_suspended": bool(school["is_suspended"]),
        "is_active": bool(school["is_active"]),
        "modules": {},
    }

    # ---------- Enabled modules ----------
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

    return config


# ======================================================================
# Internal: Get school config (cache-first)
# ======================================================================

async def _get_school_config(
    school_id: int,
    redis: RedisClient,
    db: AsyncSession,
) -> dict[str, Any]:
    """
    Retrieve school configuration with Redis-first, DB-fallback pattern.

    1. Check Redis cache (key ``school:{id}:config``).
    2. On miss → load from DB → cache for ``CACHE_TTL_SCHOOL_CONFIG`` seconds.
    3. On Redis failure → silently fall back to DB and log a warning.

    Returns:
        School config dict.
    """
    cache_key = f"school:{school_id}:config"

    # Try cache first
    config = await redis.get_json(cache_key)
    if config is not None:
        logger.debug("School config cache HIT (school_id=%s)", school_id)
        return config

    # Cache miss — load from DB
    logger.debug("School config cache MISS (school_id=%s) — querying database", school_id)
    config = await _load_school_config_from_db(school_id, db)

    # Populate cache (best-effort — don't fail if Redis is down)
    cached = await redis.set_json(cache_key, config, ttl=CACHE_TTL_SCHOOL_CONFIG)
    if cached:
        logger.debug("School config cached (school_id=%s, ttl=%ds)", school_id, CACHE_TTL_SCHOOL_CONFIG)
    else:
        logger.warning("Failed to cache school config (school_id=%s) — Redis unavailable", school_id)

    return config


# ======================================================================
# require_module — Public dependency factory
# ======================================================================

def require_module(module_slug: str) -> Callable:
    """
    Dependency factory: gate a route behind a module subscription check.

    Args:
        module_slug: The slug of the required module (e.g. ``"finance"``,
            ``"timetable"``, ``"academics"``).

    Returns:
        An async dependency function that resolves to a context dict::

            {
                "user": { ... },           # from get_current_user
                "school_config": { ... },   # full school config
                "module_config": { ... },   # config for the specific module
            }

    Raises:
        ModuleNotEnabledError (403): If the school has not enabled the module.
        SchoolNotFoundError (404): If the school does not exist in the DB.

    Example::

        @router.get("/timetable")
        async def get_timetable(ctx: dict = Depends(require_module("timetable"))):
            user = ctx["user"]
            ...
    """

    async def _module_checker(
        request: Request,
        user: dict[str, Any] = Depends(get_current_user),
        redis: RedisClient = Depends(get_redis),
        db: AsyncSession = Depends(get_db),
    ) -> dict[str, Any]:
        school_id = int(user["school_id"])

        school_config = getattr(request.state, "school_config", None)
        if school_config is None:
            school_config = await _get_school_config(school_id, redis, db)

        # Check if the school is active and not suspended
        if not school_config.get("is_active"):
            logger.warning(
                "School inactive — blocking request (school_id=%s)",
                school_id,
            )
            raise ModuleNotEnabledError(
                module_name=module_slug,
                school_plan="inactive",
            )

        if school_config.get("is_suspended"):
            logger.warning(
                "School suspended — blocking request (school_id=%s)",
                school_id,
            )
            raise ModuleNotEnabledError(
                module_name=module_slug,
                school_plan="suspended",
            )

        # Check if the requested module is enabled
        modules_map = school_config.get("modules") or {}
        module_config = modules_map.get(module_slug)
        if not module_config or not module_config.get("enabled"):
            if not modules_map or module_slug not in modules_map:
                cache_key = f"school:{school_id}:config"
                await redis.delete(cache_key)
                school_config = await _load_school_config_from_db(school_id, db)
                await redis.set_json(
                    cache_key, school_config, ttl=CACHE_TTL_SCHOOL_CONFIG
                )
                request.state.school_config = school_config
                module_config = (school_config.get("modules") or {}).get(
                    module_slug
                )

        if not module_config or not module_config.get("enabled"):
            logger.warning(
                "Module '%s' not enabled for school_id=%s (plan=%s)",
                module_slug,
                school_id,
                school_config.get("plan_tier"),
            )
            raise ModuleNotEnabledError(
                module_name=module_slug,
                school_plan=school_config.get("plan_tier"),
            )

        logger.debug(
            "Module check passed: module=%s school_id=%s",
            module_slug,
            school_id,
        )

        return {
            "user": user,
            "school_config": school_config,
            "module_config": module_config,
        }

    return _module_checker
