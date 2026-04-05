"""
Finance Module — Student Credit Ledger Router
==============================================
Endpoints for managing student advance-payment credit balances.

All endpoints:
  - Require valid JWT (school_id from token, never from body).
  - Require the 'finance' module to be enabled for the school.
  - Are under the base prefix /api/v1/finance (applied at router registration).

Endpoint summary
----------------
  POST   /students/{student_id}/credits                — add credit (admin)
  GET    /students/{student_id}/credits                — list history (admin/accountant)
  GET    /students/{student_id}/credits/balance        — get balance (admin/accountant)
  POST   /students/{student_id}/credits/apply          — manual apply to invoice (admin/accountant)
  GET    /credit-balance-report                        — all students with credit (admin/accountant)

Registration:
    In app/modules/finance/api/__init__.py (or wherever you register routers):
        from app.modules.finance.api.credit_router import router as credit_router
        finance_router.include_router(credit_router)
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
from app.modules.finance.exceptions import InvoiceTerminalError
from app.modules.finance.schemas.base import PaginatedResponse
from app.modules.finance.schemas.credit import (
    CreditApplyRequest,
    CreditApplyResponse,
    CreditBalanceReportRow,
    CreditBalanceResponse,
    CreditEntryCreate,
    CreditEntryResponse,
)
from app.modules.finance.services.credit_service import CreditLedgerService

router = APIRouter(tags=["Finance — Credit Ledger"])

# ── Dependency aliases ────────────────────────────────────────────────────────
DB: TypeAlias = Annotated[AsyncSession, Depends(get_db)]
CurrentUser: TypeAlias = Annotated[dict, Depends(get_current_user)]

_module = Depends(require_module("finance"))
_accountant = Depends(require_role(["school_admin", "accountant"]))
_admin = Depends(require_role(["school_admin"]))


def _svc(db: DB) -> CreditLedgerService:
    return CreditLedgerService(db)


def _sid(cu: CurrentUser) -> int:
    return cu["school_id"]


# ════════════════════════════════════════════════════════════════════════════
# POST /students/{student_id}/credits — Add credit manually
# ════════════════════════════════════════════════════════════════════════════

@router.post(
    "/students/{student_id}/credits",
    response_model=CreditEntryResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[_module, _admin],
    summary="Add advance-payment credit to a student's account (admin only)",
    description=(
        "Records a credit entry in the student's ledger. "
        "Use this when a parent has paid in advance and the surplus should "
        "be auto-applied to future invoices."
    ),
)
async def add_student_credit(
    student_id: int,
    body: CreditEntryCreate,
    current_user: CurrentUser,
    svc: Annotated[CreditLedgerService, Depends(_svc)],
) -> CreditEntryResponse:
    try:
        entry = await svc.add_credit(
            school_id=_sid(current_user),
            student_id=student_id,
            academic_year_id=body.academic_year_id,
            amount=body.amount,
            reason=body.reason,
            created_by=str(current_user["user_id"]),
            reference_payment_id=body.reference_payment_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))

    return CreditEntryResponse.model_validate(entry)


# ════════════════════════════════════════════════════════════════════════════
# GET /students/{student_id}/credits/balance — Current balance
# ════════════════════════════════════════════════════════════════════════════

@router.get(
    "/students/{student_id}/credits/balance",
    response_model=CreditBalanceResponse,
    dependencies=[_module, _accountant],
    summary="Get the current credit balance for a student",
)
async def get_student_credit_balance(
    student_id: int,
    current_user: CurrentUser,
    svc: Annotated[CreditLedgerService, Depends(_svc)],
    academic_year_id: int = Query(..., description="Academic year to check balance for."),
) -> CreditBalanceResponse:
    school_id = _sid(current_user)
    balance = await svc.get_balance(
        school_id=school_id,
        student_id=student_id,
        academic_year_id=academic_year_id,
    )
    return CreditBalanceResponse(
        student_id=student_id,
        school_id=school_id,
        academic_year_id=academic_year_id,
        balance=balance,
    )


# ════════════════════════════════════════════════════════════════════════════
# GET /students/{student_id}/credits — Credit history (paginated)
# ════════════════════════════════════════════════════════════════════════════

@router.get(
    "/students/{student_id}/credits",
    response_model=PaginatedResponse[CreditEntryResponse],
    dependencies=[_module, _accountant],
    summary="List credit/debit history for a student (paginated)",
)
async def list_student_credit_history(
    student_id: int,
    current_user: CurrentUser,
    svc: Annotated[CreditLedgerService, Depends(_svc)],
    academic_year_id: int = Query(..., description="Academic year to filter by."),
    pagination: dict = Depends(get_pagination_params),
) -> PaginatedResponse[CreditEntryResponse]:
    items, total = await svc.list_credit_history(
        school_id=_sid(current_user),
        student_id=student_id,
        academic_year_id=academic_year_id,
        offset=pagination["offset"],
        limit=pagination["limit"],
    )
    return PaginatedResponse(
        total=total,
        limit=pagination["limit"],
        offset=pagination["offset"],
        items=[CreditEntryResponse.model_validate(e) for e in items],
    )


# ════════════════════════════════════════════════════════════════════════════
# POST /students/{student_id}/credits/apply — Manual apply to invoice
# ════════════════════════════════════════════════════════════════════════════

@router.post(
    "/students/{student_id}/credits/apply",
    response_model=CreditApplyResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[_module, _accountant],
    summary=(
        "Manually apply available credit to an outstanding invoice. "
        "Use when invoice was generated before credit was added."
    ),
)
async def apply_credit_to_invoice(
    student_id: int,
    body: CreditApplyRequest,
    current_user: CurrentUser,
    svc: Annotated[CreditLedgerService, Depends(_svc)],
    db: DB,
) -> CreditApplyResponse:
    school_id = _sid(current_user)

    try:
        credit_applied = await svc.apply_credit_to_invoice(
            school_id=school_id,
            student_id=student_id,
            academic_year_id=body.academic_year_id,
            invoice_id=body.invoice_id,
            applied_by=str(current_user["user_id"]),
        )
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except InvoiceTerminalError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))

    # Fetch updated invoice for response
    from app.modules.finance.repositories.invoice_repo import InvoiceRepository
    invoice_repo = InvoiceRepository(db)
    invoice = await invoice_repo.get_invoice(body.invoice_id, school_id)

    # Fetch remaining balance
    remaining_balance = await svc.get_balance(
        school_id=school_id,
        student_id=student_id,
        academic_year_id=body.academic_year_id,
    )

    return CreditApplyResponse(
        invoice_id=body.invoice_id,
        invoice_number=invoice.invoice_number if invoice else "",
        credit_applied=credit_applied,
        new_balance_due=invoice.balance_due if invoice else 0,
        new_invoice_status=invoice.status if invoice else "unknown",
        remaining_credit_balance=remaining_balance,
    )


# ════════════════════════════════════════════════════════════════════════════
# GET /credit-balance-report — All students with positive credit
# ════════════════════════════════════════════════════════════════════════════

@router.get(
    "/credit-balance-report",
    response_model=PaginatedResponse[CreditBalanceReportRow],
    dependencies=[_module, _accountant],
    summary=(
        "Report: all students with a positive credit balance in this school+year. "
        "Helps accountants identify advance payments not yet consumed."
    ),
)
async def get_credit_balance_report(
    current_user: CurrentUser,
    svc: Annotated[CreditLedgerService, Depends(_svc)],
    academic_year_id: int = Query(..., description="Academic year to report on."),
    pagination: dict = Depends(get_pagination_params),
) -> PaginatedResponse[CreditBalanceReportRow]:
    rows = await svc.get_credit_balance_report(
        school_id=_sid(current_user),
        academic_year_id=academic_year_id,
        offset=pagination["offset"],
        limit=pagination["limit"],
    )
    return PaginatedResponse(
        total=len(rows),          # full count requires a separate COUNT query — left for Sprint 9 optimisation
        limit=pagination["limit"],
        offset=pagination["offset"],
        items=[CreditBalanceReportRow(**r) for r in rows],
    )
