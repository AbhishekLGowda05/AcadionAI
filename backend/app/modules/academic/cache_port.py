"""
Shared cache abstraction (Redis-ready). Default implementation is in-process no-op.

Inject a concrete implementation later without changing service call sites.
"""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class SharedCachePort(Protocol):
    async def get_json(self, key: str) -> Any | None:
        ...

    async def set_json(
        self,
        key: str,
        value: Any,
        *,
        ttl_seconds: int | None = None,
    ) -> None:
        ...

    async def delete(self, key: str) -> None:
        ...


class NoopSharedCache:
    async def get_json(self, key: str) -> Any | None:
        return None

    async def set_json(
        self,
        key: str,
        value: Any,
        *,
        ttl_seconds: int | None = None,
    ) -> None:
        return None

    async def delete(self, key: str) -> None:
        return None
