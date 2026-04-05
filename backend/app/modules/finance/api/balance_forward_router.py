"""
Finance Module — Balance Carry-Forward Schemas + Router (Gap 15)
=================================================================
Endpoints:
    POST /academic-year/{from_year_id}/close
        → Run year-end closing, create carry-forward records

    GET  /reports/balance-carry-forward
        → List carry-forwards for the school (new year view)

    GET  /students/{student_id}/balance-carry-forward
        → Carry-forwards for a specific student

    GET  /reports/balance-carry-forward/summary
        → Aggregate summary for a year-end closing
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Annotated, TypeAlias

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.dependencies.auth import get_current_user, require_role
from app.dependencies.module_guard import require_module
from app.dependencies.pagination import get_pagination_params
from app.modules.finance.schemas.base import BaseSchema, PaginatedResponse
from app.modules.finance.services.balance_carry_forward_service import (
    BalanceCarryForwardService,
)


# ── Schemas ───────────────────────────────────────────────────────────────────

class YearEndCloseRequest(BaseSchema):
    """Body for POST /academic-year/{from_year_id}/close"""
    to_year_id: int = Field(
        ...,
        description="The academic year to carry outstanding balances INTO.",
    )


class YearEndCloseResponse(BaseSchema):
    """Result of year-end closing."""
    from_year_id: int
    to_year_id: int
    students_processed: int = Field(
        ...,
        description="Number of students with outstanding balances found.",
    )
    students_with_balance: int
    total_outstanding: Decimal = Field(
        ...,
        description="Total rupees carried forward.",
    )


class BalanceForwardRecord(BaseSchema):
    """One carry-forward record."""
    id: int
    school_id: int
    student_id: int
    from_year_id: int
    to_year_id: int
    outstanding_amount: Decimal
    is_billed: bool
    billed_invoice_id: int | None = None
    billed_at: dt.datetime | None = None
    source_invoice_ids: list[int] = Field(default_factory=list)
    created_at: dt.datetime


class BalanceForwardSummary(BaseSchema):
    """Aggregate summary for a year-end closing."""
    total_students: int
    total_outstanding: Decimal
    students_billed: int
    amount_billed: Decimal
    amount_pending: Decimal


# ── Router ────────────────────────────────────────────────────────────────────

router = APIRouter(tags=["Finance — Balance Carry-Forward"])

DB: TypeAlias = Annotated[AsyncSession, Depends(get_db)]
CurrentUser: TypeAlias = Annotated[dict, Depends(get_current_user)]

_module = Depends(require_module("finance"))
_admin = Depends(require_role(["school_admin"]))
_accountant = Depends(require_role(["school_admin", "accountant"]))


def _svc(db: DB) -> BalanceCarryForwardService:
    return BalanceCarryForwardService(db)


def _sid(cu: CurrentUser) -> int:
    return cu["school_id"]


@router.post(
    "/academic-year/{from_year_id}/close",
    response_model=YearEndCloseResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[_module, _admin],
    summary=(
        "Run year-end closing: compute outstanding balances for from_year "
        "and create carry-forward records for to_year. Idempotent."
    ),
    description=(
        "Admin-only. Safe to re-run — existing records are updated with the "
        "latest balance. Does NOT modify any invoices. "
        "Carry-forwards appear in the outstanding report for to_year when "
        "include_carry_forward=true."
    ),
)
async def run_year_end_closing(
    from_year_id: int,
    body: YearEndCloseRequest,
    current_user: CurrentUser,
    svc: Annotated[BalanceCarryForwardService, Depends(_svc)],
) -> YearEndCloseResponse:
    try:
        result = await svc.run_year_end_closing(
            school_id=_sid(current_user),
            from_year_id=from_year_id,
            to_year_id=body.to_year_id,
            created_by=str(current_user["user_id"]),
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        )
    return YearEndCloseResponse(**result)


@router.get(
    "/reports/balance-carry-forward",
    response_model=PaginatedResponse[BalanceForwardRecord],
    dependencies=[_module, _accountant],
    summary=(
        "List all outstanding carry-forward balances for the school in a target year. "
        "Shows students with prior-year outstanding amounts."
    ),
)
async def list_carry_forwards(
    current_user: CurrentUser,
    svc: Annotated[BalanceCarryForwardService, Depends(_svc)],
    to_year_id: int = Query(..., description="The current academic year."),
    pagination: dict = Depends(get_pagination_params),
) -> PaginatedResponse[BalanceForwardRecord]:
    records, _ = await svc.get_school_carry_forwards(
        school_id=_sid(current_user),
        to_year_id=to_year_id,
        offset=pagination["offset"],
        limit=pagination["limit"],
    )
    return PaginatedResponse(
        total=len(records),
        limit=pagination["limit"],
        offset=pagination["offset"],
        items=[BalanceForwardRecord.model_validate(r) for r in records],
    )


@router.get(
    "/reports/balance-carry-forward/summary",
    response_model=BalanceForwardSummary,
    dependencies=[_module, _accountant],
    summary="Aggregate summary of carry-forwards created in a year-end closing.",
)
async def carry_forward_summary(
    current_user: CurrentUser,
    svc: Annotated[BalanceCarryForwardService, Depends(_svc)],
    from_year_id: int = Query(...),
) -> BalanceForwardSummary:
    summary = await svc.get_closing_summary(
        school_id=_sid(current_user),
        from_year_id=from_year_id,
    )
    return BalanceForwardSummary(**summary)


@router.get(
    "/students/{student_id}/balance-carry-forward",
    response_model=list[BalanceForwardRecord],
    dependencies=[_module, _accountant],
    summary="List carry-forward balances for a specific student.",
)
async def student_carry_forwards(
    student_id: int,
    current_user: CurrentUser,
    svc: Annotated[BalanceCarryForwardService, Depends(_svc)],
    to_year_id: int = Query(...),
    include_billed: bool = Query(False),
) -> list[BalanceForwardRecord]:
    records = await svc.get_student_carry_forwards(
        student_id=student_id,
        school_id=_sid(current_user),
        to_year_id=to_year_id,
        include_billed=include_billed,
    )
    return [BalanceForwardRecord.model_validate(r) for r in records]
