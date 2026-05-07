"""PUC Combination Service — Step 10.

Manages PUC subject combinations (sanctioned 6-subject groups per school per
academic year).  Each combination has exactly 2 language subjects and 4
optional subjects as mandated by the Karnataka PUC board.
"""

from __future__ import annotations

import logging
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    DuplicateResourceError,
    InvalidDataError,
    ResourceNotFoundError,
)
from app.modules.puc.repositories.combination_repository import PucCombinationRepository
from app.modules.puc.repositories.combination_subject_repository import (
    PucCombinationSubjectRepository,
)
from app.modules.puc.repositories.student_subject_repository import (
    PucStudentSubjectRepository,
)
from app.modules.puc.schemas.combination import (
    CombinationCreate,
    CombinationResponse,
    CombinationUpdate,
)

logger = logging.getLogger(__name__)


class PucCombinationService:
    """Orchestrates create / read / update / deactivate for PUC combinations.

    Transaction ownership: this service calls ``session.commit()`` on every
    successful mutation.  Repositories only ``flush()``.
    """

    __slots__ = ("session", "combination_repo", "combo_subject_repo", "student_subject_repo")

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.combination_repo = PucCombinationRepository(session)
        self.combo_subject_repo = PucCombinationSubjectRepository(session)
        self.student_subject_repo = PucStudentSubjectRepository(session)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def create_combination(
        self,
        school_id: int,
        payload: CombinationCreate,
        actor_id: UUID,
    ) -> CombinationResponse:
        """Create a new combination with exactly 6 subject line-items atomically.

        The schema-level ``model_validator`` already enforces the
        2-language / 4-optional rule and unique roles.  This service adds:
        - Duplicate code check within the same school+year.
        - Duplicate subject_id check across the 6 subjects.
        """
        logger.info(
            "PUC::CombinationService::create_combination school_id=%d code=%r actor=%s",
            school_id,
            payload.code,
            actor_id,
        )
        try:
            # 1. Guard: no duplicate code for this school+year.
            existing = await self.combination_repo.list(
                school_id,
                filters={
                    "academic_year_id": payload.academic_year_id,
                    "code": payload.code,
                },
                limit=1,
            )
            if existing:
                raise DuplicateResourceError(
                    resource_type="PucCombination",
                    conflicting_field="code",
                )

            # 2. Guard: no duplicate subject_id among the 6 subjects.
            subject_ids = [s.subject_id for s in payload.subjects]
            if len(subject_ids) != len(set(subject_ids)):
                raise InvalidDataError(
                    message="Each subject must be unique within a combination.",
                    details={"duplicate_subject_ids": _find_duplicates(subject_ids)},
                )

            # 3. Create the parent combination record.
            combo_data: dict[str, Any] = {
                "school_id": school_id,
                "academic_year_id": payload.academic_year_id,
                "stream_id": payload.stream_id,
                "code": payload.code,
                "name": payload.name,
                "is_sanctioned": payload.is_sanctioned,
                "max_students": payload.max_students,
            }
            combination = await self.combination_repo.create(combo_data)

            # 4. Bulk-create the 6 combination-subject line-items.
            subject_rows = [
                {
                    "combination_id": combination.id,
                    "subject_id": s.subject_id,
                    "part": s.part,
                    "subject_role": s.subject_role,
                    "has_practical": s.has_practical,
                    "theory_max_marks": s.theory_max_marks,
                    "practical_max_marks": s.practical_max_marks,
                    "ia_max_marks": s.ia_max_marks,
                    "periods_per_week": s.periods_per_week,
                }
                for s in payload.subjects
            ]
            await self.combo_subject_repo.bulk_create_subjects(subject_rows)

            await self.session.commit()

            # 5. Re-fetch with subjects for the full response.
            combo_with_subjects = await self.combination_repo.get_by_id_with_subjects(
                combination.id,
                school_id,
            )
            logger.info(
                "PUC::CombinationService::create_combination created id=%d school_id=%d",
                combination.id,
                school_id,
            )
            return CombinationResponse.model_validate(combo_with_subjects)

        except (DuplicateResourceError, InvalidDataError):
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            logger.exception(
                "PUC::CombinationService::create_combination failed school_id=%d",
                school_id,
            )
            raise

    async def get_combination(
        self,
        school_id: int,
        combination_id: int,
    ) -> CombinationResponse:
        """Fetch a single combination with its subjects."""
        combination = await self.combination_repo.get_by_id_with_subjects(
            combination_id,
            school_id,
        )
        if combination is None:
            raise ResourceNotFoundError(resource_type="PucCombination")
        return CombinationResponse.model_validate(combination)

    async def list_combinations(
        self,
        school_id: int,
        academic_year_id: int,
        stream_id: int | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[CombinationResponse]:
        """Return combinations for a school + academic year, optionally filtered
        by stream.  Subjects are eagerly loaded to avoid N+1.
        """
        combinations = await self.combination_repo.list_with_subjects(
            school_id=school_id,
            academic_year_id=academic_year_id,
            stream_id=stream_id,
            limit=limit,
            offset=offset,
        )
        return [CombinationResponse.model_validate(c) for c in combinations]

    async def update_combination(
        self,
        school_id: int,
        combination_id: int,
        payload: CombinationUpdate,
        actor_id: UUID,
    ) -> CombinationResponse:
        """Update mutable fields of an existing combination.

        Only ``name``, ``is_sanctioned``, ``max_students``, and ``is_active``
        are updatable.  Subject line-items are immutable after creation.
        """
        logger.info(
            "PUC::CombinationService::update_combination id=%d school_id=%d actor=%s",
            combination_id,
            school_id,
            actor_id,
        )
        combination = await self.combination_repo.get_by_id(combination_id, school_id)
        if combination is None:
            raise ResourceNotFoundError(resource_type="PucCombination")

        updates = payload.model_dump(exclude_unset=True)
        if not updates:
            return await self.get_combination(school_id, combination_id)

        try:
            await self.combination_repo.update(combination_id, school_id, updates)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            logger.exception(
                "PUC::CombinationService::update_combination failed id=%d school_id=%d",
                combination_id,
                school_id,
            )
            raise

        return await self.get_combination(school_id, combination_id)

    async def deactivate_combination(
        self,
        school_id: int,
        combination_id: int,
        actor_id: UUID,
    ) -> bool:
        """Soft-deactivate a combination.

        Rejected if there are active student enrollments — deactivating a
        combination that students depend on would leave dangling data.
        """
        logger.info(
            "PUC::CombinationService::deactivate_combination id=%d school_id=%d actor=%s",
            combination_id,
            school_id,
            actor_id,
        )
        combination = await self.combination_repo.get_by_id(combination_id, school_id)
        if combination is None:
            raise ResourceNotFoundError(resource_type="PucCombination")

        if not combination.is_active:
            return True  # Already inactive — idempotent.

        # Guard: no active student enrollments.
        active_student_count = await self.student_subject_repo.count_active_by_combination(
            combination_id=combination_id,
            academic_year_id=combination.academic_year_id,
            school_id=school_id,
        )
        if active_student_count > 0:
            raise InvalidDataError(
                message=(
                    "Cannot deactivate a combination with active student enrollments. "
                    "Withdraw all students first."
                ),
                details={
                    "combination_id": combination_id,
                    "active_student_count": active_student_count,
                },
            )

        try:
            await self.combination_repo.update(
                combination_id,
                school_id,
                {"is_active": False},
            )
            await self.session.commit()
            return True
        except Exception:
            await self.session.rollback()
            logger.exception(
                "PUC::CombinationService::deactivate_combination failed id=%d school_id=%d",
                combination_id,
                school_id,
            )
            raise


# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------

def _find_duplicates(items: list[Any]) -> list[Any]:
    seen: set[Any] = set()
    dups: list[Any] = []
    for item in items:
        if item in seen:
            dups.append(item)
        seen.add(item)
    return dups


__all__ = ["PucCombinationService"]
