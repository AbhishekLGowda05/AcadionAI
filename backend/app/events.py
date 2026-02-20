"""
Application lifespan events.

Initializes Redis on startup and cleans up on shutdown.
"""

from __future__ import annotations

from contextlib import asynccontextmanager

import redis.asyncio as aioredis

from fastapi import FastAPI

from app.core.config import settings
from app.core.logging import get_logger

from app.infrastructure.redis_client import (
    set_redis_client,
    clear_redis_client,
)

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):

    # ============================
    # STARTUP
    # ============================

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


    yield


    # ============================
    # SHUTDOWN
    # ============================

    logger.info("Application shutdown...")

    try:

        clear_redis_client()

        logger.info("Redis cleared")

    except Exception as e:

        logger.error("Redis shutdown error: %s", e)
