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
from app.modules.finance.schemas.base import BaseSchema

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ResourceNotFoundError
from app.dependencies.pagination import get_pagination_params
from app.db.session import get_db
from app.dependencies.auth import get_current_user, require_role
from app.dependencies.module_guard import require_module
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
from app.modules.finance.schemas.waiver import (
        FeeWaiverRequest,
        FeeWaiverResponse,
        InvoiceWaiverRecord,
    )
from app.modules.finance.services.fee_waiver_service import FeeWaiverService
from app.modules.finance.schemas.gst_invoice import GSTTaxInvoiceResponse
from app.modules.finance.services.gst_invoice_service import GSTInvoiceService
from app.modules.finance.schemas.invoice import (
        BulkSkippedStudent,
    )
from app.modules.finance.services.admission_invoice_service import (
    AdmissionInvoiceService,
)
 

router = APIRouter(prefix="/invoices", tags=["Finance — Invoices"])

DB: TypeAlias = Annotated[AsyncSession, Depends(get_db)]
CurrentUser: TypeAlias = Annotated[dict, Depends(get_current_user)]
_module = Depends(require_module("finance"))
_admin_or_accountant = Depends(require_role(["school_admin", "accountant"]))
_admin = Depends(require_role(["school_admin"]))
_accountant = Depends(require_role(["school_admin", "accountant"]))


def _svc(db: DB) -> InvoiceGenerationService:
    return InvoiceGenerationService(db)

def _waiver_svc(db: DB) -> FeeWaiverService:
    return FeeWaiverService(db)

def _sid(cu: CurrentUser) -> int:
    return cu["school_id"]

def _gst_svc(db: DB) -> GSTInvoiceService:
        return GSTInvoiceService(db)

def _admission_svc(db: DB) -> AdmissionInvoiceService:
        return AdmissionInvoiceService(db)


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

 

import datetime as dt
# ── Response schemas for these endpoints ─────────────────────────────────────
 
class AdmissionInvoiceRequest(BaseSchema):
    student_id: int
    fee_term_id: int
 
 
class AdmissionInvoiceResponse(BaseSchema):
    invoice_id: int
    invoice_number: str
    total_amount: Decimal
    balance_due: Decimal
    already_existed: bool
    student_id: int
    fee_term_id: int
    admission_date: dt.date | None = None
    term_start_date: dt.date | None = None
 
 
class AdmissionValidationResponse(BaseSchema):
    """Result of GET /invoices/validate-admission"""
    is_mid_year: bool
    admission_date: dt.date | None = None
    term_start_date: dt.date | None = None
    days_after_term_start: int | None = None
    recommendation: str
 
 
# ════════════════════════════════════════════════════════════════════════════
# POST /invoices/generate-admission
# ════════════════════════════════════════════════════════════════════════════
 
@router.post(
    "/generate-admission",
    response_model=AdmissionInvoiceResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[_module, _accountant],
    summary=(
        "Generate an invoice for a mid-year admission student. "
        "Includes ALL template components regardless of applicable_terms, "
        "because this is the student's first billing term."
    ),
    description=(
        "Use this instead of POST /invoices/generate when a student "
        "joined mid-year and needs an invoice that includes all components "
        "(including annual ones normally scoped to Term 1). "
        "Idempotent — returns existing invoice if already generated. "
        "Does NOT skip based on admission_date (unlike bulk generation). "
        "Use GET /invoices/validate-admission to check if a student "
        "qualifies as a mid-year admission before calling this endpoint."
    ),
)
async def generate_admission_invoice(
    body: AdmissionInvoiceRequest,
    current_user: CurrentUser,
    svc: Annotated[AdmissionInvoiceService, Depends(_svc)],
) -> AdmissionInvoiceResponse:
    try:
        result = await svc.generate_admission_invoice(
            school_id=_sid(current_user),
            student_id=body.student_id,
            fee_term_id=body.fee_term_id,
            requested_by=str(current_user["user_id"]),
        )
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
 
    return AdmissionInvoiceResponse(**result)
 
 
# ════════════════════════════════════════════════════════════════════════════
# GET /invoices/validate-admission
# ════════════════════════════════════════════════════════════════════════════
 
@router.get(
    "/validate-admission",
    response_model=AdmissionValidationResponse,
    dependencies=[_module, _accountant],
    summary=(
        "Check if a student qualifies as a mid-year admission for a given term. "
        "Returns a recommendation on which generation endpoint to use."
    ),
)
async def validate_admission(
    student_id: int,
    fee_term_id: int,
    current_user: CurrentUser,
    svc: Annotated[AdmissionInvoiceService, Depends(_svc)],
) -> AdmissionValidationResponse:
    result = await svc.validate_mid_year_student(
        school_id=_sid(current_user),
        student_id=student_id,
        fee_term_id=fee_term_id,
    )
    return AdmissionValidationResponse(**result)
 
# ════════════════════════════════════════════════════════════════════════════
# GET /invoices/{invoice_id}/tax-invoice
# ════════════════════════════════════════════════════════════════════════════
 
@router.get(
    "/{invoice_id}/tax-invoice",
    response_model=GSTTaxInvoiceResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[_module, _accountant],
    summary=(
        "Get GST-compliant Tax Invoice data for an invoice. "
        "Returns GSTIN, PAN, HSN/SAC codes, and CGST/SGST/IGST split per line."
    ),
    description=(
        "Read-only. Assembles the full Tax Invoice structure required for "
        "GST-registered schools. When is_gst_applicable=False (school has no GSTIN), "
        "the response still returns a valid structure but the frontend should "
        "render it as a plain fee receipt instead of a Tax Invoice. "
        "GSTIN and PAN are sourced from schools.configuration JSONB. "
        "HSN/SAC codes and GST type per line are snapshots from the time "
        "the invoice was generated — they do not change if fee_components "
        "are updated later."
    ),
)
async def get_tax_invoice(
    invoice_id: int,
    current_user: CurrentUser,
    svc: Annotated[GSTInvoiceService, Depends(_gst_svc)],
) -> GSTTaxInvoiceResponse:
    try:
        data = await svc.get_tax_invoice(
            invoice_id=invoice_id,
            school_id=_sid(current_user),
        )
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
 
    return GSTTaxInvoiceResponse(
        invoice_id=data["invoice_id"],
        school_id=data["school_id"],
        is_gst_applicable=data["is_gst_applicable"],
        gst_type_used=data["gst_type_used"],
        school_gst_info=data["school_gst_info"],
        invoice_header=data["invoice_header"],
        line_items=data["line_items"],
        totals=data["totals"],
    )
 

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

 
# ════════════════════════════════════════════════════════════════════════════
# POST /invoices/{invoice_id}/waive — Apply emergency waiver
# ════════════════════════════════════════════════════════════════════════════
 
@router.post(
    "/invoices/{invoice_id}/waive",
    response_model=FeeWaiverResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[_module, _admin],
    summary=(
        "Apply an emergency fee waiver to an outstanding invoice. "
        "Permanently reduces invoice.total_amount by waiver_amount."
    ),
    description=(
        "Admin-only. Distinct from discounts (which apply at generation time). "
        "Creates an audit record (invoice_waivers) with the approver, reason, "
        "and a snapshot of the invoice state before the waiver. "
        "If the waiver reduces balance_due to 0, the invoice status becomes 'paid'. "
        "Terminal invoices (paid/cancelled) cannot receive a waiver. "
        "Draft invoices must be issued first."
    ),
)
async def apply_waiver(
    invoice_id: int,
    body: FeeWaiverRequest,
    current_user: CurrentUser,
    svc: Annotated[FeeWaiverService, Depends(_svc)],
) -> FeeWaiverResponse:
    school_id = _sid(current_user)
 
    try:
        waiver, invoice = await svc.apply_waiver(
            school_id=school_id,
            invoice_id=invoice_id,
            waiver_amount=body.waiver_amount,
            waiver_reason=body.waiver_reason,
            approved_by=body.approved_by,
            created_by=str(current_user["user_id"]),
        )
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except InvoiceTerminalError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        )
 
    return FeeWaiverResponse(
        waiver_id=waiver.id,
        invoice_id=invoice_id,
        waiver_amount=waiver.waiver_amount,
        waiver_reason=waiver.waiver_reason,
        approved_by=str(body.approved_by),
        created_at=waiver.created_at,
        invoice_total_before=waiver.invoice_total_before,
        invoice_balance_before=waiver.invoice_balance_before,
        new_total_amount=Decimal(str(invoice.total_amount)),
        new_balance_due=Decimal(str(invoice.balance_due or "0")),
        new_invoice_status=invoice.status,
    )
 
 
# ════════════════════════════════════════════════════════════════════════════
# GET /invoices/{invoice_id}/waivers — List waivers for an invoice
# ════════════════════════════════════════════════════════════════════════════
 
@router.get(
    "/invoices/{invoice_id}/waivers",
    response_model=list[InvoiceWaiverRecord],
    dependencies=[_module, _accountant],
    summary="List all waivers applied to a specific invoice.",
)
async def list_invoice_waivers(
    invoice_id: int,
    current_user: CurrentUser,
    svc: Annotated[FeeWaiverService, Depends(_svc)],
) -> list[InvoiceWaiverRecord]:
    waivers = await svc.list_waivers_for_invoice(
        invoice_id=invoice_id,
        school_id=_sid(current_user),
    )
    return [InvoiceWaiverRecord.model_validate(w) for w in waivers]
 
 
# ════════════════════════════════════════════════════════════════════════════
# GET /waivers — School-level waiver report
# ════════════════════════════════════════════════════════════════════════════
 
@router.get(
    "/waivers",
    response_model=PaginatedResponse[InvoiceWaiverRecord],
    dependencies=[_module, _accountant],
    summary=(
        "List all fee waivers granted in a school. "
        "Used by concession report and principal audit."
    ),
)
async def list_school_waivers(
    current_user: CurrentUser,
    svc: Annotated[FeeWaiverService, Depends(_svc)],
    academic_year_id: int | None = Query(None),
    pagination: dict = Depends(get_pagination_params),
) -> PaginatedResponse[InvoiceWaiverRecord]:
    waivers = await svc.list_waivers_for_school(
        school_id=_sid(current_user),
        academic_year_id=academic_year_id,
        offset=pagination["offset"],
        limit=pagination["limit"],
    )
    return PaginatedResponse(
        total=len(waivers),
        limit=pagination["limit"],
        offset=pagination["offset"],
        items=[InvoiceWaiverRecord.model_validate(w) for w in waivers],
    )


"""
Gap 16 Router Patch — POST /invoices/generate-annual
"""
from pydantic import Field
from app.modules.finance.services.annual_invoice_service import AnnualInvoiceService

router = APIRouter(prefix="/invoices", tags=["Finance — Invoices"])

DB: TypeAlias = Annotated[AsyncSession, Depends(get_db)]
CurrentUser: TypeAlias = Annotated[dict, Depends(get_current_user)]




class AnnualInvoiceRequest(BaseSchema):
    """Body for POST /invoices/generate-annual"""
    student_id: int
    academic_year_id: int


class AnnualInvoiceResponse(BaseSchema):
    invoice_id: int
    invoice_number: str
    total_amount: Decimal
    balance_due: Decimal
    already_existed: bool
    student_id: int
    academic_year_id: int
    terms_included: list[int] = Field(
        default_factory=list,
        description="IDs of all fee_terms included in this annual invoice.",
    )


@router.post(
    "/generate-annual",
    response_model=AnnualInvoiceResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[_module, _accountant],
    summary=(
        "Generate a single composite annual invoice covering ALL fee terms. "
        "Requires payment_mode='annual_upfront' in school policy."
    ),
    description=(
        "Creates ONE invoice aggregating all template components for the year. "
        "applicable_terms restrictions are ignored — every component is charged once. "
        "fee_term_id=NULL on the invoice (covers all terms). "
        "Idempotent — returns existing invoice if already generated. "
        "Raises 422 if payment_mode is not 'annual_upfront'."
    ),
)
async def generate_annual_invoice(
    body: AnnualInvoiceRequest,
    current_user: CurrentUser,
    svc: Annotated[AnnualInvoiceService, Depends(_svc)],
) -> AnnualInvoiceResponse:
    try:
        result = await svc.generate_annual_invoice(
            school_id=_sid(current_user),
            student_id=body.student_id,
            academic_year_id=body.academic_year_id,
            requested_by=str(current_user["user_id"]),
        )
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    return AnnualInvoiceResponse(**result)