from __future__ import annotations

from typing import Any

from sqlalchemy import exists, select

from app.modules.puc.models.internal_assessment import PucInternalAssessment
from app.modules.puc.repositories.puc_scoped_repository import PucScopedRepository


class PucAssessmentRepository(PucScopedRepository[PucInternalAssessment]):
    model = PucInternalAssessment
    pk_field = "id"
    default_order_field = "created_at"
    default_order_desc = True

    async def get_student_ia(
        self,
        student_id: int,
        subject_id: int,
        academic_year_id: int,
        school_id: int,
    ) -> list[PucInternalAssessment]:
        stmt = (
            select(PucInternalAssessment)
            .where(
                PucInternalAssessment.student_id == student_id,
                PucInternalAssessment.subject_id == subject_id,
                PucInternalAssessment.academic_year_id == academic_year_id,
                PucInternalAssessment.school_id == school_id,
            )
            .order_by(PucInternalAssessment.component_key)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_ia_by_component(
        self,
        student_id: int,
        component_key: str,
        school_id: int,
    ) -> list[PucInternalAssessment]:
        stmt = (
            select(PucInternalAssessment)
            .where(
                PucInternalAssessment.student_id == student_id,
                PucInternalAssessment.component_key == component_key,
                PucInternalAssessment.school_id == school_id,
            )
            .order_by(
                PucInternalAssessment.academic_year_id.desc(),
                PucInternalAssessment.subject_id,
            )
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def bulk_create_ia(
        self,
        items: list[dict[str, Any]],
    ) -> list[PucInternalAssessment]:
        return await self.bulk_create(items)

    async def get_by_natural_key(
        self,
        school_id: int,
        student_id: int,
        academic_year_id: int,
        subject_id: int,
        component_key: str,
    ) -> PucInternalAssessment | None:
        """Lookup by the unique constraint fields."""
        stmt = (
            select(PucInternalAssessment)
            .where(
                PucInternalAssessment.school_id == school_id,
                PucInternalAssessment.student_id == student_id,
                PucInternalAssessment.academic_year_id == academic_year_id,
                PucInternalAssessment.subject_id == subject_id,
                PucInternalAssessment.component_key == component_key,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_batch_student_ia(
        self,
        student_ids: list[int],
        subject_id: int,
        academic_year_id: int,
        school_id: int,
    ) -> list[PucInternalAssessment]:
        """Fetch all IA records for multiple students in one query (N+1 avoidance)."""
        if not student_ids:
            return []
        stmt = (
            select(PucInternalAssessment)
            .where(
                PucInternalAssessment.school_id == school_id,
                PucInternalAssessment.student_id.in_(student_ids),
                PucInternalAssessment.subject_id == subject_id,
                PucInternalAssessment.academic_year_id == academic_year_id,
            )
            .order_by(
                PucInternalAssessment.student_id,
                PucInternalAssessment.component_key,
            )
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_all_student_ia_for_year(
        self,
        student_id: int,
        academic_year_id: int,
        school_id: int,
    ) -> list[PucInternalAssessment]:
        """Fetch all IA records for a student across all subjects in one query.

        Used by compute_all_for_student in eligibility service to eliminate
        one get_student_ia call per subject.
        """
        stmt = (
            select(PucInternalAssessment)
            .where(
                PucInternalAssessment.school_id == school_id,
                PucInternalAssessment.student_id == student_id,
                PucInternalAssessment.academic_year_id == academic_year_id,
            )
            .order_by(
                PucInternalAssessment.subject_id,
                PucInternalAssessment.component_key,
            )
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_batch_students_all_ia(
        self,
        student_ids: list[int],
        academic_year_id: int,
        school_id: int,
    ) -> list[PucInternalAssessment]:
        """Fetch all IA records for multiple students across all subjects in one query.

        Used by aggregate report to avoid per-student DB calls.
        """
        if not student_ids:
            return []
        stmt = (
            select(PucInternalAssessment)
            .where(
                PucInternalAssessment.school_id == school_id,
                PucInternalAssessment.student_id.in_(student_ids),
                PucInternalAssessment.academic_year_id == academic_year_id,
            )
            .order_by(
                PucInternalAssessment.student_id,
                PucInternalAssessment.subject_id,
                PucInternalAssessment.component_key,
            )
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def exists_for_component(
        self,
        school_id: int,
        academic_year_id: int,
        component_key: str,
    ) -> bool:
        """Return True if any IA record exists for this component_key in this scope.

        Uses EXISTS subquery — more efficient than list(..., limit=1) since
        the DB stops at the first matching row without loading any columns.
        """
        stmt = select(
            exists().where(
                PucInternalAssessment.school_id == school_id,
                PucInternalAssessment.academic_year_id == academic_year_id,
                PucInternalAssessment.component_key == component_key,
            )
        )
        result = await self.session.execute(stmt)
        return bool(result.scalar())
