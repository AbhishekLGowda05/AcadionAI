"""
Finance Module — Transport Zone Router (FIXED)
===============================================
Fixes applied:
  - StopZoneAssignRequest → AssignStopToZoneRequest
    (AssignStopToZoneRequest only has zone_id: int | None — no academic_year_id or reason)
  - StudentZoneLogResponse → StudentTransportFeeZoneLogResponse
  - Service call for assign_stop_to_zone adjusted: academic_year_id and reason
    now come from Query params (not request body) since they aren't in the schema
"""

from __future__ import annotations

from typing import Annotated, TypeAlias

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import DuplicateResourceError, ResourceNotFoundError
from app.dependencies.pagination import get_pagination_params
from app.db.session import get_db
from app.dependencies.auth import get_current_user, require_role
from app.dependencies.module_guard import require_module
from app.modules.finance.schemas.base import PaginatedResponse
from app.modules.finance.schemas.transport_zone import (
    AssignStopToZoneRequest,                    # FIX: was StopZoneAssignRequest
    StudentTransportFeeZoneLogResponse,          # FIX: was StudentZoneLogResponse
    TransportFeeZoneCreate,
    TransportFeeZoneResponse,
    TransportFeeZoneUpdate,
)
from app.modules.finance.services.transport_zone_service import TransportZoneService

router = APIRouter(tags=["Finance — Transport Zones"])

DB: TypeAlias = Annotated[AsyncSession, Depends(get_db)]
CurrentUser: TypeAlias = Annotated[dict, Depends(get_current_user)]
_module = Depends(require_module("finance"))
_admin_or_accountant = Depends(require_role(["school_admin", "accountant"]))
_admin = Depends(require_role(["school_admin"]))


def _svc(db: DB) -> TransportZoneService:
    return TransportZoneService(db)


def _sid(cu: CurrentUser) -> int:
    return cu["school_id"]


# ===========================================================================
# Zone CRUD
# ===========================================================================

@router.get(
    "/transport-zones",
    response_model=PaginatedResponse[TransportFeeZoneResponse],
    dependencies=[_module, _admin_or_accountant],
    summary="List transport fee zones",
)
async def list_transport_zones(
    current_user: CurrentUser,
    svc: Annotated[TransportZoneService, Depends(_svc)],
    pagination: Annotated[dict, Depends(get_pagination_params)],
    academic_year_id: int | None = Query(None),
    is_active: bool | None = Query(True),
) -> PaginatedResponse[TransportFeeZoneResponse]:
    items, total = await svc.list_zones(
        _sid(current_user),
        academic_year_id=academic_year_id,
        is_active=is_active,
        offset=pagination["offset"],
        limit=pagination["limit"],
    )
    return PaginatedResponse(
        total=total, limit=pagination["limit"], offset=pagination["offset"],
        items=[TransportFeeZoneResponse.model_validate(i) for i in items],
    )


@router.post(
    "/transport-zones",
    response_model=TransportFeeZoneResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[_module, _admin],
    summary="Create a transport fee zone",
)
async def create_transport_zone(
    body: TransportFeeZoneCreate,
    current_user: CurrentUser,
    svc: Annotated[TransportZoneService, Depends(_svc)],
) -> TransportFeeZoneResponse:
    try:
        zone = await svc.create_zone(_sid(current_user), body.model_dump())
    except DuplicateResourceError as e:
        raise HTTPException(status_code=409, detail=str(e))
    return TransportFeeZoneResponse.model_validate(zone)


@router.get(
    "/transport-zones/{zone_id}",
    response_model=TransportFeeZoneResponse,
    dependencies=[_module, _admin_or_accountant],
    summary="Get a transport zone",
)
async def get_transport_zone(
    zone_id: int,
    current_user: CurrentUser,
    svc: Annotated[TransportZoneService, Depends(_svc)],
) -> TransportFeeZoneResponse:
    try:
        zone = await svc.get_zone(zone_id, _sid(current_user))
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return TransportFeeZoneResponse.model_validate(zone)


@router.patch(
    "/transport-zones/{zone_id}",
    response_model=TransportFeeZoneResponse,
    dependencies=[_module, _admin],
    summary="Update a transport zone",
)
async def update_transport_zone(
    zone_id: int,
    body: TransportFeeZoneUpdate,
    current_user: CurrentUser,
    svc: Annotated[TransportZoneService, Depends(_svc)],
) -> TransportFeeZoneResponse:
    try:
        zone = await svc.update_zone(zone_id, _sid(current_user), body.model_dump(exclude_unset=True))
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return TransportFeeZoneResponse.model_validate(zone)


@router.delete(
    "/transport-zones/{zone_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    dependencies=[_module, _admin],
    summary="Deactivate a transport zone",
)
async def deactivate_transport_zone(
    zone_id: int,
    current_user: CurrentUser,
    svc: Annotated[TransportZoneService, Depends(_svc)],
) -> None:
    try:
        await svc.deactivate_zone(zone_id, _sid(current_user))
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


# ===========================================================================
# Stop → Zone Assignment
# AssignStopToZoneRequest only carries zone_id: int | None
# academic_year_id and reason come from Query params
# ===========================================================================

@router.post(
    "/transport-stops/{stop_id}/zone",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    dependencies=[_module, _admin],
    summary="Assign a transport stop to a fee zone (mid-year audit-logged)",
)
async def assign_stop_to_zone(
    stop_id: int,
    body: AssignStopToZoneRequest,          # FIX: correct name
    current_user: CurrentUser,
    svc: Annotated[TransportZoneService, Depends(_svc)],
    academic_year_id: int = Query(..., description="Academic year for the zone log"),
    reason: str | None = Query(None, description="Reason for mid-year reassignment"),
) -> None:
    """
    AssignStopToZoneRequest only has zone_id (the schema has no reason/year fields).
    academic_year_id and reason are passed as query params so the audit log is complete.
    zone_id=None removes the zone assignment from the stop.
    """
    school_id = _sid(current_user)
    user_id = str(current_user["user_id"])

    if body.zone_id is None:
        # Removing zone from stop — call deassign path
        try:
            await svc.remove_stop_from_zone(
                stop_id=stop_id,
                school_id=school_id,
                academic_year_id=academic_year_id,
                changed_by_user_id=user_id,
                reason=reason,
            )
        except ResourceNotFoundError as e:
            raise HTTPException(status_code=404, detail=str(e))
    else:
        try:
            await svc.assign_stop_to_zone(
                stop_id=stop_id,
                zone_id=body.zone_id,
                school_id=school_id,
                changed_by_user_id=user_id,
                academic_year_id=academic_year_id,
                reason=reason,
            )
        except ResourceNotFoundError as e:
            raise HTTPException(status_code=404, detail=str(e))


# ===========================================================================
# Zone Change History
# ===========================================================================

@router.get(
    "/students/{student_id}/transport-zone-history",
    response_model=list[StudentTransportFeeZoneLogResponse],   # FIX: correct name
    dependencies=[_module, _admin_or_accountant],
    summary="Get transport zone change history for a student",
)
async def get_student_zone_history(
    student_id: int,
    current_user: CurrentUser,
    svc: Annotated[TransportZoneService, Depends(_svc)],
    academic_year_id: int | None = Query(None),
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
) -> list[StudentTransportFeeZoneLogResponse]:
    logs = await svc.get_zone_history_for_student(
        student_id,
        _sid(current_user),
        academic_year_id=academic_year_id,
        offset=offset,
        limit=limit,
    )
    return [StudentTransportFeeZoneLogResponse.model_validate(log) for log in logs]