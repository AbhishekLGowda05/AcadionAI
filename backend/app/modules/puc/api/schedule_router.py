"""PUC Schedule Router — Phase 10.

Weekly schedule CRUD and session generation endpoints.
All business logic delegated to PucScheduleService and PucSessionGenerationService.
"""

from __future__ import annotations

import datetime as dt
from typing import Annotated, TypeAlias
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import InvalidDataError, ResourceNotFoundError
from app.dependencies import get_current_user, get_db, require_module, require_role
from app.modules.puc.schemas.calendar import BulkCancelResponse
from app.modules.puc.schemas.schedule import (
    ScheduleCreate,
    ScheduleResponse,
    ScheduleUpdate,
)
from app.modules.puc.services.schedule_service import (
    GenerationResult,
    PucScheduleService,
    PucSessionGenerationService,
)

router = APIRouter(prefix="/schedule", tags=["PUC — Schedule"])

DB: TypeAlias = Annotated[AsyncSession, Depends(get_db)]
CurrentUser: TypeAlias = Annotated[dict, Depends(get_current_user)]
_module = Depends(require_module("puc"))
_admin_or_principal = Depends(require_role("admin", "principal"))


def _schedule_svc(db: DB) -> PucScheduleService:
    return PucScheduleService(db)


def _session_svc(db: DB) -> PucSessionGenerationService:
    return PucSessionGenerationService(db)


def _sid(cu: CurrentUser) -> int:
    return cu["school_id"]


def _actor(cu: CurrentUser) -> UUID:
    return UUID(str(cu["user_id"]))


# ---------------------------------------------------------------------------
# Request schema for session generation
# ---------------------------------------------------------------------------

class GenerateSessionsRequest(BaseModel):
    academic_year_id: int
    start_date: dt.date
    end_date: dt.date
    offering_id: int | None = None


# ---------------------------------------------------------------------------
# POST /puc/schedule
# ---------------------------------------------------------------------------

@router.post(
    "",
    response_model=ScheduleResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[_module],
    summary="Create a weekly schedule slot",
)
async def create_schedule(
    body: ScheduleCreate,
    current_user: CurrentUser,
    svc: Annotated[PucScheduleService, Depends(_schedule_svc)],
) -> ScheduleResponse:
    try:
        return await svc.create_schedule(
            school_id=_sid(current_user),
            payload=body,
            actor_id=_actor(current_user),
        )
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message) from e
    except InvalidDataError as e:
        raise HTTPException(status_code=422, detail=e.message) from e


# ---------------------------------------------------------------------------
# GET /puc/schedule
# ---------------------------------------------------------------------------

@router.get(
    "",
    response_model=list[ScheduleResponse],
    dependencies=[_module],
    summary="List weekly schedule slots",
)
async def list_schedules(
    current_user: CurrentUser,
    svc: Annotated[PucScheduleService, Depends(_schedule_svc)],
    academic_year_id: int = Query(...),
    offering_id: int | None = Query(None),
    day_of_week: int | None = Query(None, ge=0, le=6),
    limit: int = Query(200, ge=1, le=500),
    offset: int = Query(0, ge=0),
) -> list[ScheduleResponse]:
    return await svc.list_schedules(
        school_id=_sid(current_user),
        academic_year_id=academic_year_id,
        offering_id=offering_id,
        day_of_week=day_of_week,
        limit=limit,
        offset=offset,
    )


# ---------------------------------------------------------------------------
# PATCH /puc/schedule/{schedule_id}
# ---------------------------------------------------------------------------

@router.patch(
    "/{schedule_id}",
    response_model=ScheduleResponse,
    dependencies=[_module],
    summary="Update a weekly schedule slot",
)
async def update_schedule(
    schedule_id: int,
    body: ScheduleUpdate,
    current_user: CurrentUser,
    svc: Annotated[PucScheduleService, Depends(_schedule_svc)],
) -> ScheduleResponse:
    try:
        return await svc.update_schedule(
            school_id=_sid(current_user),
            schedule_id=schedule_id,
            payload=body,
            actor_id=_actor(current_user),
        )
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message) from e
    except InvalidDataError as e:
        raise HTTPException(status_code=422, detail=e.message) from e


# ---------------------------------------------------------------------------
# DELETE /puc/schedule/{schedule_id}
# ---------------------------------------------------------------------------

@router.delete(
    "/{schedule_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[_module],
    summary="Delete a weekly schedule slot",
)
async def delete_schedule(
    schedule_id: int,
    current_user: CurrentUser,
    svc: Annotated[PucScheduleService, Depends(_schedule_svc)],
) -> None:
    try:
        await svc.delete_schedule(
            school_id=_sid(current_user),
            schedule_id=schedule_id,
            actor_id=_actor(current_user),
        )
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message) from e
    except InvalidDataError as e:
        raise HTTPException(status_code=422, detail=e.message) from e


# ---------------------------------------------------------------------------
# POST /puc/schedule/generate-sessions
# ---------------------------------------------------------------------------

@router.post(
    "/generate-sessions",
    response_model=dict,
    dependencies=[_module],
    summary="Generate instructional sessions from weekly schedule",
)
async def generate_sessions(
    body: GenerateSessionsRequest,
    current_user: CurrentUser,
    svc: Annotated[PucSessionGenerationService, Depends(_session_svc)],
) -> dict:
    try:
        result: GenerationResult = await svc.generate_sessions(
            school_id=_sid(current_user),
            academic_year_id=body.academic_year_id,
            start_date=body.start_date,
            end_date=body.end_date,
            offering_id=body.offering_id,
            actor_id=_actor(current_user),
        )
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message) from e
    except InvalidDataError as e:
        raise HTTPException(status_code=422, detail=e.message) from e

    return {
        "created_count": result.created_count,
        "skipped_count": result.skipped_count,
        "errors": result.errors,
    }


# ---------------------------------------------------------------------------
# POST /puc/schedule/bulk-cancel-sessions
# ---------------------------------------------------------------------------

class BulkCancelRequest(BaseModel):
    target_date: dt.date


@router.post(
    "/bulk-cancel-sessions",
    response_model=BulkCancelResponse,
    dependencies=[_module, _admin_or_principal],
    summary="Bulk cancel all sessions on a date (admin/principal only)",
    description=(
        "Sets is_cancelled=True for every non-cancelled session on the given date. "
        "Existing attendance records are retained for audit. "
        "Returns the number of sessions cancelled."
    ),
)
async def bulk_cancel_sessions(
    body: BulkCancelRequest,
    current_user: CurrentUser,
    svc: Annotated[PucSessionGenerationService, Depends(_session_svc)],
) -> BulkCancelResponse:
    try:
        cancelled_count = await svc.cancel_sessions_by_date(
            school_id=_sid(current_user),
            target_date=body.target_date,
            actor_id=_actor(current_user),
        )
    except InvalidDataError as e:
        raise HTTPException(status_code=422, detail=e.message) from e

    return BulkCancelResponse(cancelled_count=cancelled_count, date=body.target_date)
