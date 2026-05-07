"""Repository for PUC subject combinations."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.modules.puc.models.combination import PucCombination
from app.modules.puc.repositories.puc_scoped_repository import PucScopedRepository


class PucCombinationRepository(PucScopedRepository[PucCombination]):
    model = PucCombination
    pk_field = "id"
    default_order_field = "created_at"
    default_order_desc = True

    async def get_by_id_with_subjects(
        self,
        combination_id: int,
        school_id: int,
    ) -> PucCombination | None:
        """Return a combination with its 6 subject line-items eagerly loaded.

        Use this method whenever the API response requires the nested
        ``combination_subjects`` list to avoid N+1 queries.
        """
        stmt = (
            select(PucCombination)
            .where(
                PucCombination.id == combination_id,
                PucCombination.school_id == school_id,
            )
            .options(selectinload(PucCombination.combination_subjects))
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_with_subjects(
        self,
        school_id: int,
        academic_year_id: int,
        stream_id: int | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[PucCombination]:
        """Return combinations with subjects eagerly loaded, scoped to a year."""
        stmt = (
            select(PucCombination)
            .where(
                PucCombination.school_id == school_id,
                PucCombination.academic_year_id == academic_year_id,
            )
            .options(selectinload(PucCombination.combination_subjects))
            .order_by(PucCombination.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        if stream_id is not None:
            stmt = stmt.where(PucCombination.stream_id == stream_id)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())


__all__ = ["PucCombinationRepository"]
