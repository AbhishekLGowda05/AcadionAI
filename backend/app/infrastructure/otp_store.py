"""
OTP & Reset-Token Store — Redis-Backed Temporary Credential Storage

Provides secure, rate-limited storage for:
    - **SMS OTPs** — 6-digit codes with configurable expiry and per-phone
      attempt limits.
    - **Password reset tokens** — one-time-use tokens consumed on first
      verification.

Rate-limiting tiers (enforced via Redis atomic counters):
    1. **Per-phone** — ``SMS_MAX_ATTEMPTS_PER_HOUR`` (e.g. 5)
    2. **Per-school daily** — ``SMS_MAX_PER_SCHOOL_PER_DAY`` (e.g. 500)
    3. **Global daily** — ``SMS_DAILY_BUDGET_CAP`` (e.g. 10 000)

All TTLs and limits are read from ``app.core.config.settings`` so they can
be tuned without code changes.

Key layout::

    otp:{phone}              → hashed OTP code     TTL = OTP_EXPIRY
    otp_attempts:{phone}     → int counter          TTL = 1 hour
    sms_school:{school_id}:d → int daily counter    TTL = midnight rollover
    sms_global:d             → int daily counter    TTL = midnight rollover
    reset:{token}            → JSON payload         TTL = 15 minutes

Design principles:
    - **Never stores plaintext OTP in Redis.** Stores a SHA-256 hash.
    - **Atomic counters** — INCR + EXPIRE ensure race-safe rate limiting.
    - **Graceful degradation** — if Redis is down, methods return safe
      defaults and the caller can decide to reject or fall back.

Usage::

    from app.infrastructure.otp_store import OTPStore
    from app.infrastructure.redis_client import get_redis

    redis = await get_redis()
    store = OTPStore(redis)
    await store.store_otp("+919876543210", "482910")
    ok = await store.verify_otp("+919876543210", "482910")
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from app.core.config import settings
from app.core.logging import get_logger
from app.infrastructure.redis_client import RedisClient

logger = get_logger(__name__)

# ------------------------------------------------------------------
# Key-prefix constants
# ------------------------------------------------------------------

_OTP_PREFIX = "otp:"
_OTP_ATTEMPTS_PREFIX = "otp_attempts:"
_SCHOOL_DAILY_PREFIX = "sms_school:"
_GLOBAL_DAILY_KEY = "sms_global:d"
_RESET_PREFIX = "reset:"

# TTLs (seconds)
_ONE_HOUR = 3600
_ONE_DAY = 86400
_RESET_TOKEN_TTL = 900  # 15 minutes


def _hash_otp(code: str) -> str:
    """Return a hex SHA-256 digest of the OTP code."""
    return hashlib.sha256(code.encode()).hexdigest()


# ------------------------------------------------------------------
# OTP Store
# ------------------------------------------------------------------

class OTPStore:
    """
    Redis-backed store for OTPs and password-reset tokens.

    Instantiate with a :class:`RedisClient`::

        store = OTPStore(redis_client)
    """

    def __init__(self, redis: RedisClient) -> None:
        self._redis = redis

    # ==================================================================
    # OTP operations
    # ==================================================================

    async def store_otp(self, identifier: str, otp_code: str) -> bool:
        """
        Hash and store an OTP for *identifier*.

        The key expires after ``settings.SMS_OTP_EXPIRY_MINUTES`` minutes.

        Returns:
            ``True`` if stored successfully, ``False`` on Redis failure.
        """
        key = f"{_OTP_PREFIX}{identifier}"
        hashed = _hash_otp(otp_code)
        ttl = settings.SMS_OTP_EXPIRY_MINUTES * 60
        ok = await self._redis.set(key, hashed, ttl=ttl)
        if ok:
            logger.debug("OTP stored for identifier=…%s (ttl=%ds)", identifier[-4:], ttl)
        return ok

    async def verify_otp(self, identifier: str, otp_code: str) -> bool:
        """
        Verify and **consume** the OTP for *identifier*.

        Uses atomic ``GETDEL`` (Redis 6.2+) to prevent TOCTOU race
        conditions — the key is fetched and deleted in a single command.

        Returns:
            ``True`` if the code matches, ``False`` otherwise.
        """
        key = f"{_OTP_PREFIX}{identifier}"
        stored = await self._redis.getdel(key)
        if stored is None:
            logger.debug("OTP verify miss for identifier=…%s", identifier[-4:])
            return False

        if stored != _hash_otp(otp_code):
            logger.debug("OTP verify mismatch for identifier=…%s", identifier[-4:])
            return False

        logger.debug("OTP verified and consumed for identifier=…%s", identifier[-4:])
        return True

    # ==================================================================
    # Per-phone attempt counter
    # ==================================================================

    async def get_attempt_count(self, identifier: str) -> int:
        """
        Return the number of OTP attempts for *identifier* in the
        current sliding hour.
        """
        key = f"{_OTP_ATTEMPTS_PREFIX}{identifier}"
        val = await self._redis.get_int(key)
        return val or 0

    async def increment_attempt_count(self, identifier: str) -> int:
        """
        Atomically increment the per-identifier attempt counter.

        The key self-expires after 1 hour, implementing a sliding window.

        Returns:
            New counter value, or ``0`` on Redis failure.
        """
        key = f"{_OTP_ATTEMPTS_PREFIX}{identifier}"
        new_val = await self._redis.incr(key)
        if new_val is None:
            return 0
        # Set TTL only on the first increment (when counter == 1)
        if new_val == 1:
            await self._redis.expire(key, _ONE_HOUR)
        return new_val

    # ==================================================================
    # Per-school daily counter
    # ==================================================================

    async def get_school_daily_count(self, school_id: int) -> int:
        """Return SMS messages sent today for *school_id*."""
        key = f"{_SCHOOL_DAILY_PREFIX}{school_id}:d"
        val = await self._redis.get_int(key)
        return val or 0

    async def increment_school_daily_count(self, school_id: int) -> int:
        """
        Atomically increment the school's daily SMS counter.

        Expires at end-of-day (24 h rolling window).

        Returns:
            New counter value, or ``0`` on Redis failure.
        """
        key = f"{_SCHOOL_DAILY_PREFIX}{school_id}:d"
        new_val = await self._redis.incr(key)
        if new_val is None:
            return 0
        if new_val == 1:
            await self._redis.expire(key, _ONE_DAY)
        return new_val

    # ==================================================================
    # Global daily counter
    # ==================================================================

    async def get_global_daily_count(self) -> int:
        """Return the total SMS messages sent today across all schools."""
        val = await self._redis.get_int(_GLOBAL_DAILY_KEY)
        return val or 0

    async def increment_global_daily_count(self) -> int:
        """
        Atomically increment the platform-wide daily SMS counter.

        Returns:
            New counter value, or ``0`` on Redis failure.
        """
        new_val = await self._redis.incr(_GLOBAL_DAILY_KEY)
        if new_val is None:
            return 0
        if new_val == 1:
            await self._redis.expire(_GLOBAL_DAILY_KEY, _ONE_DAY)
        return new_val

    # ==================================================================
    # Password-reset token
    # ==================================================================

    async def store_reset_token(
        self,
        token: str,
        payload: dict[str, Any],
    ) -> bool:
        """
        Store a password-reset token with associated metadata.

        Args:
            token:   Cryptographically random token (URL-safe).
            payload: Arbitrary data to associate (e.g. ``user_id``,
                     ``school_id``).  Serialised as JSON.

        Returns:
            ``True`` if stored, ``False`` on Redis failure.
        """
        key = f"{_RESET_PREFIX}{token}"
        serialised = json.dumps(payload, default=str)
        ok = await self._redis.set(key, serialised, ttl=_RESET_TOKEN_TTL)
        if ok:
            logger.debug(
                "Reset token stored (ttl=%ds, user=%s)",
                _RESET_TOKEN_TTL,
                payload.get("user_id", "?"),
            )
        return ok

    async def consume_reset_token(self, token: str) -> dict[str, Any] | None:
        """
        Retrieve and **delete** a reset token atomically.

        Uses ``GETDEL`` (Redis 6.2+) to prevent TOCTOU race conditions —
        the key is fetched and deleted in a single command.

        Returns:
            The original payload dict if the token was valid and not yet
            consumed, or ``None`` otherwise.
        """
        key = f"{_RESET_PREFIX}{token}"
        raw = await self._redis.getdel(key)
        if raw is None:
            logger.debug("Reset token not found or expired")
            return None

        try:
            return json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            logger.warning("Reset token payload corrupted")
            return None
