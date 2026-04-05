"""
Finance Module — Discount Router (FIXED)
==========================================
Fixes applied:
  - StudentFeeDiscountUpdate doesn't exist in schemas.
    StudentFeeDiscountCreate is also used for the update path
    (only valid update fields: reason, valid_from, valid_to).
    Using an inline UpdateSchema defined here instead.
"""

from __future__ import annotations

from typing import Annotated, TypeAlias

import datetime as dt
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import DuplicateResourceError, ResourceNotFoundError
from app.dependencies.pagination import get_pagination_params
from app.db.session import get_db
from app.dependencies.auth import get_current_user, require_role
from app.dependencies.module_guard import require_module
from app.modules.finance.schemas.base import PaginatedResponse
from app.modules.finance.schemas.discount import (
    DiscountCreate,
    DiscountResponse,
    DiscountUpdate,
    StudentFeeDiscountCreate,
    StudentFeeDiscountResponse,
    StudentFeeOverrideCreate,
    StudentFeeOverrideResponse,
    StudentFeeOverrideUpdate,
)
from app.modules.finance.services.discount_service import DiscountService

router = APIRouter(tags=["Finance — Discounts & Overrides"])

DB: TypeAlias = Annotated[AsyncSession, Depends(get_db)]
CurrentUser: TypeAlias = Annotated[dict, Depends(get_current_user)]
_module = Depends(require_module("finance"))
_admin_or_accountant = Depends(require_role(["school_admin", "accountant"]))
_admin = Depends(require_role(["school_admin"]))


# Router-local — StudentFeeDiscountUpdate doesn't exist in schemas file
class StudentFeeDiscountUpdateRequest(BaseModel):
    """PATCH body for student discount assignments. Only mutable fields."""
    reason: str | None = None
    valid_from: dt.date | None = None
    valid_to: dt.date | None = None
    is_active: bool | None = None


def _svc(db: DB) -> DiscountService:
    return DiscountService(db)


def _sid(cu: CurrentUser) -> int:
    return cu["school_id"]


# ===========================================================================
# Discount Definitions
# ===========================================================================

@router.get(
    "/discounts",
    response_model=PaginatedResponse[DiscountResponse],
    dependencies=[_module, _admin_or_accountant],
    summary="List discount definitions",
)
async def list_discounts(
    current_user: CurrentUser,
    svc: Annotated[DiscountService, Depends(_svc)],
    pagination: Annotated[dict, Depends(get_pagination_params)],
    is_active: bool | None = Query(None),
    scope: str | None = Query(None),
    component_id: int | None = Query(None),
) -> PaginatedResponse[DiscountResponse]:
    items, total = await svc.list_discounts(
        _sid(current_user), is_active=is_active, scope=scope,
        component_id=component_id,
        offset=pagination["offset"], limit=pagination["limit"],
    )
    return PaginatedResponse(
        total=total, limit=pagination["limit"], offset=pagination["offset"],
        items=[DiscountResponse.model_validate(d) for d in items],
    )


@router.post(
    "/discounts",
    response_model=DiscountResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[_module, _admin],
    summary="Create a discount definition",
)
async def create_discount(
    body: DiscountCreate,
    current_user: CurrentUser,
    svc: Annotated[DiscountService, Depends(_svc)],
) -> DiscountResponse:
    try:
        discount = await svc.create_discount(_sid(current_user), body.model_dump())
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except DuplicateResourceError as e:
        raise HTTPException(status_code=409, detail=str(e))
    return DiscountResponse.model_validate(discount)


@router.get(
    "/discounts/{discount_id}",
    response_model=DiscountResponse,
    dependencies=[_module, _admin_or_accountant],
    summary="Get a discount definition",
)
async def get_discount(
    discount_id: int, current_user: CurrentUser,
    svc: Annotated[DiscountService, Depends(_svc)],
) -> DiscountResponse:
    try:
        discount = await svc.get_discount(discount_id, _sid(current_user))
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return DiscountResponse.model_validate(discount)


@router.patch(
    "/discounts/{discount_id}",
    response_model=DiscountResponse,
    dependencies=[_module, _admin],
    summary="Update a discount definition",
)
async def update_discount(
    discount_id: int, body: DiscountUpdate,
    current_user: CurrentUser,
    svc: Annotated[DiscountService, Depends(_svc)],
) -> DiscountResponse:
    try:
        discount = await svc.update_discount(
            discount_id, _sid(current_user), body.model_dump(exclude_unset=True)
        )
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return DiscountResponse.model_validate(discount)


@router.delete(
    "/discounts/{discount_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    dependencies=[_module, _admin],
    summary="Deactivate a discount definition",
)
async def deactivate_discount(
    discount_id: int, current_user: CurrentUser,
    svc: Annotated[DiscountService, Depends(_svc)],
) -> None:
    try:
        await svc.deactivate_discount(discount_id, _sid(current_user))
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


# ===========================================================================
# Student Discount Assignments
# ===========================================================================

@router.get(
    "/students/{student_id}/discounts",
    response_model=list[StudentFeeDiscountResponse],
    dependencies=[_module, _admin_or_accountant],
    summary="List discount assignments for a student",
)
async def list_student_discounts(
    student_id: int, current_user: CurrentUser,
    svc: Annotated[DiscountService, Depends(_svc)],
    academic_year_id: int = Query(...),
    is_active: bool | None = Query(True),
) -> list[StudentFeeDiscountResponse]:
    items = await svc.list_student_discounts(
        student_id=student_id, school_id=_sid(current_user),
        academic_year_id=academic_year_id, is_active=is_active,
    )
    return [StudentFeeDiscountResponse.model_validate(a) for a in items]


@router.post(
    "/students/{student_id}/discounts",
    response_model=StudentFeeDiscountResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[_module, _admin_or_accountant],
    summary="Assign a discount to a student",
)
async def assign_discount(
    student_id: int, body: StudentFeeDiscountCreate,
    current_user: CurrentUser,
    svc: Annotated[DiscountService, Depends(_svc)],
) -> StudentFeeDiscountResponse:
    data = body.model_dump()
    data["student_id"] = student_id
    try:
        assignment = await svc.assign_discount_to_student(_sid(current_user), data)
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except DuplicateResourceError as e:
        raise HTTPException(status_code=409, detail=str(e))
    return StudentFeeDiscountResponse.model_validate(assignment)


@router.patch(
    "/students/{student_id}/discounts/{assignment_id}",
    response_model=StudentFeeDiscountResponse,
    dependencies=[_module, _admin_or_accountant],
    summary="Update a student discount assignment (validity dates, is_active)",
)
async def update_student_discount(
    student_id: int, assignment_id: int,
    body: StudentFeeDiscountUpdateRequest,   # router-local schema
    current_user: CurrentUser,
    svc: Annotated[DiscountService, Depends(_svc)],
) -> StudentFeeDiscountResponse:
    try:
        assignment = await svc.update_student_discount(
            assignment_id, _sid(current_user),
            {k: v for k, v in body.model_dump().items() if v is not None},
        )
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return StudentFeeDiscountResponse.model_validate(assignment)


@router.delete(
    "/students/{student_id}/discounts/{assignment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    dependencies=[_module, _admin_or_accountant],
    summary="Deactivate a student discount assignment",
)
async def deactivate_student_discount(
    student_id: int, assignment_id: int,
    current_user: CurrentUser,
    svc: Annotated[DiscountService, Depends(_svc)],
) -> None:
    try:
        await svc.deactivate_student_discount(assignment_id, _sid(current_user))
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


# ===========================================================================
# Student Fee Overrides
# ===========================================================================

@router.get(
    "/students/{student_id}/fee-overrides",
    response_model=list[StudentFeeOverrideResponse],
    dependencies=[_module, _admin_or_accountant],
    summary="List fee overrides for a student",
)
async def list_student_overrides(
    student_id: int, current_user: CurrentUser,
    svc: Annotated[DiscountService, Depends(_svc)],
    academic_year_id: int = Query(...),
    is_active: bool | None = Query(True),
) -> list[StudentFeeOverrideResponse]:
    items = await svc.list_overrides_for_student(
        student_id=student_id, school_id=_sid(current_user),
        academic_year_id=academic_year_id, is_active=is_active,
    )
    return [StudentFeeOverrideResponse.model_validate(o) for o in items]


@router.post(
    "/students/{student_id}/fee-overrides",
    response_model=StudentFeeOverrideResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[_module, _admin],
    summary="Create a fee component override for a student",
)
async def create_override(
    student_id: int, body: StudentFeeOverrideCreate,
    current_user: CurrentUser,
    svc: Annotated[DiscountService, Depends(_svc)],
) -> StudentFeeOverrideResponse:
    data = body.model_dump()
    data["student_id"] = student_id
    try:
        override = await svc.create_override(_sid(current_user), data)
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except DuplicateResourceError as e:
        raise HTTPException(status_code=409, detail=str(e))
    return StudentFeeOverrideResponse.model_validate(override)


@router.patch(
    "/students/{student_id}/fee-overrides/{override_id}",
    response_model=StudentFeeOverrideResponse,
    dependencies=[_module, _admin],
    summary="Update a fee override (effective_to, reason, is_active)",
)
async def update_override(
    student_id: int, override_id: int,
    body: StudentFeeOverrideUpdate,
    current_user: CurrentUser,
    svc: Annotated[DiscountService, Depends(_svc)],
) -> StudentFeeOverrideResponse:
    # StudentFeeOverrideUpdate has: is_active, effective_to, reason
    try:
        override = await svc.override_repo.update_override(
            override_id, _sid(current_user),
            body.model_dump(exclude_unset=True),
        )
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return StudentFeeOverrideResponse.model_validate(override)


@router.delete(
    "/students/{student_id}/fee-overrides/{override_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    dependencies=[_module, _admin],
    summary="Deactivate a fee override",
)
async def deactivate_override(
    student_id: int, override_id: int,
    current_user: CurrentUser,
    svc: Annotated[DiscountService, Depends(_svc)],
) -> None:
    try:
        await svc.deactivate_override(override_id, _sid(current_user))
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
