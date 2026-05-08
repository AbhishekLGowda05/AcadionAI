"""PUC Calendar Router — Phase 1.

CRUD endpoints for school calendar events (holidays, partial days, special days).
Calendar events are used by session generation to skip full-day holidays.

Access rules:
  - Mutations (POST, PATCH, DELETE): admin or principal only
  - Reads (GET): any authenticated PUC user
"""

from __future__ import annotations

import datetime as dt
from typing import Annotated, TypeAlias
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import DuplicateResourceError, InvalidDataError, ResourceNotFoundError
from app.dependencies import get_current_user, get_db, require_module, require_role
from app.modules.puc.schemas.calendar import (
    CalendarEventCreate,
    CalendarEventResponse,
    CalendarEventUpdate,
)
from app.modules.puc.services.calendar_service import PucCalendarService

router = APIRouter(prefix="/calendar", tags=["PUC — Calendar"])

DB: TypeAlias = Annotated[AsyncSession, Depends(get_db)]
CurrentUser: TypeAlias = Annotated[dict, Depends(get_current_user)]
_module = Depends(require_module("puc"))
_admin_or_principal = Depends(require_role("admin", "principal"))


def _svc(db: DB) -> PucCalendarService:
    return PucCalendarService(db)


def _sid(cu: CurrentUser) -> int:
    return cu["school_id"]


def _actor(cu: CurrentUser) -> UUID:
    return UUID(str(cu["user_id"]))


# ---------------------------------------------------------------------------
# POST /puc/calendar
# ---------------------------------------------------------------------------

@router.post(
    "",
    response_model=CalendarEventResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[_module, _admin_or_principal],
    summary="Create a calendar event (admin/principal only)",
)
async def create_calendar_event(
    body: CalendarEventCreate,
    current_user: CurrentUser,
    svc: Annotated[PucCalendarService, Depends(_svc)],
) -> CalendarEventResponse:
    try:
        return await svc.create_event(
            school_id=_sid(current_user),
            payload=body,
            actor_id=_actor(current_user),
        )
    except DuplicateResourceError as e:
        raise HTTPException(status_code=409, detail=e.message) from e
    except InvalidDataError as e:
        raise HTTPException(status_code=422, detail=e.message) from e


# ---------------------------------------------------------------------------
# GET /puc/calendar
# ---------------------------------------------------------------------------

@router.get(
    "",
    response_model=list[CalendarEventResponse],
    dependencies=[_module],
    summary="List calendar events",
)
async def list_calendar_events(
    current_user: CurrentUser,
    svc: Annotated[PucCalendarService, Depends(_svc)],
    academic_year_id: int = Query(...),
    start_date: dt.date | None = Query(None),
    end_date: dt.date | None = Query(None),
    event_type: str | None = Query(None, pattern="^(holiday|partial|special)$"),
    limit: int = Query(200, ge=1, le=500),
    offset: int = Query(0, ge=0),
) -> list[CalendarEventResponse]:
    return await svc.list_events(
        school_id=_sid(current_user),
        academic_year_id=academic_year_id,
        start_date=start_date,
        end_date=end_date,
        event_type=event_type,
        limit=limit,
        offset=offset,
    )


# ---------------------------------------------------------------------------
# GET /puc/calendar/{event_id}
# ---------------------------------------------------------------------------

@router.get(
    "/{event_id}",
    response_model=CalendarEventResponse,
    dependencies=[_module],
    summary="Get a single calendar event",
)
async def get_calendar_event(
    event_id: int,
    current_user: CurrentUser,
    svc: Annotated[PucCalendarService, Depends(_svc)],
) -> CalendarEventResponse:
    try:
        return await svc.get_event(
            school_id=_sid(current_user),
            event_id=event_id,
        )
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message) from e


# ---------------------------------------------------------------------------
# PATCH /puc/calendar/{event_id}
# ---------------------------------------------------------------------------

@router.patch(
    "/{event_id}",
    response_model=CalendarEventResponse,
    dependencies=[_module, _admin_or_principal],
    summary="Update a calendar event (admin/principal only)",
)
async def update_calendar_event(
    event_id: int,
    body: CalendarEventUpdate,
    current_user: CurrentUser,
    svc: Annotated[PucCalendarService, Depends(_svc)],
) -> CalendarEventResponse:
    try:
        return await svc.update_event(
            school_id=_sid(current_user),
            event_id=event_id,
            payload=body,
            actor_id=_actor(current_user),
        )
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message) from e
    except DuplicateResourceError as e:
        raise HTTPException(status_code=409, detail=e.message) from e
    except InvalidDataError as e:
        raise HTTPException(status_code=422, detail=e.message) from e


# ---------------------------------------------------------------------------
# DELETE /puc/calendar/{event_id}
# ---------------------------------------------------------------------------

@router.delete(
    "/{event_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[_module, _admin_or_principal],
    summary="Delete a calendar event (admin/principal only)",
)
async def delete_calendar_event(
    event_id: int,
    current_user: CurrentUser,
    svc: Annotated[PucCalendarService, Depends(_svc)],
) -> None:
    try:
        await svc.delete_event(
            school_id=_sid(current_user),
            event_id=event_id,
            actor_id=_actor(current_user),
        )
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message) from e
