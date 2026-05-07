"""Repository for PUC per-student subject enrollment records."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.modules.puc.models.student_subject import PucStudentSubject
from app.modules.puc.repositories.puc_scoped_repository import PucScopedRepository


class PucStudentSubjectRepository(PucScopedRepository[PucStudentSubject]):
    model = PucStudentSubject
    pk_field = "id"
    default_order_field = "id"
    default_order_desc = False

    async def get_student_subjects(
        self,
        student_id: int,
        academic_year_id: int,
        school_id: int,
    ) -> list[PucStudentSubject]:
        """Return active subject enrollments for a student in an academic year."""
        stmt = (
            select(PucStudentSubject)
            .where(
                PucStudentSubject.student_id == student_id,
                PucStudentSubject.academic_year_id == academic_year_id,
                PucStudentSubject.school_id == school_id,
                PucStudentSubject.is_active.is_(True),
            )
            .options(selectinload(PucStudentSubject.subject))
            .order_by(PucStudentSubject.subject_id)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_student_subject_by_key(
        self,
        school_id: int,
        student_id: int,
        academic_year_id: int,
        subject_id: int,
    ) -> PucStudentSubject | None:
        """Lookup a single record by its unique natural key regardless of
        ``is_active`` status.

        Used during re-enrollment to detect existing inactive records that
        should be reactivated instead of creating a duplicate (which would
        violate ``uq_puc_student_subject_year``).
        """
        stmt = (
            select(PucStudentSubject)
            .where(
                PucStudentSubject.school_id == school_id,
                PucStudentSubject.student_id == student_id,
                PucStudentSubject.academic_year_id == academic_year_id,
                PucStudentSubject.subject_id == subject_id,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_all_students_for_year(
        self,
        academic_year_id: int,
        school_id: int,
    ) -> list[int]:
        """Return distinct student_ids with active enrollments in an academic year."""
        stmt = (
            select(PucStudentSubject.student_id)
            .where(
                PucStudentSubject.academic_year_id == academic_year_id,
                PucStudentSubject.school_id == school_id,
                PucStudentSubject.is_active.is_(True),
            )
            .distinct()
        )
        result = await self.session.execute(stmt)
        return [row[0] for row in result]

    async def get_enrollments_for_cohort(
        self,
        student_ids: list[int],
        academic_year_id: int,
        school_id: int,
    ) -> list[PucStudentSubject]:
        """Return active enrollments for multiple students in one query."""
        if not student_ids:
            return []
        stmt = (
            select(PucStudentSubject)
            .where(
                PucStudentSubject.student_id.in_(student_ids),
                PucStudentSubject.academic_year_id == academic_year_id,
                PucStudentSubject.school_id == school_id,
                PucStudentSubject.is_active.is_(True),
            )
            .options(selectinload(PucStudentSubject.subject))
            .order_by(
                PucStudentSubject.student_id,
                PucStudentSubject.subject_id,
            )
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def count_active_by_combination(
        self,
        combination_id: int,
        academic_year_id: int,
        school_id: int,
    ) -> int:
        """Count distinct students actively enrolled in a combination.

        Used for combination capacity enforcement.  We count distinct
        student_ids because each student has 6 rows per combination.
        """
        # Count is per student, so we count distinct students in the combo.
        # A student enrolled in the combo will have combination_id set and
        # is_active=True.  One subject row is sufficient to prove enrollment.
        stmt = (
            select(PucStudentSubject.student_id)
            .where(
                PucStudentSubject.combination_id == combination_id,
                PucStudentSubject.academic_year_id == academic_year_id,
                PucStudentSubject.school_id == school_id,
                PucStudentSubject.is_active.is_(True),
            )
            .distinct()
        )
        result = await self.session.execute(stmt)
        return len(result.scalars().all())


__all__ = ["PucStudentSubjectRepository"]
