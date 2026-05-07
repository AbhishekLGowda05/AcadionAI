"""PUC Board Exam Service (Step 21).

CRUD for board exam attempts and automatic best-attempt selection.
All pass/fail logic is in the report service (Step 23) — NOT here.
"""

from __future__ import annotations

import logging
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    DuplicateResourceError,
    ResourceNotFoundError,
)
from app.modules.puc.repositories.exam_repository import PucExamRepository
from app.modules.puc.repositories.student_subject_repository import (
    PucStudentSubjectRepository,
)
from app.modules.puc.schemas.exam import (
    BoardExamAttemptCreate,
    BoardExamAttemptResponse,
    BoardExamAttemptUpdate,
)

logger = logging.getLogger(__name__)


class PucBoardExamService:
    """Manage board exam attempts with automatic best-attempt tracking.

    Transaction ownership: this service calls ``session.commit()`` on every
    successful mutation.
    """

    __slots__ = ("session", "exam_repo", "student_subject_repo")

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.exam_repo = PucExamRepository(session)
        self.student_subject_repo = PucStudentSubjectRepository(session)

    # ------------------------------------------------------------------
    # Create
    # ------------------------------------------------------------------

    async def create_attempt(
        self,
        school_id: int,
        payload: BoardExamAttemptCreate,
        actor_id: UUID,
    ) -> BoardExamAttemptResponse:
        """Create a board exam attempt and auto-recompute best."""
        # Validate enrollment
        enrollment = await self.student_subject_repo.get_student_subject_by_key(
            school_id, payload.student_id, payload.academic_year_id, payload.subject_id,
        )
        if enrollment is None or not enrollment.is_active:
            raise ResourceNotFoundError(
                resource_type="PucStudentSubject",
                details={
                    "student_id": payload.student_id,
                    "subject_id": payload.subject_id,
                    "academic_year_id": payload.academic_year_id,
                },
            )

        # Duplicate check
        existing = await self.exam_repo.get_attempt_by_natural_key(
            school_id,
            payload.student_id,
            payload.academic_year_id,
            payload.subject_id,
            payload.attempt_number,
        )
        if existing is not None:
            raise DuplicateResourceError(
                resource_type="PucBoardExamAttempt",
                details={
                    "student_id": payload.student_id,
                    "subject_id": payload.subject_id,
                    "academic_year_id": payload.academic_year_id,
                    "attempt_number": payload.attempt_number,
                },
            )

        data = payload.model_dump()
        data["school_id"] = school_id
        # is_best_attempt from payload is accepted on create; _recompute_best
        # will correct it immediately if wrong.

        try:
            record = await self.exam_repo.create(data)

            # Auto-recompute best attempt after insert
            await self._recompute_best(
                school_id,
                payload.student_id,
                payload.subject_id,
                payload.academic_year_id,
            )
            await self.session.commit()
        except DuplicateResourceError:
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            logger.exception(
                "PUC::BoardExamService::create_attempt failed school_id=%d "
                "student_id=%d subject_id=%d",
                school_id,
                payload.student_id,
                payload.subject_id,
            )
            raise

        # Re-fetch to get the up-to-date is_best_attempt flag
        refreshed = await self.exam_repo.get_by_id(record.id, school_id)
        return BoardExamAttemptResponse.model_validate(refreshed)

    # ------------------------------------------------------------------
    # Update
    # ------------------------------------------------------------------

    async def update_attempt(
        self,
        school_id: int,
        attempt_id: int,
        payload: BoardExamAttemptUpdate,
        actor_id: UUID,
    ) -> BoardExamAttemptResponse:
        """Update a board exam attempt and auto-recompute best.

        ``is_best_attempt`` in the payload is IGNORED — best is always
        determined automatically by highest total_marks.
        """
        existing = await self.exam_repo.get_by_id(attempt_id, school_id)
        if existing is None:
            raise ResourceNotFoundError(resource_type="PucBoardExamAttempt")

        update_data = payload.model_dump(exclude_unset=True)
        # Strip is_best_attempt — callers cannot manually override best
        update_data.pop("is_best_attempt", None)

        if not update_data:
            return BoardExamAttemptResponse.model_validate(existing)

        try:
            await self.exam_repo.update(attempt_id, school_id, update_data)

            # Auto-recompute best — marks may have changed
            await self._recompute_best(
                school_id,
                existing.student_id,
                existing.subject_id,
                existing.academic_year_id,
            )
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            logger.exception(
                "PUC::BoardExamService::update_attempt failed school_id=%d id=%d",
                school_id,
                attempt_id,
            )
            raise

        refreshed = await self.exam_repo.get_by_id(attempt_id, school_id)
        return BoardExamAttemptResponse.model_validate(refreshed)

    # ------------------------------------------------------------------
    # Read
    # ------------------------------------------------------------------

    async def list_attempts(
        self,
        school_id: int,
        student_id: int,
        subject_id: int,
        academic_year_id: int,
    ) -> list[BoardExamAttemptResponse]:
        """List all attempts for a student-subject-year."""
        records = await self.exam_repo.get_all_attempts_for_year(
            student_id, subject_id, academic_year_id, school_id,
        )
        return [BoardExamAttemptResponse.model_validate(r) for r in records]

    async def get_best_attempt(
        self,
        school_id: int,
        student_id: int,
        subject_id: int,
        academic_year_id: int,
    ) -> BoardExamAttemptResponse:
        """Get the best attempt for a student-subject-year."""
        record = await self.exam_repo.get_best_attempt_for_year(
            student_id, subject_id, academic_year_id, school_id,
        )
        if record is None:
            raise ResourceNotFoundError(resource_type="PucBoardExamAttempt")
        return BoardExamAttemptResponse.model_validate(record)

    # ------------------------------------------------------------------
    # Explicit best-attempt recomputation
    # ------------------------------------------------------------------

    async def compute_best_attempt(
        self,
        school_id: int,
        student_id: int,
        subject_id: int,
        academic_year_id: int,
        actor_id: UUID,
    ) -> BoardExamAttemptResponse:
        """Explicitly trigger best-attempt recomputation."""
        try:
            await self._recompute_best(
                school_id, student_id, subject_id, academic_year_id,
            )
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            logger.exception(
                "PUC::BoardExamService::compute_best_attempt failed "
                "school_id=%d student_id=%d subject_id=%d year_id=%d",
                school_id,
                student_id,
                subject_id,
                academic_year_id,
            )
            raise

        best = await self.exam_repo.get_best_attempt_for_year(
            student_id, subject_id, academic_year_id, school_id,
        )
        if best is None:
            raise ResourceNotFoundError(resource_type="PucBoardExamAttempt")
        return BoardExamAttemptResponse.model_validate(best)

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    async def _recompute_best(
        self,
        school_id: int,
        student_id: int,
        subject_id: int,
        academic_year_id: int,
    ) -> None:
        """Select the best attempt (highest total_marks, tie-break: latest
        attempt_number) and set is_best_attempt=True.

        Operates strictly within (school_id, student_id, subject_id, academic_year_id).
        Does NOT commit — caller owns the transaction.
        """
        attempts = await self.exam_repo.get_all_attempts_for_year(
            student_id, subject_id, academic_year_id, school_id,
        )
        if not attempts:
            return

        # Select winner: highest total_marks, then highest attempt_number
        winner = max(
            attempts,
            key=lambda a: (a.total_marks, a.attempt_number),
        )

        # Check if already correct
        others_with_best = [
            a for a in attempts if a.is_best_attempt and a.id != winner.id
        ]
        if winner.is_best_attempt and not others_with_best:
            return  # Already correct — idempotent

        # Clear all best flags except winner
        await self.exam_repo.clear_best_flags(
            student_id, subject_id, academic_year_id, school_id,
            exclude_id=winner.id,
        )

        # Set winner's flag
        if not winner.is_best_attempt:
            await self.exam_repo.update(
                winner.id, school_id, {"is_best_attempt": True},
            )


__all__ = ["PucBoardExamService"]
