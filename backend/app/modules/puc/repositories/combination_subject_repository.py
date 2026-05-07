"""Repository for PUC combination subjects (the 6 subject line-items per combo)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select

from app.core.exceptions import InvalidDataError
from app.db.base_repository import BaseRepository
from app.modules.puc.models.combination_subject import PucCombinationSubject

_IMMUTABLE_MSG = (
    "PucCombinationSubject records are immutable after creation. "
    "Combination subjects cannot be modified or deleted; deactivate the "
    "combination instead."
)


class PucCombinationSubjectRepository(BaseRepository[PucCombinationSubject]):
    """Data-access for puc_combination_subjects.

    School isolation is guaranteed by always querying through a school-scoped
    combination_id (the parent PucCombination is always fetched with school_id
    before any subject operation).
    """

    model = PucCombinationSubject
    pk_field = "id"
    school_id_field = None  # No school_id column — isolated via combination FK
    supports_soft_delete = False
    default_order_field = "id"
    default_order_desc = False

    async def create(self, data: dict[str, Any]) -> PucCombinationSubject:
        return await super().create(data)

    async def get_by_combination(
        self,
        combination_id: int,
    ) -> list[PucCombinationSubject]:
        """Return all subjects for a combination ordered by id."""
        stmt = (
            select(PucCombinationSubject)
            .where(PucCombinationSubject.combination_id == combination_id)
            .order_by(PucCombinationSubject.id)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_by_combination_and_subject(
        self,
        combination_id: int,
        subject_id: int,
    ) -> PucCombinationSubject | None:
        """Lookup a single combination-subject for has_practical check."""
        stmt = (
            select(PucCombinationSubject)
            .where(
                PucCombinationSubject.combination_id == combination_id,
                PucCombinationSubject.subject_id == subject_id,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def bulk_create_subjects(
        self,
        items: list[dict[str, Any]],
    ) -> list[PucCombinationSubject]:
        """Batch-create subject line-items for a combination."""
        return await self.bulk_create(items, resource_type="PucCombinationSubject")

    # ------------------------------------------------------------------
    # Immutability guards (Fix 4)
    # ------------------------------------------------------------------

    async def update(self, *args: Any, **kwargs: Any) -> None:  # type: ignore[override]
        """Combination subjects are immutable — update is forbidden.

        Raises:
            InvalidDataError: Always.  Combination subjects can only be created
                or implicitly deleted (via cascade) when their parent combination
                is deleted.
        """
        raise InvalidDataError(message=_IMMUTABLE_MSG)

    async def delete(self, *args: Any, **kwargs: Any) -> None:  # type: ignore[override]
        """Combination subjects are immutable — direct deletion is forbidden.

        Raises:
            InvalidDataError: Always.  Remove the parent combination instead.
        """
        raise InvalidDataError(message=_IMMUTABLE_MSG)


__all__ = ["PucCombinationSubjectRepository"]
