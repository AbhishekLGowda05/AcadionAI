"""Repository for PUC offering-student roster membership."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select

from app.modules.puc.models.offering_student import PucOfferingStudent
from app.modules.puc.repositories.puc_scoped_repository import PucScopedRepository


class PucOfferingStudentRepository(PucScopedRepository[PucOfferingStudent]):
    model = PucOfferingStudent
    pk_field = "id"
    default_order_field = "enrolled_at"
    default_order_desc = True

    async def create(self, data: dict[str, Any]) -> PucOfferingStudent:
        return await super().create(
            data,
            resource_type="PucOfferingStudent",
            conflicting_field="offering_id+student_id",
        )

    async def get_active_for_student_subject_year(
        self,
        student_id: int,
        subject_id: int,
        academic_year_id: int,
        school_id: int,
    ) -> PucOfferingStudent | None:
        """Return the one active offering enrollment for a student-subject-year.

        Enforces the business rule: a student may belong to at most one active
        offering per subject per academic year (partial unique index
        ``uq_puc_student_active_offering``).
        """
        stmt = (
            select(PucOfferingStudent)
            .where(
                PucOfferingStudent.student_id == student_id,
                PucOfferingStudent.subject_id == subject_id,
                PucOfferingStudent.academic_year_id == academic_year_id,
                PucOfferingStudent.school_id == school_id,
                PucOfferingStudent.is_active.is_(True),
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_offering_student(
        self,
        offering_id: int,
        student_id: int,
        school_id: int,
    ) -> PucOfferingStudent | None:
        """Return a specific offering-student record (any active status)."""
        stmt = (
            select(PucOfferingStudent)
            .where(
                PucOfferingStudent.offering_id == offering_id,
                PucOfferingStudent.student_id == student_id,
                PucOfferingStudent.school_id == school_id,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_active_for_student_year(
        self,
        student_id: int,
        academic_year_id: int,
        school_id: int,
    ) -> list[PucOfferingStudent]:
        """Return all active offering enrollments for a student in a year.

        Used during student withdrawal to cascade-deactivate offering memberships.
        """
        stmt = (
            select(PucOfferingStudent)
            .where(
                PucOfferingStudent.student_id == student_id,
                PucOfferingStudent.academic_year_id == academic_year_id,
                PucOfferingStudent.school_id == school_id,
                PucOfferingStudent.is_active.is_(True),
            )
            .order_by(PucOfferingStudent.subject_id)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_active_for_student_ids_year(
        self,
        student_ids: list[int],
        academic_year_id: int,
        school_id: int,
    ) -> list[PucOfferingStudent]:
        """Return all active offering memberships for a batch of students in ONE query.

        Eliminates the O(N) per-student loop in cascade_bulk_daily.
        """
        if not student_ids:
            return []
        stmt = (
            select(PucOfferingStudent)
            .where(
                PucOfferingStudent.student_id.in_(student_ids),
                PucOfferingStudent.academic_year_id == academic_year_id,
                PucOfferingStudent.school_id == school_id,
                PucOfferingStudent.is_active.is_(True),
            )
            .order_by(PucOfferingStudent.student_id, PucOfferingStudent.subject_id)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def count_active_in_offering(
        self,
        offering_id: int,
        school_id: int,
    ) -> int:
        """Count of currently active students in an offering (capacity check)."""
        return await self.count(
            school_id=school_id,
            filters={"offering_id": offering_id, "is_active": True},
        )


__all__ = ["PucOfferingStudentRepository"]
