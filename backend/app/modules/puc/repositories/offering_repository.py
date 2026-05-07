from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.modules.puc.models.offering_student import PucOfferingStudent
from app.modules.puc.models.subject_offering import PucSubjectOffering
from app.modules.puc.repositories.puc_scoped_repository import PucScopedRepository


class PucOfferingRepository(PucScopedRepository[PucSubjectOffering]):
    model = PucSubjectOffering
    pk_field = "id"
    default_order_field = "created_at"
    default_order_desc = True

    async def get_offerings_by_subject(
        self,
        subject_id: int,
        academic_year_id: int,
        school_id: int,
    ) -> list[PucSubjectOffering]:
        stmt = (
            select(PucSubjectOffering)
            .where(
                PucSubjectOffering.subject_id == subject_id,
                PucSubjectOffering.academic_year_id == academic_year_id,
                PucSubjectOffering.school_id == school_id,
                PucSubjectOffering.is_active.is_(True),
            )
            .options(
                selectinload(PucSubjectOffering.teacher),
                selectinload(PucSubjectOffering.subject),
            )
            .order_by(PucSubjectOffering.id)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_students_in_offering(
        self,
        offering_id: int,
        school_id: int,
    ) -> list[PucOfferingStudent]:
        stmt = (
            select(PucOfferingStudent)
            .where(
                PucOfferingStudent.offering_id == offering_id,
                PucOfferingStudent.school_id == school_id,
                PucOfferingStudent.is_active.is_(True),
            )
            .options(selectinload(PucOfferingStudent.student))
            .order_by(PucOfferingStudent.student_id)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_students_for_offerings(
        self,
        offering_ids: list[int],
        school_id: int,
    ) -> dict[int, list[PucOfferingStudent]]:
        """Return active roster members for a batch of offerings in ONE query.

        Eliminates the N+1 pattern in ``list_offerings`` where each offering
        triggered a separate ``get_students_in_offering`` call.

        Returns a dict keyed by offering_id.  Missing keys mean zero students.
        """
        if not offering_ids:
            return {}

        stmt = (
            select(PucOfferingStudent)
            .where(
                PucOfferingStudent.offering_id.in_(offering_ids),
                PucOfferingStudent.school_id == school_id,
                PucOfferingStudent.is_active.is_(True),
            )
            .options(selectinload(PucOfferingStudent.student))
            .order_by(PucOfferingStudent.offering_id, PucOfferingStudent.student_id)
        )
        result = await self.session.execute(stmt)
        rows = result.scalars().all()

        grouped: dict[int, list[PucOfferingStudent]] = {}
        for row in rows:
            grouped.setdefault(row.offering_id, []).append(row)
        return grouped

    async def get_teacher_offerings(
        self,
        teacher_id: int,
        academic_year_id: int,
        school_id: int,
    ) -> list[PucSubjectOffering]:
        stmt = (
            select(PucSubjectOffering)
            .where(
                PucSubjectOffering.teacher_id == teacher_id,
                PucSubjectOffering.academic_year_id == academic_year_id,
                PucSubjectOffering.school_id == school_id,
                PucSubjectOffering.is_active.is_(True),
            )
            .options(
                selectinload(PucSubjectOffering.subject),
            )
            .order_by(PucSubjectOffering.subject_id, PucSubjectOffering.id)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
