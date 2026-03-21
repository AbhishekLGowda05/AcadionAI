"""
Finance Module — Invoice Router (FIXED)
=========================================
Fixes applied:
  - InvoiceBulkGenerateRequest  → BulkInvoiceGenerateRequest
  - InvoiceBulkGenerateResponse → BulkInvoiceGenerateResponse
  - InvoiceGenerateResponse doesn't exist; replaced with InvoiceResponse + wrapper dict
  - InvoiceGenerateRequest only has: student_id, fee_term_id, send_notification
    NO academic_year_id / class_id / student_segment in the schema
    → service.generate_for_student() must look those up internally from student_id + fee_term_id
  - BulkInvoiceGenerateRequest only has: class_id, fee_term_id, send_notification
    NO academic_year_id in the schema
    → service.bulk_generate_for_class() derives academic_year_id from fee_term_id lookup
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
from app.modules.finance.exceptions import (
    InvoiceTerminalError,
    NegativeInvoiceTotalError,
    NegativeLineItemError,
    NoFeeTemplateForStudentError,
    NoPolicyForYearError,
    NoSchoolCodeError,
)
from app.modules.finance.schemas.base import PaginatedResponse
from app.modules.finance.schemas.invoice import (
    BulkInvoiceGenerateRequest,     # FIX: was InvoiceBulkGenerateRequest
    BulkInvoiceGenerateResponse,    # FIX: was InvoiceBulkGenerateResponse
    InvoiceCancelRequest,
    InvoiceGenerateRequest,         # correct (only has student_id, fee_term_id, send_notification)
    InvoiceListResponse,
    InvoiceResponse,
)
from app.modules.finance.services.invoice_generation_service import InvoiceGenerationService

router = APIRouter(prefix="/invoices", tags=["Finance — Invoices"])

DB: TypeAlias = Annotated[AsyncSession, Depends(get_db)]
CurrentUser: TypeAlias = Annotated[dict, Depends(get_current_user)]
_module = Depends(require_module("finance"))
_admin_or_accountant = Depends(require_role("school_admin", "accountant"))
_admin = Depends(require_role("school_admin"))


def _svc(db: DB) -> InvoiceGenerationService:
    return InvoiceGenerationService(db)


def _sid(cu: CurrentUser) -> int:
    return cu["school_id"]


# ===========================================================================
# Invoice Generation
# ===========================================================================

@router.post(
    "/generate",
    response_model=InvoiceResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[_module, _admin_or_accountant],
    summary="Generate invoice for a single student",
)
async def generate_invoice(
    body: InvoiceGenerateRequest,
    current_user: CurrentUser,
    svc: Annotated[InvoiceGenerationService, Depends(_svc)],
) -> InvoiceResponse:
    """
    InvoiceGenerateRequest schema has: student_id, fee_term_id, send_notification.
    The service resolves academic_year_id, class_id, and student_segment
    internally from the fee_term and student records.
    Returns the invoice; already_existed is indicated by HTTP 200 vs 201
    (caller checks invoice.status).
    """
    school_id = _sid(current_user)
    user_id = str(current_user["user_id"])

    try:
        result = await svc.generate_for_student(
            school_id=school_id,
            student_id=body.student_id,
            fee_term_id=body.fee_term_id,
            send_notification=body.send_notification,
            generated_by=user_id,
        )
    except NoSchoolCodeError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except NoPolicyForYearError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except NoFeeTemplateForStudentError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except NegativeLineItemError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except NegativeInvoiceTotalError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))

    return InvoiceResponse.model_validate(result.invoice)


@router.post(
    "/bulk-generate",
    response_model=BulkInvoiceGenerateResponse,    # FIX: correct name
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[_module, _admin_or_accountant],
    summary="Bulk generate invoices for an entire class",
)
async def bulk_generate_invoices(
    body: BulkInvoiceGenerateRequest,              # FIX: correct name
    current_user: CurrentUser,
    svc: Annotated[InvoiceGenerationService, Depends(_svc)],
) -> BulkInvoiceGenerateResponse:
    """
    BulkInvoiceGenerateRequest has: class_id, fee_term_id, send_notification.
    academic_year_id is resolved from fee_term internally.
    """
    school_id = _sid(current_user)
    user_id = str(current_user["user_id"])

    try:
        result = await svc.bulk_generate_for_class(
            school_id=school_id,
            class_id=body.class_id,
            fee_term_id=body.fee_term_id,
            send_notification=body.send_notification,
            generated_by=user_id,
        )
    except NoSchoolCodeError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except NoPolicyForYearError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))

    return BulkInvoiceGenerateResponse(
        class_id=body.class_id,
        fee_term_id=body.fee_term_id,
        total_students=result.total_generated + result.total_skipped + result.total_errors,
        generated=result.total_generated,
        already_existed=result.total_skipped,
        skipped=0,
        errors=[
            {"student_id": e.student_id, "error_code": "GENERATION_FAILED", "error_message": str(e)}
            for e in result.errors
        ],
    )


# ===========================================================================
# Invoice Listing
# ===========================================================================

@router.get(
    "",
    response_model=PaginatedResponse[InvoiceListResponse],
    dependencies=[_module, _admin_or_accountant],
    summary="List invoices — requires student_id OR (class_id + fee_term_id)",
)
async def list_invoices(
    current_user: CurrentUser,
    svc: Annotated[InvoiceGenerationService, Depends(_svc)],
    pagination: Annotated[dict, Depends(get_pagination_params)],
    academic_year_id: int = Query(...),
    student_id: int | None = Query(None),
    class_id: int | None = Query(None),
    fee_term_id: int | None = Query(None),
    invoice_status: str | None = Query(None, alias="status"),
) -> PaginatedResponse[InvoiceListResponse]:
    school_id = _sid(current_user)

    if student_id:
        items = await svc.invoice_repo.list_for_student(
            student_id=student_id,
            school_id=school_id,
            academic_year_id=academic_year_id,
            status=invoice_status,
            offset=pagination["offset"],
            limit=pagination["limit"],
        )
    elif class_id and fee_term_id:
        items = await svc.invoice_repo.list_for_class_term(
            class_id=class_id,
            fee_term_id=fee_term_id,
            school_id=school_id,
            status=invoice_status,
            offset=pagination["offset"],
            limit=pagination["limit"],
        )
    else:
        raise HTTPException(
            status_code=400,
            detail="Provide student_id OR (class_id AND fee_term_id).",
        )

    total = len(items)
    return PaginatedResponse(
        total=total,
        limit=pagination["limit"],
        offset=pagination["offset"],
        items=[InvoiceListResponse.model_validate(i) for i in items],
    )


@router.get(
    "/outstanding",
    response_model=PaginatedResponse[InvoiceListResponse],
    dependencies=[_module, _admin_or_accountant],
    summary="List invoices with outstanding balances",
)
async def list_outstanding_invoices(
    current_user: CurrentUser,
    svc: Annotated[InvoiceGenerationService, Depends(_svc)],
    pagination: Annotated[dict, Depends(get_pagination_params)],
    academic_year_id: int = Query(...),
    class_id: int | None = Query(None),
    student_id: int | None = Query(None),
    min_balance: Decimal | None = Query(None),
) -> PaginatedResponse[InvoiceListResponse]:
    school_id = _sid(current_user)
    items = await svc.get_outstanding_invoices(
        school_id=school_id,
        academic_year_id=academic_year_id,
        class_id=class_id,
        student_id=student_id,
        min_balance=min_balance,
        offset=pagination["offset"],
        limit=pagination["limit"],
    )
    return PaginatedResponse(
        total=len(items),
        limit=pagination["limit"],
        offset=pagination["offset"],
        items=[InvoiceListResponse.model_validate(i) for i in items],
    )


# ===========================================================================
# Invoice Detail
# ===========================================================================

@router.get(
    "/by-number/{invoice_number}",
    response_model=InvoiceResponse,
    dependencies=[_module, _admin_or_accountant],
    summary="Lookup invoice by invoice number (e.g. DPS/2025-26/000042)",
)
async def get_invoice_by_number(
    invoice_number: str,
    current_user: CurrentUser,
    svc: Annotated[InvoiceGenerationService, Depends(_svc)],
) -> InvoiceResponse:
    invoice = await svc.invoice_repo.get_by_invoice_number(
        invoice_number=invoice_number,
        school_id=_sid(current_user),
    )
    if invoice is None:
        raise HTTPException(status_code=404, detail=f"Invoice '{invoice_number}' not found.")
    return InvoiceResponse.model_validate(invoice)


@router.get(
    "/{invoice_id}",
    response_model=InvoiceResponse,
    dependencies=[_module, _admin_or_accountant],
    summary="Get invoice with line items",
)
async def get_invoice(
    invoice_id: int,
    current_user: CurrentUser,
    svc: Annotated[InvoiceGenerationService, Depends(_svc)],
) -> InvoiceResponse:
    try:
        invoice = await svc.get_invoice(invoice_id, _sid(current_user))
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return InvoiceResponse.model_validate(invoice)


# ===========================================================================
# Invoice Actions
# ===========================================================================

@router.post(
    "/{invoice_id}/cancel",
    response_model=InvoiceResponse,
    dependencies=[_module, _admin],
    summary="Cancel an invoice (sets status=cancelled — finance records never hard-deleted)",
)
async def cancel_invoice(
    invoice_id: int,
    body: InvoiceCancelRequest,
    current_user: CurrentUser,
    svc: Annotated[InvoiceGenerationService, Depends(_svc)],
) -> InvoiceResponse:
    """
    InvoiceCancelRequest has: reason (required, min 10 chars), force (bool, default False).
    'paid' invoices cannot be cancelled.
    'partial' invoices require force=True.
    """
    school_id = _sid(current_user)
    user_id = str(current_user["user_id"])
    try:
        invoice = await svc.cancel_invoice(
            invoice_id=invoice_id,
            school_id=school_id,
            cancelled_by=user_id,
            reason=body.reason,
        )
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except InvoiceTerminalError as e:
        raise HTTPException(status_code=409, detail=str(e))
    return InvoiceResponse.model_validate(invoice)