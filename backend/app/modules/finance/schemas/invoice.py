"""
Finance Module — Invoice Schemas
=================================

Covers:
    InvoiceGenerateRequest          — Single student invoice generation
    BulkInvoiceGenerateRequest      — Bulk generation for a whole class
    BulkInvoiceGenerateResponse     — Per-student result summary
    InvoiceGenerationError          — Per-student error in a bulk run
    InvoiceItemResponse             — One line item on an invoice
    InvoiceAppliedDiscountResponse  — Discount audit record on an invoice
    InvoiceResponse                 — Full invoice with nested items
    InvoiceListResponse             — Lightweight invoice for list views
    InvoiceCancelRequest            — Cancel an invoice (admin only)

Critical invariants:
    balance_due  — DB GENERATED ALWAYS (total_amount - amount_paid).
                   Read-only in responses. NEVER accepted as input.
                   After any amount_paid change, caller must:
                   await session.refresh(invoice, ['balance_due'])

    invoice_number — Server-generated. Never accepted as input.

    idempotency_key — Server-generated: "{school_id}:{student_id}:{fee_term_id}".
                      Unique partial index on DB. Guards against concurrent duplicates.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from pydantic import Field

from app.modules.finance.enums import InvoiceStatus
from app.modules.finance.schemas.base import BaseSchema
from typing import Literal


# ══════════════════════════════════════════════════════════════════════════════
# Invoice Generation Requests
# ══════════════════════════════════════════════════════════════════════════════

class InvoiceGenerateRequest(BaseSchema):
    """
    Generate a single invoice for one student for a specific billing term.

    Idempotent: if an invoice already exists for (school_id, student_id, fee_term_id),
    the service returns the existing one with already_existed=True.
    No duplicate is created.
    """
    student_id: int
    fee_term_id: int
    send_notification: bool = Field(
        True,
        description="True = sends FCM push + SMS to parent's registered contact after generation.",
    )


class BulkInvoiceGenerateRequest(BaseSchema):
    """
    Trigger invoice generation for ALL active students in a class.

    Each student is processed in a DB savepoint — one failure does NOT abort others.
    Returns a complete summary including per-student errors.
    """
    class_id: int
    fee_term_id: int
    send_notification: bool = Field(True)


class InvoiceGenerationError(BaseSchema):
    """Per-student error detail from a bulk generation run."""
    student_id: int
    student_name: str | None  = None
    admission_number: str | None = None
    error_code: str
    error_message: str


class BulkInvoiceGenerateResponse(BaseSchema):
    """
    Result summary of a bulk invoice generation run.
    errors being non-empty means some students were not invoiced.
    skipped means students with no valid template assignment were silently skipped.
    """
    class_id: int
    fee_term_id: int
    total_students: int
    generated: int       = Field(description="New invoices created this run")
    already_existed: int = Field(description="Idempotency hits — invoices that already existed")
    skipped: int         = Field(description="Students skipped (no template / assignment found)")
    errors: list[InvoiceGenerationError] = Field(default_factory=list)
    skipped_details: list[BulkSkippedStudent] = Field(
        default_factory=list,
        description=(
            "Details of each skipped student. "
            "Use reason codes to take follow-up action. "
            "ALREADY_EXISTS entries have existing_invoice_id set. "
            "BEFORE_ADMISSION entries indicate mid-year admissions."
        ),
    )


# ══════════════════════════════════════════════════════════════════════════════
# Invoice Response Shapes
# ══════════════════════════════════════════════════════════════════════════════

class InvoiceItemResponse(BaseSchema):
    """One line item on an invoice — one row per fee component."""
    id: int
    component_id: int | None
    description: str
    component_name_snapshot: str | None  = Field(
        None,
        description="Snapshot of component name at generation time. "
                    "Preserved if component is later renamed.",
    )
    base_amount: Decimal
    gst_rate: Decimal        = Field(description="GST % snapshot at generation time")
    gst_amount: Decimal      = Field(description="₹ GST on this line")
    total_amount: Decimal    = Field(description="base_amount + gst_amount (pre-discount)")
    discount_amount: Decimal = Field(description="Component-scope discount on this line")
    net_amount: Decimal      = Field(description="total_amount − discount_amount = what appears on invoice")


class InvoiceAppliedDiscountResponse(BaseSchema):
    """Audit record of one discount applied during invoice generation."""
    id: int
    discount_id: int
    amount_deducted: Decimal
    created_at: dt.datetime
    # Denormalised
    discount_name: str | None  = None
    discount_type: str | None  = None
    discount_scope: str | None = None


class InvoiceResponse(BaseSchema):
    """
    Full invoice including all line items and applied discounts.

    balance_due is the DB-computed column (total_amount − amount_paid).
    It is always accurate as of the last recorded payment.
    """
    id: int
    school_id: int
    student_id: int
    academic_year_id: int
    fee_term_id: int | None

    invoice_number: str
    status: InvoiceStatus
    issue_date: dt.date
    due_date: dt.date

    # Financial summary
    subtotal: Decimal           = Field(description="Sum of base_amount across all items (pre-GST, pre-discount)")
    discount_total: Decimal     = Field(description="Total discount applied (component + template scope)")
    tax_total: Decimal          = Field(description="Sum of gst_amount across all items")
    fine_amount: Decimal        = Field(description="Non-late-fee fines (legacy; usually 0.00)")
    late_fee_applied: Decimal   = Field(description="Total late fee added to this invoice by LateFeeService")
    total_amount: Decimal       = Field(description="subtotal + tax_total − discount_total + late_fee_applied")
    amount_paid: Decimal        = Field(description="Sum of all payment allocations for this invoice")
    balance_due: Decimal        = Field(description="COMPUTED: total_amount − amount_paid. Read-only.")

    # Metadata
    segment: str | None
    idempotency_key: str | None
    pdf_r2_key: str | None
    pdf_generated_at: dt.datetime | None
    scholarship_ref: str | None
    notes: str | None
    created_at: dt.datetime
    updated_at: dt.datetime

    # Nested (always loaded with invoice)
    items: list[InvoiceItemResponse] = Field(default_factory=list)
    applied_discounts: list[InvoiceAppliedDiscountResponse] = Field(default_factory=list)

    # Denormalised for display — populated via join
    student_name: str | None       = None
    admission_number: str | None   = None
    class_name: str | None         = None
    fee_term_name: str | None      = None
    academic_year_name: str | None = None


class InvoiceListResponse(BaseSchema):
    """
    Lightweight invoice for list/paginated views.
    No nested items — use InvoiceResponse for the detail view.
    """
    id: int
    school_id: int
    student_id: int
    invoice_number: str
    status: InvoiceStatus
    issue_date: dt.date
    due_date: dt.date
    total_amount: Decimal
    amount_paid: Decimal
    balance_due: Decimal
    late_fee_applied: Decimal
    fee_term_id: int | None
    segment: str | None
    pdf_r2_key: str | None
    created_at: dt.datetime
    # Denormalised
    student_name: str | None     = None
    admission_number: str | None = None
    class_name: str | None       = None
    fee_term_name: str | None    = None


# ══════════════════════════════════════════════════════════════════════════════
# Invoice Actions
# ══════════════════════════════════════════════════════════════════════════════

class InvoiceCancelRequest(BaseSchema):
    """
    Cancel a draft or issued invoice.

    Service-level restrictions:
        'paid'    → cannot be cancelled (raise InvoiceAlreadyPaidError).
        'partial' → requires force=True (payments must be refunded separately).
        Only admin / super_admin role may cancel.
    """
    reason: str = Field(
        ..., min_length=10, max_length=500,
        description="Mandatory cancellation reason for audit trail.",
    )
    force: bool = Field(
        False,
        description="Set True to cancel a partially-paid invoice. "
                    "Payments are NOT automatically refunded — handle separately.",
    )

 
BulkSkipReason = Literal["ALREADY_EXISTS", "BEFORE_ADMISSION"]
"""
Reason codes for skipped students in bulk invoice generation.
 
ALREADY_EXISTS   — Invoice for this student+term already exists.
                   The existing invoice is returned (idempotency).
BEFORE_ADMISSION — The fee term started before the student's admission_date.
                   Admin should use POST /invoices/generate-admission for
                   mid-year admission students.
"""

 
class BulkSkippedStudent(BaseSchema):
    """
    One student that was skipped during bulk invoice generation.
 
    Included in BulkInvoiceGenerateResponse.skipped_details.
    The frontend can use this to show the admin which students were
    skipped and why, and provide a call-to-action (e.g. a button to
    use generate-admission for BEFORE_ADMISSION students).
    """
    student_id: int
    reason: BulkSkipReason = Field(
        ...,
        description="Machine-readable skip reason.",
    )
    reason_detail: str = Field(
        ...,
        description=(
            "Human-readable explanation. "
            "e.g. 'Fee term starts 2025-07-01, student admitted 2025-11-01. "
            "Use POST /invoices/generate-admission for this student.'"
        ),
    )
    existing_invoice_id: int | None = Field(
        None,
        description=(
            "Set for ALREADY_EXISTS: the ID of the existing invoice. "
            "NULL for BEFORE_ADMISSION."
        ),
    )