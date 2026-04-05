"""
Finance Module — Voucher Router
===================================
  GET    /expense-categories              — List categories
  POST   /expense-categories              — Create category
  PATCH  /expense-categories/{id}        — Update category
  DELETE /expense-categories/{id}        — Deactivate category

  GET    /expense-vouchers                — List vouchers
  GET    /expense-vouchers/pending-approval — Pending principal approval
  POST   /expense-vouchers               — Create voucher
  GET    /expense-vouchers/{id}          — Get voucher
  POST   /expense-vouchers/{id}/approve  — Principal approves
  POST   /expense-vouchers/{id}/reject   — Principal rejects
  GET    /expense-vouchers/{id}/pdf      — PDF download

  GET    /invoices/{id}/pdf              — Invoice PDF
  GET    /payments/{id}/receipt-pdf      — Receipt PDF
  POST   /invoices/bulk-pdf              — ZIP of multiple invoice PDFs

Fixes vs. previous version:
  1. DB: TypeAlias = ...  →  resolves "Variable not allowed in type expression" (Pylance)
  2. VoucherApproveRequest  →  does NOT exist; schema is ExpenseVoucherApproveRequest
     with action: Literal["approve","reject"] and notes field
  3. VoucherRejectRequest   →  does NOT exist; same schema handles both approve + reject
     BUT since the service has separate approve/reject methods, we keep separate endpoints
     and use ExpenseVoucherApproveRequest for both (action field ignored in each endpoint)
  4. ExpenseVoucherUpdate   →  does NOT exist in schemas file; removed from imports
  5. from app.modules.finance.schemas import ...  →  flat import path is wrong
     Correct: from app.modules.finance.schemas.voucher import ...
  6. from app.dependencies.pagination import ...  →  correct path kept
"""

from __future__ import annotations

from typing import Annotated, Literal, TypeAlias

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import DuplicateResourceError, ResourceNotFoundError
from app.db.session import get_db
from app.dependencies.auth import get_current_user, require_role
from app.dependencies.module_guard import require_module
from app.dependencies.pagination import get_pagination_params
from app.infrastructure.storage_client import get_storage_client
from app.modules.finance.schemas.base import PaginatedResponse
from app.modules.finance.schemas.voucher import (
    ExpenseCategoryCreate,
    ExpenseCategoryResponse,
    ExpenseCategoryUpdate,
    ExpenseVoucherApproveRequest,   # FIX: replaces VoucherApproveRequest + VoucherRejectRequest
    ExpenseVoucherCreate,
    ExpenseVoucherResponse,
    # ExpenseVoucherUpdate     ← does NOT exist in schemas — removed
    # VoucherApproveRequest    ← does NOT exist in schemas — removed
    # VoucherRejectRequest     ← does NOT exist in schemas — removed
)
from app.modules.finance.services.pdf_service import PDFService
from app.modules.finance.services.voucher_service import VoucherService

router = APIRouter(tags=["Finance — Vouchers & PDFs"])

# ---------------------------------------------------------------------------
# Type aliases — TypeAlias fixes Pylance "Variable not allowed in type expression"
# ---------------------------------------------------------------------------
CurrentUser: TypeAlias = Annotated[dict, Depends(get_current_user)]
DB: TypeAlias = Annotated[AsyncSession, Depends(get_db)]

_module = Depends(require_module("finance"))
_admin_or_accountant = Depends(require_role(["school_admin", "accountant"]))
_admin = Depends(require_role(["school_admin"]))


def _vsvc(db: DB) -> VoucherService:
    return VoucherService(db)


def _pdfsvc(
    db: DB,
    storage: Annotated[object, Depends(get_storage_client)],
) -> PDFService:
    return PDFService(db, storage)


def _sid(cu: CurrentUser) -> int:
    return cu["school_id"]


# ===========================================================================
# Expense Categories
# ===========================================================================

@router.get(
    "/expense-categories",
    response_model=PaginatedResponse[ExpenseCategoryResponse],
    dependencies=[_module, _admin_or_accountant],
    summary="List expense categories",
)
async def list_expense_categories(
    current_user: CurrentUser,
    svc: Annotated[VoucherService, Depends(_vsvc)],
    pagination: Annotated[dict, Depends(get_pagination_params)],
    is_active: bool | None = Query(True),
) -> PaginatedResponse[ExpenseCategoryResponse]:
    items, total = await svc.list_categories(
        _sid(current_user),
        is_active=is_active,
        offset=pagination["offset"],
        limit=pagination["limit"],
    )
    return PaginatedResponse(
        total=total,
        limit=pagination["limit"],
        offset=pagination["offset"],
        items=[ExpenseCategoryResponse.model_validate(c) for c in items],
    )


@router.post(
    "/expense-categories",
    response_model=ExpenseCategoryResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[_module, _admin],
    summary="Create an expense category",
)
async def create_expense_category(
    body: ExpenseCategoryCreate,
    current_user: CurrentUser,
    svc: Annotated[VoucherService, Depends(_vsvc)],
) -> ExpenseCategoryResponse:
    try:
        cat = await svc.create_category(_sid(current_user), body.model_dump())
    except DuplicateResourceError as e:
        raise HTTPException(status_code=409, detail=str(e))
    return ExpenseCategoryResponse.model_validate(cat)


@router.patch(
    "/expense-categories/{category_id}",
    response_model=ExpenseCategoryResponse,
    dependencies=[_module, _admin],
    summary="Update an expense category",
)
async def update_expense_category(
    category_id: int,
    body: ExpenseCategoryUpdate,
    current_user: CurrentUser,
    svc: Annotated[VoucherService, Depends(_vsvc)],
) -> ExpenseCategoryResponse:
    try:
        cat = await svc.update_category(
            category_id, _sid(current_user), body.model_dump(exclude_unset=True)
        )
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return ExpenseCategoryResponse.model_validate(cat)


@router.delete(
    "/expense-categories/{category_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    dependencies=[_module, _admin],
    summary="Deactivate an expense category",
)
async def deactivate_expense_category(
    category_id: int,
    current_user: CurrentUser,
    svc: Annotated[VoucherService, Depends(_vsvc)],
) -> None:
    try:
        await svc.deactivate_category(category_id, _sid(current_user))
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


# ===========================================================================
# Expense Vouchers
# ===========================================================================

@router.get(
    "/expense-vouchers",
    response_model=PaginatedResponse[ExpenseVoucherResponse],
    dependencies=[_module, _admin_or_accountant],
    summary="List expense vouchers",
)
async def list_expense_vouchers(
    current_user: CurrentUser,
    svc: Annotated[VoucherService, Depends(_vsvc)],
    pagination: Annotated[dict, Depends(get_pagination_params)],
    academic_year_id: int | None = Query(None),
    status_filter: str | None = Query(None, alias="status"),
    category_id: int | None = Query(None),
    date_from: str | None = Query(None),
    date_to: str | None = Query(None),
) -> PaginatedResponse[ExpenseVoucherResponse]:
    from datetime import date as date_type

    school_id = _sid(current_user)
    df = date_type.fromisoformat(date_from) if date_from else None
    dt_val = date_type.fromisoformat(date_to) if date_to else None

    items, total = await svc.list_vouchers(
        school_id,
        academic_year_id=academic_year_id,
        status=status_filter,
        category_id=category_id,
        date_from=df,
        date_to=dt_val,
        offset=pagination["offset"],
        limit=pagination["limit"],
    )
    return PaginatedResponse(
        total=total,
        limit=pagination["limit"],
        offset=pagination["offset"],
        items=[ExpenseVoucherResponse.model_validate(v) for v in items],
    )


@router.get(
    "/expense-vouchers/pending-approval",
    response_model=PaginatedResponse[ExpenseVoucherResponse],
    dependencies=[_module, _admin],
    summary="List vouchers pending principal approval",
)
async def list_pending_vouchers(
    current_user: CurrentUser,
    svc: Annotated[VoucherService, Depends(_vsvc)],
    pagination: Annotated[dict, Depends(get_pagination_params)],
    academic_year_id: int | None = Query(None),
) -> PaginatedResponse[ExpenseVoucherResponse]:
    items, total = await svc.list_pending_for_principal(
        _sid(current_user),
        academic_year_id=academic_year_id,
        offset=pagination["offset"],
        limit=pagination["limit"],
    )
    return PaginatedResponse(
        total=total,
        limit=pagination["limit"],
        offset=pagination["offset"],
        items=[ExpenseVoucherResponse.model_validate(v) for v in items],
    )


@router.post(
    "/expense-vouchers",
    response_model=ExpenseVoucherResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[_module, _admin_or_accountant],
    summary="Create an expense voucher (status=pending, FCM push to principal)",
)
async def create_expense_voucher(
    body: ExpenseVoucherCreate,
    current_user: CurrentUser,
    svc: Annotated[VoucherService, Depends(_vsvc)],
) -> ExpenseVoucherResponse:
    school_id = _sid(current_user)
    user_id = str(current_user["user_id"])
    try:
        voucher = await svc.create_voucher(
            school_id=school_id,
            academic_year_id=body.academic_year_id,
            data=body.model_dump(exclude={"academic_year_id"}),
            created_by=user_id,
        )
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return ExpenseVoucherResponse.model_validate(voucher)


@router.get(
    "/expense-vouchers/{voucher_id}",
    response_model=ExpenseVoucherResponse,
    dependencies=[_module, _admin_or_accountant],
    summary="Get an expense voucher",
)
async def get_expense_voucher(
    voucher_id: int,
    current_user: CurrentUser,
    svc: Annotated[VoucherService, Depends(_vsvc)],
) -> ExpenseVoucherResponse:
    try:
        v = await svc.get_voucher(voucher_id, _sid(current_user))
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return ExpenseVoucherResponse.model_validate(v)


# ===========================================================================
# Approval Actions
#
# ExpenseVoucherApproveRequest (the ONLY approval schema that exists):
#   action: Literal["approve", "reject"]
#   notes: str | None  (required when action='reject' — enforced by model_validator)
#
# We keep two separate endpoints (/approve and /reject) for API clarity,
# but both accept ExpenseVoucherApproveRequest.
# The action field value is validated by the schema's model_validator.
# ===========================================================================

@router.post(
    "/expense-vouchers/{voucher_id}/approve",
    response_model=ExpenseVoucherResponse,
    dependencies=[_module, _admin],
    summary="Principal approves an expense voucher",
)
async def approve_voucher(
    voucher_id: int,
    body: ExpenseVoucherApproveRequest,   # FIX: was VoucherApproveRequest (doesn't exist)
    current_user: CurrentUser,
    svc: Annotated[VoucherService, Depends(_vsvc)],
) -> ExpenseVoucherResponse:
    """
    ExpenseVoucherApproveRequest:
      action: Literal["approve", "reject"]  — send "approve" for this endpoint
      notes: str | None                     — optional for approval
    """
    user_id = str(current_user["user_id"])
    try:
        v = await svc.approve_voucher(
            voucher_id=voucher_id,
            school_id=_sid(current_user),
            approved_by=user_id,
            approval_notes=body.notes,      # FIX: schema field is `notes` (not approval_notes)
        )
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))
    return ExpenseVoucherResponse.model_validate(v)


@router.post(
    "/expense-vouchers/{voucher_id}/reject",
    response_model=ExpenseVoucherResponse,
    dependencies=[_module, _admin],
    summary="Principal rejects an expense voucher",
)
async def reject_voucher(
    voucher_id: int,
    body: ExpenseVoucherApproveRequest,   # FIX: was VoucherRejectRequest (doesn't exist)
    current_user: CurrentUser,
    svc: Annotated[VoucherService, Depends(_vsvc)],
) -> ExpenseVoucherResponse:
    """
    ExpenseVoucherApproveRequest:
      action: Literal["approve", "reject"]  — send "reject" for this endpoint
      notes: str | None                     — REQUIRED for rejection (enforced by model_validator)
    """
    user_id = str(current_user["user_id"])
    try:
        v = await svc.reject_voucher(
            voucher_id=voucher_id,
            school_id=_sid(current_user),
            rejected_by=user_id,
            rejection_notes=body.notes,     # FIX: schema field is `notes` (not rejection_notes)
        )
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))
    return ExpenseVoucherResponse.model_validate(v)


# ===========================================================================
# PDF Downloads
# ===========================================================================

@router.get(
    "/expense-vouchers/{voucher_id}/pdf",
    summary="Download expense voucher PDF (always regenerated — reflects current approval status)",
    dependencies=[_module, _admin_or_accountant],
)
async def get_voucher_pdf(
    voucher_id: int,
    current_user: CurrentUser,
    pdf_svc: Annotated[PDFService, Depends(_pdfsvc)],
    academic_year_label: str = Query(..., description="e.g. '2025-26'"),
) -> dict:
    try:
        url = await pdf_svc.get_voucher_pdf_url(
            voucher_id=voucher_id,
            school_id=_sid(current_user),
            academic_year_label=academic_year_label,
        )
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return {"pdf_url": url, "expires_in_seconds": 3600}


@router.get(
    "/invoices/{invoice_id}/pdf",
    summary="Download invoice PDF (R2 cached — regenerated if invalidated)",
    dependencies=[_module, _admin_or_accountant],
)
async def get_invoice_pdf(
    invoice_id: int,
    current_user: CurrentUser,
    pdf_svc: Annotated[PDFService, Depends(_pdfsvc)],
    academic_year_label: str = Query(..., description="e.g. '2025-26'"),
) -> dict:
    try:
        url = await pdf_svc.get_invoice_pdf_url(
            invoice_id=invoice_id,
            school_id=_sid(current_user),
            academic_year_label=academic_year_label,
        )
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    return {"pdf_url": url, "expires_in_seconds": 3600}


@router.get(
    "/payments/{payment_id}/receipt-pdf",
    summary="Download payment receipt PDF (cash_at_school only)",
    dependencies=[_module, _admin_or_accountant],
)
async def get_receipt_pdf(
    payment_id: int,
    current_user: CurrentUser,
    pdf_svc: Annotated[PDFService, Depends(_pdfsvc)],
    academic_year_label: str = Query(..., description="e.g. '2025-26'"),
) -> dict:
    try:
        url = await pdf_svc.get_receipt_pdf_url(
            payment_id=payment_id,
            school_id=_sid(current_user),
            academic_year_label=academic_year_label,
        )
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    return {"pdf_url": url, "expires_in_seconds": 3600}


@router.post(
    "/invoices/bulk-pdf",
    summary="Generate ZIP of multiple invoice PDFs",
    dependencies=[_module, _admin_or_accountant],
)
async def bulk_invoice_pdf(
    current_user: CurrentUser,
    pdf_svc: Annotated[PDFService, Depends(_pdfsvc)],
    invoice_ids: list[int] = Query(..., description="Invoice IDs to include"),
    academic_year_label: str = Query(..., description="e.g. '2025-26'"),
) -> dict:
    school_id = _sid(current_user)
    zip_bytes = await pdf_svc.bulk_generate_invoice_pdfs(
        invoice_ids=invoice_ids,
        school_id=school_id,
        academic_year_label=academic_year_label,
    )
    return {"size_bytes": len(zip_bytes), "invoice_count": len(invoice_ids)}