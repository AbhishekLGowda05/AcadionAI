"""
Application Lifecycle Events — Startup & Shutdown Manager

Registered via FastAPI's ``lifespan`` context manager (FastAPI ≥ 0.100).

Startup responsibilities:
    1. Initialise structured logging
    2. Validate configuration (fail fast)
    3. Create async database connection pool (via ``db.session.init_db``)
    4. Connect to Upstash Redis (via ``infrastructure.redis_client``)
    4b. Initialise shared HTTP client (via ``infrastructure.http_client``)
    5. Initialise Sentry (production only)
    6. Log startup completion with elapsed time

Shutdown responsibilities:
    1. Close HTTP client (cancel inflight requests)
    2. Close Redis connection
    3. Close database connection pool (via ``db.session.close_db``)
    4. Flush Sentry event queue
    5. Log shutdown completion

Integration:
    - Database engine + session factory: managed by ``app.db.session``
    - Redis client: managed by ``app.infrastructure.redis_client``
    - HTTP client: managed by ``app.infrastructure.http_client``
    - This module only orchestrates the init/close lifecycle.

Philosophy: **Fail fast** — if any critical resource is unreachable on startup,
crash immediately rather than running in a broken state.
"""

from __future__ import annotations

import time
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import redis.asyncio as aioredis
from fastapi import FastAPI

from app.core.config import settings
from app.core.logging import get_logger, setup_logging
from app.core.security import validate_jwt_startup_configuration
from app.db.session import check_db_health, close_db, init_db
from app.infrastructure.redis_client import clear_redis_client, set_redis_client
from app.workers.scheduler import start_scheduler, shutdown_scheduler


logger = get_logger(__name__)


# ======================================================================
# Health-check helpers
# ======================================================================

async def check_redis_health(redis_client: aioredis.Redis) -> bool:
    """
    Send a ``PING`` to Redis and expect ``PONG``.

    Args:
        redis_client: An ``redis.asyncio.Redis`` instance.

    Returns:
        ``True`` if PONG received, ``False`` otherwise.
    """
    try:
        result = await redis_client.ping()
        return bool(result)
    except Exception as exc:
        logger.error("Redis health-check failed: %s", exc)
        return False


# ======================================================================
# Lifespan (startup + shutdown in one context manager)
# ======================================================================

@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """
    FastAPI lifespan context manager.

    Everything before ``yield`` runs at startup;
    everything after ``yield`` runs at shutdown.
    """
    start = time.monotonic()

    # ---- 1. Logging ----
    setup_logging(log_level=settings.LOG_LEVEL)
    logger.info(
        "Starting %s v%s [env=%s]",
        settings.APP_NAME,
        settings.APP_VERSION,
        settings.APP_ENV,
    )

    # ---- 2. Validate configuration ----
    try:
        settings.validate_critical_secrets()
        validate_jwt_startup_configuration()
        logger.info("Configuration validation passed")
    except ValueError as exc:
        logger.critical("Configuration validation FAILED: %s", exc)
        raise

    # ---- 3. Database connection pool (via db.session) ----
    try:
        engine = await init_db()

        if await check_db_health():
            logger.info(
                "Database connection pool initialised (pool_size=%d)",
                settings.DB_POOL_SIZE,
            )
        else:
            logger.critical("Database unreachable — aborting startup")
            raise RuntimeError("Database health-check failed on startup")

        # Also expose on app.state for middleware/health-check access
        app.state.db_engine = engine
    except SystemExit:
        # init_db raises SystemExit on failure — re-raise directly
        raise
    except RuntimeError:
        raise
    except Exception as exc:
        logger.critical("Failed to initialise database: %s", exc)
        raise

    # ---- 4. Redis connection ----
    raw_redis: aioredis.Redis | None = None
    try:
        raw_redis = aioredis.from_url(
            settings.REDIS_URL,
            max_connections=settings.REDIS_MAX_CONNECTIONS,
            socket_timeout=settings.REDIS_SOCKET_TIMEOUT,
            decode_responses=True,
        )
        if await check_redis_health(raw_redis):
            logger.info("Redis connection established")
        else:
            logger.critical("Redis unreachable — aborting startup")
            raise RuntimeError("Redis health-check failed on startup")

        # Register with the infrastructure layer so get_redis() works
        set_redis_client(raw_redis)

        # Also expose on app.state for middleware/health-check access
        app.state.redis = raw_redis
    except RuntimeError:
        raise
    except Exception as exc:
        logger.critical("Failed to connect to Redis: %s", exc)
        raise

    # ---- 4b. HTTP Client ----
    from app.infrastructure.http_client import _http_client_instance
    try:
        await _http_client_instance.connect()
        logger.info("HTTP client initialised")
    except Exception as exc:
        # Non-fatal — external API calls will fail but app can serve DB routes
        logger.warning("HTTP client initialisation failed (non-fatal): %s", exc)

    # ---- 5. Sentry (production only) ----
    if settings.SENTRY_DSN:
        try:
            import sentry_sdk
            from sentry_sdk.integrations.fastapi import FastApiIntegration
            from sentry_sdk.integrations.sqlalchemy import SqlalchemyIntegration

            sentry_sdk.init(
                dsn=settings.SENTRY_DSN,
                environment=settings.APP_ENV,
                release=f"{settings.APP_NAME}@{settings.APP_VERSION}",
                traces_sample_rate=settings.SENTRY_TRACES_SAMPLE_RATE,
                integrations=[
                    FastApiIntegration(transaction_style="endpoint"),
                    SqlalchemyIntegration(),
                ],
                send_default_pii=False,  # Never send PII to Sentry
            )
            logger.info(
                "Sentry initialised (env=%s, sample_rate=%.2f)",
                settings.APP_ENV,
                settings.SENTRY_TRACES_SAMPLE_RATE,
            )
        except Exception as exc:
            logger.warning("Sentry initialisation failed (non-fatal): %s", exc)
    else:
        logger.info("Sentry DSN not configured — error tracking disabled")
    
    # ---- 6. Background worker scheduler ----
    try:
        await start_scheduler()
        logger.info("Background worker scheduler started")
    except Exception as exc:
        # Decide policy:
        # Option A (recommended for you): fail fast
        logger.critical("Failed to start scheduler: %s", exc, exc_info=True)
        raise
        # Option B: degrade gracefully (comment Option A if you want this)
        # logger.warning("Starting application WITHOUT background workers")

    elapsed = (time.monotonic() - start) * 1000
    logger.info("✅ Startup complete in %.0fms", elapsed)

    # ===== Hand control to the application =====
    yield

    # ===== SHUTDOWN =====
    logger.info("Shutdown initiated")

    # ---- Stop background worker scheduler ----
    try:
        await shutdown_scheduler()
        logger.info("Background worker scheduler stopped")
    except Exception as exc:
        logger.warning("Error shutting down scheduler: %s", exc, exc_info=True)

    # Close HTTP client first (may have inflight requests to cancel)
    try:
        await _http_client_instance.disconnect()
        logger.info("HTTP client closed")
    except Exception as exc:
        logger.warning("Error closing HTTP client: %s", exc)

    # Close Redis
    if raw_redis is not None:
        try:
            await raw_redis.aclose()
            clear_redis_client()
            logger.info("Redis connection closed")
        except Exception as exc:
            logger.warning("Error closing Redis: %s", exc)

    # Close database engine (via db.session — cleans up module-level state)
    await close_db()

    # Flush Sentry
    if settings.SENTRY_DSN:
        try:
            import sentry_sdk
            sentry_sdk.flush(timeout=5)
            logger.info("Sentry events flushed")
        except Exception:
            pass  # Best effort — don't block shutdown

    logger.info("Shutdown complete ✅")
