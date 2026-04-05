"""
Finance Module — Fee Certificate Router (Gap 3)
================================================
Endpoints:
    GET /invoices/fee-certificate/{student_id}
        Generate (or return cached) fee certificate for a student.
        Used by parents for 80C income tax filing.

    GET /invoices/fee-certificates
        Admin list: all certificates issued for a school+year.

These endpoints are deliberately placed under the /invoices prefix
(rather than a new /certificates prefix) to keep related fee document
endpoints grouped together in the API surface.

Registration:
    In your finance router registration, include this router.
    The existing invoice_router.py uses prefix="/invoices".
    Add these endpoints to it OR register this file separately
    with the same prefix.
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
from app.modules.finance.schemas.fee_certificate import (
    FeeCertificateListRow,
    FeeCertificateResponse,
    InvoiceBreakdownRowResponse,
)
from app.modules.finance.services.fee_certificate_service import (
    FeeCertificateService,
)

router = APIRouter(tags=["Finance — Fee Certificates"])

# ── Dependency aliases ────────────────────────────────────────────────────────
DB: TypeAlias = Annotated[AsyncSession, Depends(get_db)]
CurrentUser: TypeAlias = Annotated[dict, Depends(get_current_user)]

_module = Depends(require_module("finance"))
_accountant = Depends(require_role(["school_admin", "accountant"]))
_admin = Depends(require_role(["school_admin"]))


def _svc(db: DB) -> FeeCertificateService:
    return FeeCertificateService(db)


def _sid(cu: CurrentUser) -> int:
    return cu["school_id"]


# ════════════════════════════════════════════════════════════════════════════
# GET /invoices/fee-certificate/{student_id}
# ════════════════════════════════════════════════════════════════════════════

@router.get(
    "/invoices/fee-certificate/{student_id}",
    response_model=FeeCertificateResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[_module, _accountant],
    summary=(
        "Generate (or return cached) fee certificate for Section 80C income tax filing. "
        "Shows tuition fees paid in the academic year."
    ),
    description=(
        "Returns all data needed to render the fee certificate PDF. "
        "The certificate is cached — if no invoice has changed since the last "
        "generation it is returned instantly without regeneration. "
        "If any invoice was updated, the certificate is regenerated automatically."
    ),
)
async def get_fee_certificate(
    student_id: int,
    current_user: CurrentUser,
    svc: Annotated[FeeCertificateService, Depends(_svc)],
    academic_year_id: int = Query(
        ...,
        description="Academic year for the certificate (e.g. the ID for '2025-2026').",
    ),
) -> FeeCertificateResponse:
    try:
        cert_data = await svc.generate_or_refresh(
            school_id=_sid(current_user),
            student_id=student_id,
            academic_year_id=academic_year_id,
            requested_by=str(current_user["user_id"]),
        )
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        )

    return FeeCertificateResponse(
        certificate_number=cert_data.certificate_number,
        issued_on=cert_data.issued_on,
        school_name=cert_data.school_name,
        school_address=cert_data.school_address,
        school_city=cert_data.school_city,
        school_state=cert_data.school_state,
        gstin=cert_data.gstin,
        pan=cert_data.pan,
        registration_number=cert_data.registration_number,
        logo_url=cert_data.logo_url,
        student_name=cert_data.student_name,
        admission_number=cert_data.admission_number,
        grade_level=cert_data.grade_level,
        section=cert_data.section,
        academic_year_label=cert_data.academic_year_label,
        tuition_amount_billed=cert_data.tuition_amount_billed,
        total_fees_billed=cert_data.total_fees_billed,
        total_fees_paid=cert_data.total_fees_paid,
        outstanding_balance=cert_data.outstanding_balance,
        declaration_text=cert_data.declaration_text,
        invoice_breakdown=[
            InvoiceBreakdownRowResponse(
                invoice_number=row.invoice_number,
                due_date=row.due_date,
                status=row.status,
                total_amount=row.total_amount,
                amount_paid=row.amount_paid,
                balance_due=row.balance_due,
                tuition_amount=row.tuition_amount,
            )
            for row in cert_data.invoice_breakdown
        ],
        certificate_log_id=cert_data.certificate_log_id,
    )


# ════════════════════════════════════════════════════════════════════════════
# GET /invoices/fee-certificates  (admin list)
# ════════════════════════════════════════════════════════════════════════════

@router.get(
    "/invoices/fee-certificates",
    response_model=PaginatedResponse[FeeCertificateListRow],
    status_code=status.HTTP_200_OK,
    dependencies=[_module, _accountant],
    summary="List all fee certificates issued for a school+year (admin view).",
)
async def list_fee_certificates(
    current_user: CurrentUser,
    svc: Annotated[FeeCertificateService, Depends(_svc)],
    academic_year_id: int = Query(
        ...,
        description="Academic year to list certificates for.",
    ),
    pagination: dict = Depends(get_pagination_params),
) -> PaginatedResponse[FeeCertificateListRow]:
    items = await svc.list_certificates(
        school_id=_sid(current_user),
        academic_year_id=academic_year_id,
        offset=pagination["offset"],
        limit=pagination["limit"],
    )
    return PaginatedResponse(
        total=len(items),
        limit=pagination["limit"],
        offset=pagination["offset"],
        items=[FeeCertificateListRow.model_validate(i) for i in items],
    )
