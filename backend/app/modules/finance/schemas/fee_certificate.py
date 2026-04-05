"""
Finance Module — Fee Certificate Schemas (Gap 3)
=================================================

InvoiceBreakdownRowResponse   — One invoice line in the certificate body
FeeCertificateResponse        — Full certificate data returned to client
FeeCertificateListRow         — One row in the admin certificate list
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Literal

from pydantic import Field

from app.modules.finance.schemas.base import BaseSchema, PaginatedResponse


class InvoiceBreakdownRowResponse(BaseSchema):
    """One invoice's contribution shown in the certificate body."""
    invoice_number: str
    due_date: dt.date
    status: str
    total_amount: Decimal
    amount_paid: Decimal
    balance_due: Decimal
    tuition_amount: Decimal = Field(
        ...,
        description="Tuition component amount billed in this invoice.",
    )


class FeeCertificateResponse(BaseSchema):
    """
    All data needed to render the fee certificate PDF.

    Returned by:
        GET /invoices/fee-certificate/{student_id}?academic_year_id=X

    The frontend or PDFService uses this to render the certificate.

    Notes on 80C compliance:
        - Section 80C allows deduction of tuition_amount_billed
          (not hostel, transport, or lab fees).
        - total_fees_paid is included for reference but is NOT
          the 80C-deductible amount.
        - The declaration_text contains the required legal language.
    """
    # Certificate identity
    certificate_number: str = Field(
        ...,
        description="e.g. CERT/2025-26/000001. Unique per school+year+sequence.",
    )
    issued_on: dt.date

    # School details
    school_name: str
    school_address: str | None = None
    school_city: str | None = None
    school_state: str | None = None
    gstin: str | None = Field(
        None,
        description="School's GSTIN. Stored in schools.configuration->>'gstin'.",
    )
    pan: str | None = Field(
        None,
        description="School's PAN. Stored in schools.configuration->>'pan'.",
    )
    registration_number: str | None = None
    logo_url: str | None = None

    # Student details
    student_name: str
    admission_number: str | None = None
    grade_level: int | None = None
    section: str | None = None

    # Academic year
    academic_year_label: str = Field(
        ...,
        description="e.g. '2025-2026'",
    )

    # Financial summary (all Decimal → serialised as str per BaseSchema config)
    tuition_amount_billed: Decimal = Field(
        ...,
        description=(
            "Section 80C deductible amount. "
            "Sum of invoice_items.amount for component_type='tuition' "
            "across all non-cancelled invoices."
        ),
    )
    total_fees_billed: Decimal = Field(
        ...,
        description="Total fees billed (all components, non-cancelled invoices).",
    )
    total_fees_paid: Decimal = Field(
        ...,
        description="Total fees paid so far (sum of amount_paid).",
    )
    outstanding_balance: Decimal = Field(
        ...,
        description="total_fees_billed - total_fees_paid. Zero if fully paid.",
    )

    # Legal declaration
    declaration_text: str = Field(
        ...,
        description="Mandatory declaration for income tax certificate validity.",
    )

    # Per-invoice breakdown
    invoice_breakdown: list[InvoiceBreakdownRowResponse] = Field(
        default_factory=list,
        description="One row per invoice (term-wise breakdown).",
    )

    # Internal reference
    certificate_log_id: int | None = Field(
        None,
        description="ID of the fee_certificate_logs row. Used for PDF endpoint.",
    )


class FeeCertificateListRow(BaseSchema):
    """One row in the admin list of all certificates issued this year."""
    id: int
    student_id: int
    academic_year_id: int
    certificate_number: str
    tuition_amount_billed: Decimal
    total_fees_billed: Decimal
    total_fees_paid: Decimal
    r2_pdf_key: str | None = None
    generated_by: str | None = None
    generated_at: dt.datetime
    updated_at: dt.datetime


# Convenience alias
FeeCertificateListPage = PaginatedResponse[FeeCertificateListRow]