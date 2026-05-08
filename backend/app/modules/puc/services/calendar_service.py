"""PUC Calendar Service — manage school calendar events (holidays, special days).

Calendar events control session generation:
  - 'holiday' events cause session generation to skip that date entirely.
  - 'partial' and 'special' events are informational and do not block sessions.

Transaction ownership: this service calls session.commit() on every mutation.
"""

from __future__ import annotations

import datetime as dt
import logging
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import DuplicateResourceError, InvalidDataError, ResourceNotFoundError
from app.modules.puc.repositories.calendar_repository import PucCalendarRepository
from app.modules.puc.schemas.calendar import (
    CalendarEventCreate,
    CalendarEventResponse,
    CalendarEventUpdate,
)

logger = logging.getLogger(__name__)


class PucCalendarService:
    """Create, read, update, and delete PUC calendar events.

    Multi-tenant: all operations are scoped to school_id extracted from JWT.
    """

    __slots__ = ("session", "calendar_repo")

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.calendar_repo = PucCalendarRepository(session)

    # ------------------------------------------------------------------
    # Create
    # ------------------------------------------------------------------

    async def create_event(
        self,
        school_id: int,
        payload: CalendarEventCreate,
        actor_id: UUID,
    ) -> CalendarEventResponse:
        """Create a calendar event. Raises DuplicateResourceError if an event
        of the same type already exists for this school on that date."""
        logger.info(
            "PUC::CalendarService::create_event school_id=%d date=%s type=%s actor=%s",
            school_id,
            payload.event_date,
            payload.event_type,
            actor_id,
        )
        data: dict[str, Any] = {
            "school_id": school_id,
            **payload.model_dump(),
        }
        try:
            record = await self.calendar_repo.create(data)
            await self.session.commit()
        except DuplicateResourceError:
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            logger.exception(
                "PUC::CalendarService::create_event failed school_id=%d", school_id,
            )
            raise

        return CalendarEventResponse.model_validate(record)

    # ------------------------------------------------------------------
    # Read
    # ------------------------------------------------------------------

    async def get_event(
        self,
        school_id: int,
        event_id: int,
    ) -> CalendarEventResponse:
        """Fetch a single calendar event by ID."""
        record = await self.calendar_repo.get_by_id(event_id, school_id)
        if record is None:
            raise ResourceNotFoundError(resource_type="PucCalendarEvent")
        return CalendarEventResponse.model_validate(record)

    async def list_events(
        self,
        school_id: int,
        academic_year_id: int,
        start_date: dt.date | None = None,
        end_date: dt.date | None = None,
        event_type: str | None = None,
        limit: int = 200,
        offset: int = 0,
    ) -> list[CalendarEventResponse]:
        """List calendar events for a school/year with optional filters."""
        if start_date is not None and end_date is not None:
            records = await self.calendar_repo.get_events_for_date_range(
                school_id=school_id,
                academic_year_id=academic_year_id,
                start_date=start_date,
                end_date=end_date,
                event_type=event_type,
            )
            return [
                CalendarEventResponse.model_validate(r)
                for r in records[offset : offset + limit]
            ]

        filters: dict[str, Any] = {"academic_year_id": academic_year_id}
        if event_type is not None:
            filters["event_type"] = event_type

        records = await self.calendar_repo.list(
            school_id,
            filters=filters,
            limit=limit,
            offset=offset,
        )
        return [CalendarEventResponse.model_validate(r) for r in records]

    async def get_holidays_in_range(
        self,
        school_id: int,
        start_date: dt.date,
        end_date: dt.date,
    ) -> set[dt.date]:
        """Return the set of holiday dates in the range."""
        return await self.calendar_repo.get_holidays_in_range(
            school_id, start_date, end_date,
        )

    # ------------------------------------------------------------------
    # Update
    # ------------------------------------------------------------------

    async def update_event(
        self,
        school_id: int,
        event_id: int,
        payload: CalendarEventUpdate,
        actor_id: UUID,
    ) -> CalendarEventResponse:
        """Update a calendar event."""
        existing = await self.calendar_repo.get_by_id(event_id, school_id)
        if existing is None:
            raise ResourceNotFoundError(resource_type="PucCalendarEvent")

        updates = payload.model_dump(exclude_unset=True)
        if not updates:
            return CalendarEventResponse.model_validate(existing)

        try:
            updated = await self.calendar_repo.update(event_id, school_id, updates)
            await self.session.commit()
        except DuplicateResourceError:
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            logger.exception(
                "PUC::CalendarService::update_event failed school_id=%d event_id=%d",
                school_id,
                event_id,
            )
            raise

        return CalendarEventResponse.model_validate(updated)

    # ------------------------------------------------------------------
    # Delete
    # ------------------------------------------------------------------

    async def delete_event(
        self,
        school_id: int,
        event_id: int,
        actor_id: UUID,
    ) -> bool:
        """Delete a calendar event. Idempotent — returns True if already gone."""
        existing = await self.calendar_repo.get_by_id(event_id, school_id)
        if existing is None:
            return True

        try:
            await self.calendar_repo.delete(event_id, school_id)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            logger.exception(
                "PUC::CalendarService::delete_event failed school_id=%d event_id=%d",
                school_id,
                event_id,
            )
            raise

        return True


__all__ = ["PucCalendarService"]
