"""Repository for PUC weekly schedule slots."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.modules.puc.models.schedule import PucSchedule
from app.modules.puc.models.subject_offering import PucSubjectOffering
from app.modules.puc.repositories.puc_scoped_repository import PucScopedRepository


class PucScheduleRepository(PucScopedRepository[PucSchedule]):
    model = PucSchedule
    pk_field = "id"
    default_order_field = "day_of_week"
    default_order_desc = False

    async def get_schedules_for_conflict_check(
        self,
        school_id: int,
        academic_year_id: int,
        day_of_week: int,
        period_number: int,
        exclude_id: int | None = None,
    ) -> list[PucSchedule]:
        """Return all active schedules at a given day+period for conflict detection.

        Each returned record has its ``offering`` relationship eagerly loaded so
        the service can read ``offering.teacher_id`` and ``offering.room_number``
        without triggering additional queries.

        Args:
            school_id: Tenant identifier.
            academic_year_id: Academic year scope.
            day_of_week: 0 (Monday) – 6 (Sunday).
            period_number: Period slot number.
            exclude_id: Schedule ID to exclude (used when updating an existing
                schedule — exclude self from the conflict check).
        """
        stmt = (
            select(PucSchedule)
            .join(PucSubjectOffering, PucSchedule.offering_id == PucSubjectOffering.id)
            .where(
                PucSchedule.school_id == school_id,
                PucSchedule.academic_year_id == academic_year_id,
                PucSchedule.day_of_week == day_of_week,
                PucSchedule.period_number == period_number,
                PucSchedule.is_active.is_(True),
            )
            .options(selectinload(PucSchedule.offering))
        )
        if exclude_id is not None:
            stmt = stmt.where(PucSchedule.id != exclude_id)

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_active_by_offering(
        self,
        offering_id: int,
        school_id: int,
    ) -> list[PucSchedule]:
        """Return all active schedule slots for a specific offering."""
        stmt = (
            select(PucSchedule)
            .where(
                PucSchedule.offering_id == offering_id,
                PucSchedule.school_id == school_id,
                PucSchedule.is_active.is_(True),
            )
            .order_by(PucSchedule.day_of_week, PucSchedule.period_number)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())


__all__ = ["PucScheduleRepository"]
