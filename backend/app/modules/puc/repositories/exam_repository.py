from __future__ import annotations

from sqlalchemy import select, update

from app.modules.puc.models.board_exam_attempt import PucBoardExamAttempt
from app.modules.puc.repositories.puc_scoped_repository import PucScopedRepository


class PucExamRepository(PucScopedRepository[PucBoardExamAttempt]):
    model = PucBoardExamAttempt
    pk_field = "id"
    default_order_field = "created_at"
    default_order_desc = True

    # ------------------------------------------------------------------
    # Year-scoped lookups
    # ------------------------------------------------------------------

    async def get_best_attempt_for_year(
        self,
        student_id: int,
        subject_id: int,
        academic_year_id: int,
        school_id: int,
    ) -> PucBoardExamAttempt | None:
        """Return the best attempt for a student-subject within a single year."""
        stmt = (
            select(PucBoardExamAttempt)
            .where(
                PucBoardExamAttempt.student_id == student_id,
                PucBoardExamAttempt.subject_id == subject_id,
                PucBoardExamAttempt.academic_year_id == academic_year_id,
                PucBoardExamAttempt.school_id == school_id,
                PucBoardExamAttempt.is_best_attempt.is_(True),
            )
            .limit(1)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_all_attempts_for_year(
        self,
        student_id: int,
        subject_id: int,
        academic_year_id: int,
        school_id: int,
    ) -> list[PucBoardExamAttempt]:
        """Return all attempts for a student-subject within a single year."""
        stmt = (
            select(PucBoardExamAttempt)
            .where(
                PucBoardExamAttempt.student_id == student_id,
                PucBoardExamAttempt.subject_id == subject_id,
                PucBoardExamAttempt.academic_year_id == academic_year_id,
                PucBoardExamAttempt.school_id == school_id,
            )
            .order_by(PucBoardExamAttempt.attempt_number)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_attempt_by_natural_key(
        self,
        school_id: int,
        student_id: int,
        academic_year_id: int,
        subject_id: int,
        attempt_number: int,
    ) -> PucBoardExamAttempt | None:
        """Lookup by the unique constraint fields (duplicate check)."""
        stmt = (
            select(PucBoardExamAttempt)
            .where(
                PucBoardExamAttempt.school_id == school_id,
                PucBoardExamAttempt.student_id == student_id,
                PucBoardExamAttempt.academic_year_id == academic_year_id,
                PucBoardExamAttempt.subject_id == subject_id,
                PucBoardExamAttempt.attempt_number == attempt_number,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    # ------------------------------------------------------------------
    # Best-flag management
    # ------------------------------------------------------------------

    async def clear_best_flags(
        self,
        student_id: int,
        subject_id: int,
        academic_year_id: int,
        school_id: int,
        exclude_id: int | None = None,
    ) -> None:
        """Set is_best_attempt=False for all attempts in scope, optionally excluding one."""
        conditions = [
            PucBoardExamAttempt.student_id == student_id,
            PucBoardExamAttempt.subject_id == subject_id,
            PucBoardExamAttempt.academic_year_id == academic_year_id,
            PucBoardExamAttempt.school_id == school_id,
            PucBoardExamAttempt.is_best_attempt.is_(True),
        ]
        if exclude_id is not None:
            conditions.append(PucBoardExamAttempt.id != exclude_id)

        stmt = (
            update(PucBoardExamAttempt)
            .where(*conditions)
            .values(is_best_attempt=False)
        )
        await self.session.execute(stmt)

    # ------------------------------------------------------------------
    # Batch methods (N+1 avoidance)
    # ------------------------------------------------------------------

    async def get_best_attempts_batch(
        self,
        student_id: int,
        subject_ids: list[int],
        academic_year_id: int,
        school_id: int,
    ) -> list[PucBoardExamAttempt]:
        """Fetch best attempts for one student across multiple subjects in one query."""
        if not subject_ids:
            return []
        stmt = (
            select(PucBoardExamAttempt)
            .where(
                PucBoardExamAttempt.school_id == school_id,
                PucBoardExamAttempt.student_id == student_id,
                PucBoardExamAttempt.academic_year_id == academic_year_id,
                PucBoardExamAttempt.subject_id.in_(subject_ids),
                PucBoardExamAttempt.is_best_attempt.is_(True),
            )
            .order_by(PucBoardExamAttempt.subject_id)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_best_attempts_for_cohort(
        self,
        student_ids: list[int],
        academic_year_id: int,
        school_id: int,
    ) -> list[PucBoardExamAttempt]:
        """Fetch best attempts for multiple students (all their subjects) in one query."""
        if not student_ids:
            return []
        stmt = (
            select(PucBoardExamAttempt)
            .where(
                PucBoardExamAttempt.school_id == school_id,
                PucBoardExamAttempt.academic_year_id == academic_year_id,
                PucBoardExamAttempt.student_id.in_(student_ids),
                PucBoardExamAttempt.is_best_attempt.is_(True),
            )
            .order_by(
                PucBoardExamAttempt.student_id,
                PucBoardExamAttempt.subject_id,
            )
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
