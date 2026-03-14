"""
Application lifespan events.

Initializes Redis and shared HTTP client on startup and cleans up on shutdown.
"""

from __future__ import annotations

from contextlib import asynccontextmanager

import httpx
import redis.asyncio as aioredis

from fastapi import FastAPI

from app.core.config import settings
from app.core.logging import get_logger

from app.infrastructure.redis_client import (
    set_redis_client,
    clear_redis_client,
)

logger = get_logger(__name__)

# ------------------------------------------------------------------
# Shared httpx.AsyncClient singleton for Supabase Auth calls
# ------------------------------------------------------------------
_http_client: httpx.AsyncClient | None = None


def get_http_client() -> httpx.AsyncClient:
    """Return the shared httpx.AsyncClient (created at startup)."""
    if _http_client is None:
        raise RuntimeError(
            "HTTP client not initialised. "
            "Ensure the application startup (events.py lifespan) has completed."
        )
    return _http_client


@asynccontextmanager
async def lifespan(app: FastAPI):

    # ============================
    # STARTUP
    # ============================

    global _http_client  # noqa: PLW0603

    logger.info("Application startup...")

    try:

        redis = aioredis.from_url(

            settings.REDIS_URL,

            decode_responses=True,

        )

        set_redis_client(redis)

        logger.info("Redis initialized successfully")

    except Exception as e:

        logger.error("Redis initialization failed: %s", e)

    # Shared httpx client for Supabase Auth calls
    _http_client = httpx.AsyncClient(
        timeout=httpx.Timeout(15.0),
        limits=httpx.Limits(
            max_keepalive_connections=20,
            max_connections=50,
        ),
    )
    logger.info("Shared httpx client initialized")

    yield


    # ============================
    # SHUTDOWN
    # ============================

    logger.info("Application shutdown...")

    if _http_client is not None:
        await _http_client.aclose()
        _http_client = None
        logger.info("Shared httpx client closed")

    try:

        clear_redis_client()

        logger.info("Redis cleared")

    except Exception as e:

        logger.error("Redis shutdown error: %s", e)
