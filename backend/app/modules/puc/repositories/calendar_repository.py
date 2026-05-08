"""Repository for PUC calendar events."""

from __future__ import annotations

import datetime as dt
from typing import Any

from sqlalchemy import select

from app.modules.puc.models.calendar_event import PucCalendarEvent
from app.modules.puc.repositories.puc_scoped_repository import PucScopedRepository


class PucCalendarRepository(PucScopedRepository[PucCalendarEvent]):
    model = PucCalendarEvent
    pk_field = "event_id"
    default_order_field = "event_date"
    default_order_desc = False

    async def create(self, data: dict[str, Any]) -> PucCalendarEvent:
        return await super().create(
            data,
            resource_type="PucCalendarEvent",
            conflicting_field="school_id+event_date+event_type",
        )

    async def get_events_for_date_range(
        self,
        school_id: int,
        academic_year_id: int,
        start_date: dt.date,
        end_date: dt.date,
        event_type: str | None = None,
    ) -> list[PucCalendarEvent]:
        """Return active calendar events within a date range.

        Optionally filter by event_type (e.g. 'holiday', 'partial', 'special').
        """
        stmt = (
            select(PucCalendarEvent)
            .where(
                PucCalendarEvent.school_id == school_id,
                PucCalendarEvent.academic_year_id == academic_year_id,
                PucCalendarEvent.event_date >= start_date,
                PucCalendarEvent.event_date <= end_date,
                PucCalendarEvent.is_active.is_(True),
            )
        )
        if event_type is not None:
            stmt = stmt.where(PucCalendarEvent.event_type == event_type)
        stmt = stmt.order_by(PucCalendarEvent.event_date)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_holidays_in_range(
        self,
        school_id: int,
        start_date: dt.date,
        end_date: dt.date,
    ) -> set[dt.date]:
        """Return a set of holiday dates within the given range.

        Only includes dates where event_type='holiday' and is_active=True.
        Used by session generation to skip full-day holidays.
        """
        stmt = (
            select(PucCalendarEvent.event_date)
            .where(
                PucCalendarEvent.school_id == school_id,
                PucCalendarEvent.event_date >= start_date,
                PucCalendarEvent.event_date <= end_date,
                PucCalendarEvent.event_type == "holiday",
                PucCalendarEvent.is_active.is_(True),
            )
        )
        result = await self.session.execute(stmt)
        return {row[0] for row in result}

    async def get_event_by_date_and_type(
        self,
        school_id: int,
        event_date: dt.date,
        event_type: str,
    ) -> PucCalendarEvent | None:
        """Lookup a specific event by school, date, and type."""
        stmt = (
            select(PucCalendarEvent)
            .where(
                PucCalendarEvent.school_id == school_id,
                PucCalendarEvent.event_date == event_date,
                PucCalendarEvent.event_type == event_type,
            )
            .limit(1)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()


__all__ = ["PucCalendarRepository"]
