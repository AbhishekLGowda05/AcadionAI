"""
Finance Module — Late Fee Router
===================================
  GET  /late-fees                — list pending late fees (accountant screen)
  GET  /late-fees/{id}           — get single log entry
  POST /late-fees/{id}/apply     — apply late fee to invoice (NO body)
  POST /late-fees/{id}/waive     — waive late fee (body: LateFeeWaiveRequest)
  GET  /students/{id}/late-fees  — student late fee history

Fixes vs. previous version:
  1. DB: TypeAlias = ...  →  resolves "Variable not allowed in type expression" (Pylance)
  2. LateFeeApplyRequest  →  does NOT exist in schemas; apply takes NO body
  3. body.reason          →  LateFeeWaiveRequest field is `waiver_reason` (not `reason`)
  4. from app.modules.finance.schemas import ...  →  wrong flat import
     Correct: from app.modules.finance.schemas.late_fee import ...
  5. from app.dependencies.pagination import ...  →  correct path confirmed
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
from app.modules.finance.schemas.base import PaginatedResponse
from app.modules.finance.schemas.late_fee import (
    LateFeeLogResponse,
    LateFeeWaiveRequest,    # has field: waiver_reason (NOT reason)
    # LateFeeApplyRequest  ← does NOT exist — apply takes no body
)
from app.modules.finance.services.late_fee_service import LateFeeService

router = APIRouter(tags=["Finance — Late Fees"])

# ---------------------------------------------------------------------------
# Type aliases — TypeAlias fixes Pylance "Variable not allowed in type expression"
# ---------------------------------------------------------------------------
CurrentUser: TypeAlias = Annotated[dict, Depends(get_current_user)]
DB: TypeAlias = Annotated[AsyncSession, Depends(get_db)]

_module = Depends(require_module("finance"))
_admin_or_accountant = Depends(require_role(["school_admin", "accountant"]))
_admin = Depends(require_role(["school_admin"]))


def _svc(db: DB) -> LateFeeService:
    return LateFeeService(db)


def _sid(cu: CurrentUser) -> int:
    return cu["school_id"]


# ===========================================================================
# Late Fee Listing (Accountant Screen)
# ===========================================================================

@router.get(
    "/late-fees",
    response_model=PaginatedResponse[LateFeeLogResponse],
    dependencies=[_module, _admin_or_accountant],
    summary="List pending late fees awaiting accountant action",
)
async def list_pending_late_fees(
    current_user: CurrentUser,
    svc: Annotated[LateFeeService, Depends(_svc)],
    pagination: Annotated[dict, Depends(get_pagination_params)],
    academic_year_id: int = Query(...),
    class_id: int | None = Query(None),
) -> PaginatedResponse[LateFeeLogResponse]:
    school_id = _sid(current_user)
    items, total = await svc.list_pending_for_school(
        school_id=school_id,
        academic_year_id=academic_year_id,
        class_id=class_id,
        offset=pagination["offset"],
        limit=pagination["limit"],
    )
    return PaginatedResponse(
        total=total,
        limit=pagination["limit"],
        offset=pagination["offset"],
        items=[LateFeeLogResponse.model_validate(l) for l in items],
    )


@router.get(
    "/late-fees/{log_id}",
    response_model=LateFeeLogResponse,
    dependencies=[_module, _admin_or_accountant],
    summary="Get a single late fee log entry",
)
async def get_late_fee_log(
    log_id: int,
    current_user: CurrentUser,
    svc: Annotated[LateFeeService, Depends(_svc)],
) -> LateFeeLogResponse:
    try:
        log = await svc.get_log(log_id, _sid(current_user))
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return LateFeeLogResponse.model_validate(log)


# ===========================================================================
# Apply / Waive Actions
# ===========================================================================

@router.post(
    "/late-fees/{log_id}/apply",
    response_model=LateFeeLogResponse,
    dependencies=[_module, _admin_or_accountant],
    summary="Apply a late fee to its invoice (no request body — adds computed amount to total_amount)",
)
async def apply_late_fee(
    log_id: int,
    current_user: CurrentUser,
    svc: Annotated[LateFeeService, Depends(_svc)],
    # NOTE: No body parameter — LateFeeApplyRequest does not exist in schemas.
    # The late_fee_amount is stored on the log record itself.
) -> LateFeeLogResponse:
    """
    Adds the log's late_fee_amount to invoice.total_amount atomically.
    Refreshes balance_due (DB computed column).
    Invalidates invoice PDF cache.
    Marks log status='applied'.
    """
    school_id = _sid(current_user)
    user_id = str(current_user["user_id"])
    try:
        log = await svc.apply_late_fee(
            log_id=log_id,
            school_id=school_id,
            applied_by=user_id,
        )
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))
    return LateFeeLogResponse.model_validate(log)


@router.post(
    "/late-fees/{log_id}/waive",
    response_model=LateFeeLogResponse,
    dependencies=[_module, _admin],
    summary="Waive a late fee (audit trail only — invoice total unchanged)",
)
async def waive_late_fee(
    log_id: int,
    body: LateFeeWaiveRequest,
    current_user: CurrentUser,
    svc: Annotated[LateFeeService, Depends(_svc)],
) -> LateFeeLogResponse:
    """
    LateFeeWaiveRequest has one field: waiver_reason: str (min 10 chars, mandatory).
    The invoice total_amount is NOT changed.
    Only school_admin can waive — accountant cannot waive without admin approval.
    """
    school_id = _sid(current_user)
    user_id = str(current_user["user_id"])
    try:
        log = await svc.waive_late_fee(
            log_id=log_id,
            school_id=school_id,
            waived_by=user_id,
            reason=body.waiver_reason,   # FIX: field is waiver_reason, NOT reason
        )
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))
    return LateFeeLogResponse.model_validate(log)


# ===========================================================================
# Student Late Fee History
# ===========================================================================

@router.get(
    "/students/{student_id}/late-fees",
    response_model=list[LateFeeLogResponse],
    dependencies=[_module, _admin_or_accountant],
    summary="Get late fee history for a student",
)
async def list_student_late_fees(
    student_id: int,
    current_user: CurrentUser,
    svc: Annotated[LateFeeService, Depends(_svc)],
    academic_year_id: int | None = Query(None),
    status_filter: str | None = Query(
        None,
        alias="status",
        description="Filter by status: pending | applied | waived",
    ),
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
) -> list[LateFeeLogResponse]:
    items = await svc.list_for_student(
        student_id=student_id,
        school_id=_sid(current_user),
        academic_year_id=academic_year_id,
        status=status_filter,
        offset=offset,
        limit=limit,
    )
    return [LateFeeLogResponse.model_validate(l) for l in items]