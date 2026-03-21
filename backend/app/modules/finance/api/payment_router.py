"""
Finance Module — Payment Router (FIXED)
=========================================
Fixes applied:
  - OfflinePaymentRequest      → OfflinePaymentCreate
  - RazorpayCreateOrderRequest → RazorpayOrderCreateRequest
  - RazorpayConfirmRequest     → RazorpayPaymentConfirmRequest
  - PaymentAllocateRequest     → PartialPaymentAllocateRequest

Schema field differences that change router logic:
  - OfflinePaymentCreate has:
      invoice_id, amount, payment_channel, method (str), payment_date,
      reference_number, notes
      (NO bank_name, cheque_number, student_id, academic_year_id, component_id)
      Those were wrong assumptions — removed from service call accordingly.
  - RazorpayOrderCreateRequest has: invoice_id  (just one field)
  - RazorpayPaymentConfirmRequest has:
      razorpay_order_id, razorpay_payment_id, razorpay_signature
  - PartialPaymentAllocateRequest has:
      payment_id, invoice_id, allocations: list[ComponentAllocation]
      (not a single component_id + amount — it's a list of allocations)
"""

from __future__ import annotations

from decimal import Decimal
from typing import Annotated, TypeAlias

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ResourceNotFoundError
from app.dependencies.pagination import get_pagination_params
from app.db.session import get_db
from app.dependencies.auth import get_current_user, require_module, require_role
from app.infrastructure.http_client import get_http_client
from app.modules.finance.exceptions import (
    InvoiceTerminalError,
    PaymentAmountMismatchError,
    PaymentOverAllocationError,
    PaymentSignatureInvalidError,
)
from app.modules.finance.repositories import InvoiceRepository
from app.modules.finance.schemas.base import PaginatedResponse
from app.modules.finance.schemas.payment import (
    OfflinePaymentCreate,               # FIX: was OfflinePaymentRequest
    PartialPaymentAllocateRequest,      # FIX: was PaymentAllocateRequest
    PaymentResponse,
    RazorpayOrderCreateRequest,         # FIX: was RazorpayCreateOrderRequest
    RazorpayOrderResponse,
    RazorpayPaymentConfirmRequest,      # FIX: was RazorpayConfirmRequest
    RazorpayPaymentConfirmResponse,
)
from app.modules.finance.services.payment_service import PaymentService
from app.modules.finance.services.razorpay_service import RazorpayService

router = APIRouter(prefix="/payments", tags=["Finance — Payments"])

DB: TypeAlias = Annotated[AsyncSession, Depends(get_db)]
CurrentUser: TypeAlias = Annotated[dict, Depends(get_current_user)]
_module = Depends(require_module("finance"))
_accountant = Depends(require_role("school_admin", "accountant"))
_admin = Depends(require_role("school_admin"))


def _svc(db: DB) -> PaymentService:
    return PaymentService(db)


def _razorpay_svc(
    db: DB,
    http_client: Annotated[object, Depends(get_http_client)],
) -> RazorpayService:
    return RazorpayService(db, http_client)


def _sid(cu: CurrentUser) -> int:
    return cu["school_id"]


# ===========================================================================
# Offline Payment
# ===========================================================================

@router.post(
    "/offline",
    response_model=PaymentResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[_module, _accountant],
    summary="Record an offline payment (cash/NEFT/cheque/DD/UPI at school)",
)
async def record_offline_payment(
    body: OfflinePaymentCreate,           # FIX: correct schema name
    current_user: CurrentUser,
    svc: Annotated[PaymentService, Depends(_svc)],
) -> PaymentResponse:
    """
    OfflinePaymentCreate fields:
      invoice_id, amount, payment_channel, method, payment_date,
      reference_number, notes
    student_id is resolved by service from invoice.student_id.
    academic_year_id is resolved from invoice.academic_year_id.
    """
    school_id = _sid(current_user)
    user_id = str(current_user["user_id"])

    try:
        payment = await svc.record_offline_payment(
            school_id=school_id,
            invoice_id=body.invoice_id,
            amount=body.amount,
            channel=body.payment_channel,            # schema field is payment_channel
            payment_date=body.payment_date,
            recorded_by=user_id,
            reference_number=body.reference_number,
            notes=body.notes,
            method=body.method,
        )
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except InvoiceTerminalError as e:
        raise HTTPException(status_code=409, detail=str(e))
    except PaymentAmountMismatchError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    return PaymentResponse.model_validate(payment)


# ===========================================================================
# Razorpay Phase 1 — Create Order
# ===========================================================================

@router.post(
    "/razorpay/create-order",
    response_model=RazorpayOrderResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[_module, _accountant],
    summary="Create a Razorpay order for online fee payment (phase 1)",
)
async def create_razorpay_order(
    body: RazorpayOrderCreateRequest,      # FIX: correct schema name
    current_user: CurrentUser,
    razorpay_svc: Annotated[RazorpayService, Depends(_razorpay_svc)],
    db: DB,
) -> RazorpayOrderResponse:
    """
    RazorpayOrderCreateRequest has: invoice_id (one field).
    """
    school_id = _sid(current_user)

    invoice_repo = InvoiceRepository(db)
    invoice = await invoice_repo.get_invoice(body.invoice_id, school_id)
    if invoice is None:
        raise HTTPException(status_code=404, detail="Invoice not found.")

    if invoice.status not in ("issued", "partial", "overdue"):
        raise HTTPException(
            status_code=409,
            detail=f"Invoice status '{invoice.status}' cannot accept payments.",
        )

    try:
        order = await razorpay_svc.create_order(
            school_id=school_id,
            invoice_id=body.invoice_id,
            total_amount=Decimal(str(invoice.balance_due)),
            invoice_number=invoice.invoice_number,
        )
    except RuntimeError as e:
        raise HTTPException(status_code=422, detail=str(e))

    await invoice_repo.store_gateway_order_id(
        invoice_id=body.invoice_id,
        school_id=school_id,
        gateway_order_id=order["razorpay_order_id"],
    )
    await db.commit()

    # RazorpayOrderResponse has: razorpay_order_id, amount_paise, currency, invoice_id, invoice_number, receipt
    return RazorpayOrderResponse(
        razorpay_order_id=order["razorpay_order_id"],
        amount_paise=order["amount_paise"],
        currency=order.get("currency", "INR"),
        invoice_id=body.invoice_id,
        invoice_number=invoice.invoice_number,
        receipt=invoice.invoice_number,
    )


# ===========================================================================
# Razorpay Phase 2 — Confirm
# ===========================================================================

@router.post(
    "/razorpay/confirm",
    response_model=RazorpayPaymentConfirmResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[_module, _accountant],
    summary="Verify Razorpay signature (phase 2) — payment recorded after webhook fires",
)
async def confirm_razorpay_payment(
    body: RazorpayPaymentConfirmRequest,   # FIX: correct schema name
    current_user: CurrentUser,
    razorpay_svc: Annotated[RazorpayService, Depends(_razorpay_svc)],
) -> RazorpayPaymentConfirmResponse:
    """
    RazorpayPaymentConfirmRequest: razorpay_order_id, razorpay_payment_id, razorpay_signature
    """
    school_id = _sid(current_user)

    try:
        await razorpay_svc.verify_signature(
            school_id=school_id,
            razorpay_order_id=body.razorpay_order_id,
            razorpay_payment_id=body.razorpay_payment_id,
            razorpay_signature=body.razorpay_signature,
        )
    except PaymentSignatureInvalidError as e:
        raise HTTPException(status_code=400, detail=str(e))

    # Signature verified — payment will be recorded when Razorpay webhook fires
    # Return a minimal RazorpayPaymentConfirmResponse (invoice_id resolved from order_id)
    # Full payment details come after the webhook completes
    return RazorpayPaymentConfirmResponse(
        payment_id=0,               # Not yet recorded — pending webhook
        invoice_id=0,               # Resolved by webhook handler
        amount=Decimal("0"),        # Resolved by webhook handler
        new_invoice_status="pending_webhook",
        balance_due=Decimal("0"),
        receipt_url=None,
    )


# ===========================================================================
# Partial Allocation (school_choice mode)
# ===========================================================================

@router.post(
    "/allocate",
    status_code=status.HTTP_200_OK,
    dependencies=[_module, _accountant],
    summary="Allocate a payment across components (school_choice partial allocation mode)",
)
async def allocate_payment(
    body: PartialPaymentAllocateRequest,   # FIX: correct schema name
    current_user: CurrentUser,
    svc: Annotated[PaymentService, Depends(_svc)],
) -> dict:
    """
    PartialPaymentAllocateRequest has:
      payment_id, invoice_id, allocations: list[ComponentAllocation]
    Each ComponentAllocation has: component_id, amount.
    """
    school_id = _sid(current_user)

    results = []
    for alloc in body.allocations:
        try:
            invoice = await svc.allocate_payment_to_invoice(
                school_id=school_id,
                payment_id=body.payment_id,
                invoice_id=body.invoice_id,
                amount=alloc.amount,
                component_id=alloc.component_id,
            )
            results.append({
                "component_id": alloc.component_id,
                "amount": str(alloc.amount),
                "status": "allocated",
            })
        except PaymentOverAllocationError as e:
            raise HTTPException(status_code=422, detail=str(e))
        except PaymentAmountMismatchError as e:
            raise HTTPException(status_code=422, detail=str(e))
        except ResourceNotFoundError as e:
            raise HTTPException(status_code=404, detail=str(e))

    return {
        "status": "allocated",
        "invoice_id": body.invoice_id,
        "allocations": results,
    }


# ===========================================================================
# Payment Queries
# ===========================================================================

@router.get(
    "/{payment_id}",
    response_model=PaymentResponse,
    dependencies=[_module, _accountant],
    summary="Get payment with all allocation records",
)
async def get_payment(
    payment_id: int,
    current_user: CurrentUser,
    svc: Annotated[PaymentService, Depends(_svc)],
) -> PaymentResponse:
    try:
        payment = await svc.get_payment(payment_id, _sid(current_user))
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return PaymentResponse.model_validate(payment)


@router.get(
    "/student/{student_id}",
    response_model=PaginatedResponse[PaymentResponse],
    dependencies=[_module, _accountant],
    summary="List payments for a student",
)
async def list_student_payments(
    student_id: int,
    current_user: CurrentUser,
    svc: Annotated[PaymentService, Depends(_svc)],
    pagination: Annotated[dict, Depends(get_pagination_params)],
    academic_year_id: int | None = Query(None),
) -> PaginatedResponse[PaymentResponse]:
    items = await svc.list_payments_for_student(
        student_id=student_id,
        school_id=_sid(current_user),
        academic_year_id=academic_year_id,
        offset=pagination["offset"],
        limit=pagination["limit"],
    )
    return PaginatedResponse(
        total=len(items), limit=pagination["limit"], offset=pagination["offset"],
        items=[PaymentResponse.model_validate(p) for p in items],
    )


@router.get(
    "",
    response_model=PaginatedResponse[PaymentResponse],
    dependencies=[_module, _accountant],
    summary="List payments for a school (cash book view)",
)
async def list_school_payments(
    current_user: CurrentUser,
    svc: Annotated[PaymentService, Depends(_svc)],
    pagination: Annotated[dict, Depends(get_pagination_params)],
    academic_year_id: int | None = Query(None),
    channel: str | None = Query(None, description="Filter by payment channel"),
    date_from: str | None = Query(None, description="YYYY-MM-DD"),
    date_to: str | None = Query(None, description="YYYY-MM-DD"),
) -> PaginatedResponse[PaymentResponse]:
    from datetime import date as date_type

    df = date_type.fromisoformat(date_from) if date_from else None
    dt = date_type.fromisoformat(date_to) if date_to else None

    items = await svc.list_payments_for_school(
        school_id=_sid(current_user),
        academic_year_id=academic_year_id,
        channel=channel,
        date_from=df,
        date_to=dt,
        offset=pagination["offset"],
        limit=pagination["limit"],
    )
    return PaginatedResponse(
        total=len(items), limit=pagination["limit"], offset=pagination["offset"],
        items=[PaymentResponse.model_validate(p) for p in items],
    )