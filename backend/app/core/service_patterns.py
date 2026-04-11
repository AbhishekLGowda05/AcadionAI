from __future__ import annotations

import asyncio
import time
from collections import deque
from collections.abc import Awaitable, Callable
from typing import Any, TypeVar

from app.core.config import settings
from app.core.exceptions import ExternalServiceError
from app.core.logging import get_logger

T = TypeVar("T")

_logger = get_logger(__name__)


def audit_write(
    lg: Any,
    *,
    action_type: str,
    actor_id: str,
    resource_id: str | None,
    school_id: int | str,
    **extra: Any,
) -> None:
    lg.info(
        "audit_write",
        extra={
            "action_type": action_type,
            "actor_id": actor_id,
            "resource_id": resource_id,
            "school_id": school_id,
            **extra,
        },
    )


def log_before_raise(
    lg: Any,
    exc: BaseException,
    message: str,
    *,
    extra: dict[str, Any] | None = None,
) -> None:
    merged = {**(extra or {}), "exc_type": type(exc).__name__}
    if isinstance(exc, ExternalServiceError):
        lg.error(message, extra=merged, exc_info=exc)
    else:
        lg.warning(message, extra=merged)
    raise exc


async def retry_external_async(
    factory: Callable[[], Awaitable[T]],
    *,
    op_name: str,
    lg: Any | None = None,
    max_attempts: int | None = None,
    delay_sec: float | None = None,
) -> T:
    log = lg or _logger
    attempts = max_attempts if max_attempts is not None else settings.HTTP_MAX_RETRIES
    delay = delay_sec if delay_sec is not None else 0.25
    last: ExternalServiceError | None = None
    for attempt in range(attempts):
        try:
            return await factory()
        except ExternalServiceError as e:
            last = e
            if attempt < attempts - 1:
                await asyncio.sleep(delay)
                continue
            log_before_raise(
                log,
                e,
                f"{op_name} failed after {attempts} attempts",
                extra={"attempts": attempts, "op": op_name},
            )
    raise last  # pragma: no cover


class SimpleMinuteRateLimiter:
    def __init__(self) -> None:
        self._deques: dict[str, deque[float]] = {}
        self._lock = asyncio.Lock()

    async def allow(self, key: str, max_per_minute: int) -> bool:
        async with self._lock:
            now = time.monotonic()
            dq = self._deques.setdefault(key, deque())
            while dq and now - dq[0] > 60.0:
                dq.popleft()
            if len(dq) >= max_per_minute:
                return False
            dq.append(now)
            return True


_notification_external_limiter = SimpleMinuteRateLimiter()


async def allow_notification_external(school_id: int) -> bool:
    key = f"notification_external:{school_id}"
    return await _notification_external_limiter.allow(
        key,
        settings.RATE_LIMIT_REQUESTS_PER_MINUTE,
    )
