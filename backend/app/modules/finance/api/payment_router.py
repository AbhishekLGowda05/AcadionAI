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
from app.dependencies.auth import get_current_user, require_role
from app.dependencies.module_guard import require_module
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

from app.modules.finance.schemas.payment import (
        PaymentReverseRequest,
        PaymentVoidResponse,
        AllocationReversalRow,
)
from app.modules.finance.services.payment_reversal_service import (
        PaymentReversalService,
)
from app.modules.finance.schemas.payment_multi import (
        MultiInvoiceOfflinePaymentCreate,
        MultiInvoiceAllocateRequest,
        MultiInvoicePaymentResponse,
        AllocationResultRow,
)
from app.modules.finance.schemas.payment_cancel import (
        PaymentCancelRequest,
        PaymentCancelResponse,
    )

router = APIRouter(prefix="/payments", tags=["Finance — Payments"])

DB: TypeAlias = Annotated[AsyncSession, Depends(get_db)]
CurrentUser: TypeAlias = Annotated[dict, Depends(get_current_user)]
_module = Depends(require_module("finance"))
_accountant = Depends(require_role(["school_admin", "accountant"]))
_admin = Depends(require_role(["school_admin"]))


def _svc(db: DB) -> PaymentService:
    return PaymentService(db)


def _razorpay_svc(
    db: DB,
    http_client: Annotated[object, Depends(get_http_client)],
) -> RazorpayService:
    return RazorpayService(db, http_client)

def _reversal_svc(db: DB) -> PaymentReversalService:
        return PaymentReversalService(db)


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

@router.post(
        "/{payment_id}/reverse",
        response_model=PaymentVoidResponse,
        status_code=status.HTTP_200_OK,
        dependencies=[_module, _admin],   # admin only — not accountant
        summary="Void a payment and reverse all its allocations (cheque bounce, wrong amount)",
    )
async def reverse_payment(
    payment_id: int,
    body: PaymentReverseRequest,
    current_user: CurrentUser,
    svc: Annotated[PaymentReversalService, Depends(_reversal_svc)],
) -> PaymentVoidResponse:
    try:
        result = await svc.reverse_payment(
            payment_id=payment_id,
            school_id=_sid(current_user),
            reversed_by=str(current_user["user_id"]),
            reason=body.reason,
        )
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))

    return PaymentVoidResponse(
        payment_id=result.payment_id,
        amount=result.amount,
        void_reason=result.void_reason,
        total_reversed=result.total_reversed,
        reversed_allocations=[
            AllocationReversalRow(
                allocation_id=r.allocation_id,
                invoice_id=r.invoice_id,
                invoice_number=r.invoice_number,
                amount_reversed=r.amount_reversed,
                new_invoice_status=r.new_invoice_status,
                new_balance_due=r.new_balance_due,
            )
            for r in result.reversed_allocations
        ],
        invoices_affected=result.invoices_affected,
    )

# ════════════════════════════════════════════════════════════════════════════
# POST /payments/{payment_id}/cancel
# ════════════════════════════════════════════════════════════════════════════

@router.post(
    "/{payment_id}/cancel",
    response_model=PaymentCancelResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[_module, _admin],
    summary=(
        "Cancel a cash receipt entered with the wrong amount. "
        "Receipt number is retained — shows as CANCELLED in receipt book."
    ),
    description=(
        "Admin-only. Only valid for payments with a receipt_number "
        "(cash_at_school channel). "
        "For cheque bounce or NEFT reversal, use POST /payments/{id}/reverse. "
        "The receipt number is never reused — sequential integrity is maintained. "
        "The cancelled record appears in the receipt book report with "
        "void_type='cancellation' for PDF watermarking."
    ),
)
async def cancel_payment(
    payment_id: int,
    body: PaymentCancelRequest,
    current_user: CurrentUser,
    svc: Annotated[PaymentReversalService, Depends(_reversal_svc)],
    db: DB,
) -> PaymentCancelResponse:
    school_id = _sid(current_user)

    # ── Pre-flight: validate this is a cash receipt ────────────────────────
    # Load payment directly to check receipt_number before reversal
    payment = await svc.payment_repo.get_payment(payment_id, school_id)
    if payment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Payment {payment_id} not found.",
        )

    if not payment.receipt_number:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Payment {payment_id} has no receipt_number. "
                f"Only cash_at_school payments with a receipt can be cancelled. "
                f"For cheque/NEFT reversals, use POST /payments/{payment_id}/reverse."
            ),
        )

    receipt_number = payment.receipt_number  # preserve before voiding

    # ── Delegate to existing reversal engine with void_type='cancellation' ─
    try:
        result = await svc.reverse_payment(
            payment_id=payment_id,
            school_id=school_id,
            reversed_by=str(current_user["user_id"]),
            reason=body.reason,
            void_type="cancellation",
        )
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))

    return PaymentCancelResponse(
        payment_id=result.payment_id,
        receipt_number=receipt_number,
        amount=result.amount,
        void_reason=result.void_reason,
        void_type="cancellation",
        total_reversed=result.total_reversed,
        reversed_allocations=[
            AllocationReversalRow(
                allocation_id=r.allocation_id,
                invoice_id=r.invoice_id,
                invoice_number=r.invoice_number,
                amount_reversed=r.amount_reversed,
                new_invoice_status=r.new_invoice_status,
                new_balance_due=r.new_balance_due,
            )
            for r in result.reversed_allocations
        ],
        invoices_affected=result.invoices_affected,
    )


@router.post(
    "/offline/multi",
    response_model=MultiInvoicePaymentResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[_module, _accountant],
    summary=(
        "Record ONE offline payment against MULTIPLE invoices. "
        "e.g. one NEFT of Rs15,000 split across 3 term invoices."
    ),
    description=(
        "Creates one Payment record and N PaymentAllocation records. "
        "sum(allocations[*].amount) must equal total_amount. "
        "Each invoice must be issued/partial/overdue. "
        "Receipt number is generated for cash_at_school payments only."
    ),
)
async def record_multi_invoice_offline_payment(
    body: MultiInvoiceOfflinePaymentCreate,
    current_user: CurrentUser,
    svc: Annotated[PaymentService, Depends(_svc)],
) -> MultiInvoicePaymentResponse:
    school_id = _sid(current_user)
 
    try:
        payment, alloc_results = await svc.record_multi_invoice_offline_payment(
            school_id=school_id,
            student_id=body.student_id,
            academic_year_id=body.academic_year_id,
            total_amount=body.total_amount,
            channel=body.payment_channel.value,
            method=body.method,
            payment_date=body.payment_date,
            allocations=[
                {
                    "invoice_id": a.invoice_id,
                    "amount": a.amount,
                    "component_id": a.component_id,
                    "notes": a.notes,
                }
                for a in body.allocations
            ],
            recorded_by=str(current_user["user_id"]),
            reference_number=body.reference_number,
            notes=body.notes,
        )
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except InvoiceTerminalError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    except (PaymentAmountMismatchError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        )
 
    settled = sum(
        1 for r in alloc_results if r["new_invoice_status"] == "paid"
    )
 
    return MultiInvoicePaymentResponse(
        payment_id=payment.id,
        total_amount=payment.amount,
        receipt_number=payment.receipt_number,
        payment_channel=str(payment.payment_channel or body.payment_channel.value),
        allocations=[
            AllocationResultRow(
                invoice_id=r["invoice_id"],
                invoice_number=r["invoice_number"],
                amount_allocated=r["amount_allocated"],
                new_invoice_status=r["new_invoice_status"],
                new_balance_due=r["new_balance_due"],
            )
            for r in alloc_results
        ],
        total_invoices_settled=settled,
    )
 
 
# ════════════════════════════════════════════════════════════════════════════
# POST /payments/allocate/multi
# ════════════════════════════════════════════════════════════════════════════
 
@router.post(
    "/allocate/multi",
    response_model=MultiInvoicePaymentResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[_module, _accountant],
    summary=(
        "Allocate an existing payment across MULTIPLE invoices. "
        "Use when a single payment must cover several outstanding invoices."
    ),
    description=(
        "Unlike /payments/allocate (single invoice), this endpoint accepts "
        "a list of {invoice_id, amount} pairs. "
        "sum(amounts) must not exceed payment.unallocated_amount."
    ),
)
async def allocate_multi_invoice(
    body: MultiInvoiceAllocateRequest,
    current_user: CurrentUser,
    svc: Annotated[PaymentService, Depends(_svc)],
) -> MultiInvoicePaymentResponse:
    school_id = _sid(current_user)
 
    try:
        alloc_results = await svc.allocate_payment_to_multiple_invoices(
            school_id=school_id,
            payment_id=body.payment_id,
            allocations=[
                {
                    "invoice_id": a.invoice_id,
                    "amount": a.amount,
                    "component_id": a.component_id,
                    "notes": a.notes,
                }
                for a in body.allocations
            ],
        )
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except PaymentOverAllocationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        )
    except PaymentAmountMismatchError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        )
 
    # Fetch updated payment for response
    payment = await svc.payment_repo.get_payment(body.payment_id, school_id)
    settled = sum(
        1 for r in alloc_results if r["new_invoice_status"] == "paid"
    )
 
    return MultiInvoicePaymentResponse(
        payment_id=body.payment_id,
        total_amount=payment.amount if payment else sum(
            r["amount_allocated"] for r in alloc_results
        ),
        receipt_number=payment.receipt_number if payment else None,
        payment_channel=str(payment.payment_channel) if payment else "",
        allocations=[
            AllocationResultRow(
                invoice_id=r["invoice_id"],
                invoice_number=r["invoice_number"],
                amount_allocated=r["amount_allocated"],
                new_invoice_status=r["new_invoice_status"],
                new_balance_due=r["new_balance_due"],
            )
            for r in alloc_results
        ],
        total_invoices_settled=settled,
    )
 
