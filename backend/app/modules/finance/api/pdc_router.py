"""
Finance Module — PDC Router (Gap 6)
=====================================
Endpoints:
    POST /payments/pdc                    — Record a PDC (cheque received)
    POST /payments/{payment_id}/clear-pdc — Clear a PDC (bank confirmed)
    GET  /payments/pending-clearance      — Dashboard: all uncleaned PDCs

Registration:
    In payment_router.py, include this router or add these endpoints.
    Prefix: /payments (same as payment_router).

NOTE: The ordering of route registration matters in FastAPI.
    /payments/pending-clearance must be registered BEFORE
    /payments/{payment_id} to prevent path-parameter capture.
    Register this file's router before the existing payment_router if
    including separately, OR add these endpoints to payment_router.py
    with the same ordering constraint.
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
from app.modules.finance.schemas.pdc import (
    PDCClearRequest,
    PDCListRow,
    PDCPaymentResponse,
    PDCRecordRequest,
)
from app.modules.finance.services.pdc_service import PDCService

router = APIRouter(tags=["Finance — Payments"])

DB: TypeAlias = Annotated[AsyncSession, Depends(get_db)]
CurrentUser: TypeAlias = Annotated[dict, Depends(get_current_user)]

_module = Depends(require_module("finance"))
_accountant = Depends(require_role(["school_admin", "accountant"]))
_admin = Depends(require_role(["school_admin"]))


def _svc(db: DB) -> PDCService:
    return PDCService(db)


def _sid(cu: CurrentUser) -> int:
    return cu["school_id"]


# ════════════════════════════════════════════════════════════════════════════
# GET /payments/pending-clearance
# IMPORTANT: Register BEFORE /payments/{payment_id} in the router
# ════════════════════════════════════════════════════════════════════════════

@router.get(
    "/payments/pending-clearance",
    response_model=PaginatedResponse[PDCListRow],
    dependencies=[_module, _accountant],
    summary=(
        "List all post-dated cheques in hand that have not yet cleared. "
        "Sorted by cheque_date ascending — most urgent first."
    ),
)
async def list_pending_clearance(
    current_user: CurrentUser,
    svc: Annotated[PDCService, Depends(_svc)],
    academic_year_id: int | None = Query(
        None, description="Filter by academic year."
    ),
    overdue_only: bool = Query(
        False,
        description=(
            "If true, only return PDCs whose cheque_date is today or past "
            "(due for deposit)."
        ),
    ),
    pagination: dict = Depends(get_pagination_params),
) -> PaginatedResponse[PDCListRow]:
    items = await svc.list_pending(
        school_id=_sid(current_user),
        academic_year_id=academic_year_id,
        overdue_only=overdue_only,
        offset=pagination["offset"],
        limit=pagination["limit"],
    )
    return PaginatedResponse(
        total=len(items),
        limit=pagination["limit"],
        offset=pagination["offset"],
        items=[PDCListRow(**item) for item in items],
    )


# ════════════════════════════════════════════════════════════════════════════
# POST /payments/pdc — Record a received PDC
# ════════════════════════════════════════════════════════════════════════════

@router.post(
    "/payments/pdc",
    response_model=PDCPaymentResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[_module, _accountant],
    summary=(
        "Record a post-dated cheque as received. "
        "Invoice balance is NOT updated — money has not arrived yet."
    ),
    description=(
        "Creates a Payment with status='pending_clearance'. "
        "The invoice's balance_due is unchanged until the cheque clears. "
        "Call POST /payments/{id}/clear-pdc when the bank confirms clearance. "
        "If the cheque bounces, use POST /payments/{id}/reverse."
    ),
)
async def record_pdc(
    body: PDCRecordRequest,
    current_user: CurrentUser,
    svc: Annotated[PDCService, Depends(_svc)],
) -> PDCPaymentResponse:
    school_id = _sid(current_user)

    try:
        payment = await svc.record_pdc(
            school_id=school_id,
            student_id=body.student_id,
            academic_year_id=body.academic_year_id,
            invoice_id=body.invoice_id,
            amount=body.amount,
            cheque_number=body.cheque_number,
            cheque_date=body.cheque_date,
            bank_name=body.bank_name,
            recorded_by=str(current_user["user_id"]),
            notes=body.notes,
        )
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except InvoiceTerminalError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        )

    import datetime as dt
    return PDCPaymentResponse(
        id=payment.id,
        school_id=payment.school_id,
        student_id=payment.student_id,
        amount=payment.amount,
        payment_date=payment.payment_date,
        method=payment.method,
        payment_channel=payment.payment_channel,
        status=payment.status,
        receipt_number=None,
        reference_number=payment.reference_number,
        cheque_date=payment.cheque_date,
        cheque_clearance_date=None,
        is_pending_clearance=True,
        is_post_dated=(
            payment.cheque_date > dt.date.today()
            if payment.cheque_date else False
        ),
        invoice_id=body.invoice_id,
        new_invoice_status=None,
        new_balance_due=None,
        notes=payment.notes if hasattr(payment, "notes") else body.notes,
        created_at=payment.created_at,
    )


# ════════════════════════════════════════════════════════════════════════════
# POST /payments/{payment_id}/clear-pdc — Clear a PDC
# ════════════════════════════════════════════════════════════════════════════

@router.post(
    "/payments/{payment_id}/clear-pdc",
    response_model=PDCPaymentResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[_module, _accountant],
    summary=(
        "Mark a PDC as cleared by the bank. "
        "This updates the invoice balance_due and generates a receipt."
    ),
    description=(
        "Sets payment.status = 'completed' and payment.cheque_clearance_date. "
        "Then applies the payment to the invoice (same as a normal cash payment). "
        "If the cheque later bounces, use POST /payments/{id}/reverse."
    ),
)
async def clear_pdc(
    payment_id: int,
    body: PDCClearRequest,
    current_user: CurrentUser,
    svc: Annotated[PDCService, Depends(_svc)],
) -> PDCPaymentResponse:
    school_id = _sid(current_user)

    try:
        payment, invoice = await svc.clear_pdc(
            payment_id=payment_id,
            school_id=school_id,
            clearance_date=body.clearance_date,
            cleared_by=str(current_user["user_id"]),
        )
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except InvoiceTerminalError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        )

    from decimal import Decimal
    return PDCPaymentResponse(
        id=payment.id,
        school_id=payment.school_id,
        student_id=payment.student_id,
        amount=payment.amount,
        payment_date=payment.payment_date,
        method=payment.method,
        payment_channel=payment.payment_channel,
        status=payment.status,
        receipt_number=payment.receipt_number,
        reference_number=payment.reference_number,
        cheque_date=payment.cheque_date,
        cheque_clearance_date=payment.cheque_clearance_date,
        is_pending_clearance=False,
        is_post_dated=False,
        invoice_id=invoice.id,
        new_invoice_status=invoice.status,
        new_balance_due=Decimal(str(invoice.balance_due or "0")),
        notes=payment.notes if hasattr(payment, "notes") else None,
        created_at=payment.created_at,
    )
