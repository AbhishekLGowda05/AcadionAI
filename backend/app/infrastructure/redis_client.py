"""
Redis Client (Upstash)

Thin wrapper around redis-py async client configured for Upstash.

Provides typed helpers for:
- Cache operations: get_json, set_json, delete, exists
- Atomic counters: incr, incrbyfloat, decr, get_float
- Rate limit bucket helpers
- Key patterns: school:{id}:config, school:{id}:ai_used_month, etc.
- Pipeline support for batched operations
- Health check (PING)

Connection: Uses Upstash Redis protocol with TLS (rediss://).
All operations are async. Connection pool managed at startup via events.py.

Usage:
    from app.infrastructure.redis_client import get_redis, RedisClient

    # In a FastAPI dependency:
    redis = await get_redis()
    await redis.set_json("school:1:config", {"plan": "pro"}, ttl=3600)
    config = await redis.get_json("school:1:config")
"""

from __future__ import annotations

import json
from typing import Any, Optional

import redis.asyncio as aioredis

from app.core.logging import get_logger

logger = get_logger(__name__)

# ======================================================================
# Global Redis instance (set during app startup in events.py)
# ======================================================================

_redis_client: Optional[aioredis.Redis] = None


def set_redis_client(client: aioredis.Redis) -> None:
    """
    Store the Redis client initialised during application startup.

    Called by ``events.py`` lifespan handler — never by application code.
    """
    global _redis_client  # noqa: PLW0603
    _redis_client = client
    logger.info("Redis client registered in infrastructure layer")


def clear_redis_client() -> None:
    """
    Remove the global Redis client reference during shutdown.

    Called by ``events.py`` after closing the Redis connection.
    """
    global _redis_client  # noqa: PLW0603
    _redis_client = None
    logger.debug("Redis client reference cleared")


def get_raw_redis() -> aioredis.Redis:
    """
    Return the raw ``redis.asyncio.Redis`` instance.

    Raises:
        RuntimeError: If called before startup has completed.
    """
    if _redis_client is None:
        raise RuntimeError(
            "Redis client not initialised. "
            "Ensure the application startup (events.py lifespan) has completed."
        )
    return _redis_client


# ======================================================================
# High-level Redis wrapper
# ======================================================================

class RedisClient:
    """
    Typed, async-safe wrapper around ``redis.asyncio.Redis``.

    All methods gracefully handle connection errors and return safe defaults
    so the caller can fall back to the database when Redis is unavailable.

    Example::

        rc = RedisClient(raw_client)
        await rc.set_json("school:1:config", {"plan": "pro"}, ttl=3600)
        config = await rc.get_json("school:1:config")  # dict | None
    """

    def __init__(self, client: aioredis.Redis) -> None:
        self._client = client

    # ---------- JSON helpers ----------

    async def get_json(self, key: str) -> Optional[dict[str, Any]]:
        """
        Fetch a key and deserialise its JSON value.

        Returns:
            Parsed dict, or ``None`` if the key does not exist or Redis is unreachable.
        """
        try:
            raw = await self._client.get(key)
            if raw is None:
                return None
            return json.loads(raw)
        except Exception as exc:
            logger.warning("Redis GET %s failed: %s", key, exc)
            return None

    async def set_json(
        self,
        key: str,
        value: dict[str, Any],
        ttl: int | None = None,
    ) -> bool:
        """
        Serialise *value* to JSON and store under *key*.

        Args:
            key: Redis key.
            value: Dict to serialise.
            ttl: Expire after this many seconds. ``None`` = no expiry.

        Returns:
            ``True`` on success, ``False`` if Redis is unreachable.
        """
        try:
            serialised = json.dumps(value, default=str)
            if ttl:
                await self._client.set(key, serialised, ex=ttl)
            else:
                await self._client.set(key, serialised)
            return True
        except Exception as exc:
            logger.warning("Redis SET %s failed: %s", key, exc)
            return False

    # ---------- Scalar helpers ----------

    async def get(self, key: str) -> Optional[str]:
        """Get a raw string value."""
        try:
            return await self._client.get(key)
        except Exception as exc:
            logger.warning("Redis GET %s failed: %s", key, exc)
            return None

    async def set(
        self,
        key: str,
        value: str | int | float,
        ttl: int | None = None,
    ) -> bool:
        """Set a raw string/numeric value with optional TTL."""
        try:
            if ttl:
                await self._client.set(key, str(value), ex=ttl)
            else:
                await self._client.set(key, str(value))
            return True
        except Exception as exc:
            logger.warning("Redis SET %s failed: %s", key, exc)
            return False

    async def delete(self, key: str) -> bool:
        """Delete a key. Returns True on success."""
        try:
            await self._client.delete(key)
            return True
        except Exception as exc:
            logger.warning("Redis DELETE %s failed: %s", key, exc)
            return False

    async def exists(self, key: str) -> bool:
        """Check whether a key exists."""
        try:
            return bool(await self._client.exists(key))
        except Exception as exc:
            logger.warning("Redis EXISTS %s failed: %s", key, exc)
            return False

    # ---------- Atomic counters ----------

    async def incr(self, key: str) -> Optional[int]:
        """Atomically increment an integer key by 1."""
        try:
            return await self._client.incr(key)
        except Exception as exc:
            logger.warning("Redis INCR %s failed: %s", key, exc)
            return None

    async def getdel(self, key: str) -> str | None:
        """Atomically get and delete a key (Redis 6.2+). Returns the value or None."""
        try:
            return await self._client.getdel(key)
        except Exception as exc:
            logger.warning("Redis GETDEL %s failed: %s", key, exc)
            return None

    async def decr(self, key: str) -> Optional[int]:
        """Atomically decrement an integer key by 1."""
        try:
            return await self._client.decr(key)
        except Exception as exc:
            logger.warning("Redis DECR %s failed: %s", key, exc)
            return None

    async def incrbyfloat(self, key: str, amount: float) -> Optional[float]:
        """Atomically increment a float key by *amount*."""
        try:
            return await self._client.incrbyfloat(key, amount)
        except Exception as exc:
            logger.warning("Redis INCRBYFLOAT %s failed: %s", key, exc)
            return None

    async def get_float(self, key: str) -> float:
        """Get a key and parse as float. Returns 0.0 on miss/error."""
        try:
            raw = await self._client.get(key)
            if raw is None:
                return 0.0
            return float(raw)
        except Exception as exc:
            logger.warning("Redis GET (float) %s failed: %s", key, exc)
            return 0.0

    async def get_int(self, key: str) -> Optional[int]:
        """Get a key and parse as int. Returns None on miss/error."""
        try:
            raw = await self._client.get(key)
            if raw is None:
                return None
            return int(raw)
        except Exception as exc:
            logger.warning("Redis GET (int) %s failed: %s", key, exc)
            return None

    # ---------- TTL management ----------

    async def setex(self, key: str, seconds: int, value: str | int | float) -> bool:
        """Set a value with a mandatory TTL in seconds. Atomic SET + EXPIRE."""
        try:
            await self._client.setex(key, seconds, str(value))
            return True
        except Exception as exc:
            logger.warning("Redis SETEX %s failed: %s", key, exc)
            return False

    async def expire(self, key: str, seconds: int) -> bool:
        """Set a TTL on an existing key."""
        try:
            return bool(await self._client.expire(key, seconds))
        except Exception as exc:
            logger.warning("Redis EXPIRE %s failed: %s", key, exc)
            return False

    async def ttl(self, key: str) -> int:
        """Return remaining TTL in seconds. -1 = no expiry, -2 = key missing."""
        try:
            return await self._client.ttl(key)
        except Exception as exc:
            logger.warning("Redis TTL %s failed: %s", key, exc)
            return -2

    # ---------- Health ----------

    async def ping(self) -> bool:
        """Send PING and expect PONG."""
        try:
            return await self._client.ping()
        except Exception as exc:
            logger.warning("Redis PING failed: %s", exc)
            return False


# ======================================================================
# FastAPI dependency
# ======================================================================

async def get_redis() -> RedisClient:
    """
    FastAPI dependency that provides a :class:`RedisClient` wrapper.

    Injects the global Redis connection created during startup.

    Usage::

        @app.get("/example")
        async def example(redis: RedisClient = Depends(get_redis)):
            config = await redis.get_json("school:1:config")
    """
    return RedisClient(get_raw_redis())
