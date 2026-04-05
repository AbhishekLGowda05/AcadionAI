"""
Finance Module — Ad-Hoc Charge Router (Gap 7)
==============================================
Endpoints:
    POST   /students/{student_id}/adhoc-charges        — create charge (admin)
    GET    /students/{student_id}/adhoc-charges        — list for student
    GET    /students/{student_id}/adhoc-charges/{id}   — get single charge
    DELETE /students/{student_id}/adhoc-charges/{id}   — soft-delete (if unbilled)
"""

from __future__ import annotations

from typing import Annotated, TypeAlias

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ResourceNotFoundError
from app.db.session import get_db
from app.dependencies.auth import get_current_user, require_role
from app.dependencies.module_guard import require_module
from app.dependencies.pagination import get_pagination_params
from app.modules.finance.schemas.adhoc_charge import (
    AdhocChargeCreate,
    AdhocChargeResponse,
)
from app.modules.finance.schemas.base import PaginatedResponse
from app.modules.finance.services.adhoc_charge_service import AdhocChargeService

router = APIRouter(tags=["Finance — Ad-Hoc Charges"])

DB: TypeAlias = Annotated[AsyncSession, Depends(get_db)]
CurrentUser: TypeAlias = Annotated[dict, Depends(get_current_user)]

_module = Depends(require_module("finance"))
_accountant = Depends(require_role(["school_admin", "accountant"]))
_admin = Depends(require_role(["school_admin"]))


def _svc(db: DB) -> AdhocChargeService:
    return AdhocChargeService(db)


def _sid(cu: CurrentUser) -> int:
    return cu["school_id"]


@router.post(
    "/students/{student_id}/adhoc-charges",
    response_model=AdhocChargeResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[_module, _admin],
    summary="Add a one-off ad-hoc charge to a student (library fine, lab damage, etc.)",
)
async def create_adhoc_charge(
    student_id: int,
    body: AdhocChargeCreate,
    current_user: CurrentUser,
    svc: Annotated[AdhocChargeService, Depends(_svc)],
) -> AdhocChargeResponse:
    try:
        charge = await svc.create(
            school_id=_sid(current_user),
            student_id=student_id,
            academic_year_id=body.academic_year_id,
            description=body.description,
            amount=body.amount,
            charge_type=body.charge_type,
            created_by=str(current_user["user_id"]),
            fee_term_id=body.fee_term_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    return AdhocChargeResponse.model_validate(charge)


@router.get(
    "/students/{student_id}/adhoc-charges",
    response_model=PaginatedResponse[AdhocChargeResponse],
    dependencies=[_module, _accountant],
    summary="List all ad-hoc charges for a student",
)
async def list_adhoc_charges(
    student_id: int,
    current_user: CurrentUser,
    svc: Annotated[AdhocChargeService, Depends(_svc)],
    academic_year_id: int = Query(...),
    include_billed: bool = Query(True),
    pagination: dict = Depends(get_pagination_params),
) -> PaginatedResponse[AdhocChargeResponse]:
    items, total = await svc.list_for_student(
        school_id=_sid(current_user),
        student_id=student_id,
        academic_year_id=academic_year_id,
        include_billed=include_billed,
        offset=pagination["offset"],
        limit=pagination["limit"],
    )
    return PaginatedResponse(
        total=total,
        limit=pagination["limit"],
        offset=pagination["offset"],
        items=[AdhocChargeResponse.model_validate(c) for c in items],
    )


@router.get(
    "/students/{student_id}/adhoc-charges/{charge_id}",
    response_model=AdhocChargeResponse,
    dependencies=[_module, _accountant],
    summary="Get a single ad-hoc charge",
)
async def get_adhoc_charge(
    student_id: int,
    charge_id: int,
    current_user: CurrentUser,
    svc: Annotated[AdhocChargeService, Depends(_svc)],
) -> AdhocChargeResponse:
    try:
        charge = await svc.get(charge_id, _sid(current_user))
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return AdhocChargeResponse.model_validate(charge)


@router.delete(
    "/students/{student_id}/adhoc-charges/{charge_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    dependencies=[_module, _admin],
    summary="Soft-delete an ad-hoc charge (only if not yet billed)",
)
async def deactivate_adhoc_charge(
    student_id: int,
    charge_id: int,
    current_user: CurrentUser,
    svc: Annotated[AdhocChargeService, Depends(_svc)],
) -> None:
    try:
        await svc.deactivate(charge_id, _sid(current_user))
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
