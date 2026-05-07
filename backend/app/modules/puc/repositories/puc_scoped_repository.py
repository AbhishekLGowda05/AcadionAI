"""Shared school-scoped CRUD helpers for PUC repositories."""

from __future__ import annotations

from typing import Any, TypeVar

from app.db.base_repository import BaseRepository

ModelT = TypeVar("ModelT")


class PucScopedRepository(BaseRepository[ModelT]):
    school_id_field = "school_id"
    supports_soft_delete = False

    async def create(self, data: dict[str, Any]) -> ModelT:
        return await super().create(data)

    async def get_by_id(self, id: int, school_id: int) -> ModelT | None:
        return await self.get(id, school_id=school_id)

    async def list(
        self,
        school_id: int,
        filters: dict[str, Any] | None = None,
        limit: int | None = 50,
        offset: int | None = 0,
        *,
        order_field: str | None = None,
        order_desc: bool | None = None,
    ) -> list[ModelT]:
        lim = 10_000 if limit is None else limit
        off = 0 if offset is None else offset
        return await super().list(
            school_id=school_id,
            filters=filters,
            limit=lim,
            offset=off,
            order_field=order_field,
            order_desc=order_desc,
        )

    async def update(self, id: int, school_id: int, data: dict[str, Any]) -> ModelT | None:
        return await super().update(id, data, school_id=school_id)

    async def delete(self, id: int, school_id: int) -> bool:
        return await super().delete(id, school_id=school_id)
