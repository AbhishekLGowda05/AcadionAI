"""
Gap 5 additions to app/modules/finance/schemas/payment.py
==========================================================
ADD these classes to the existing schemas/payment.py file.
Do NOT replace anything — these are purely additive.

Gap 5: Multi-Invoice Payment
------------------------------
A parent pays Rs15,000 in one NEFT transfer against 3 outstanding invoices
(Term 1 Rs5000, Term 2 Rs5000, Term 3 Rs5000).

Current limitation: OfflinePaymentCreate.invoice_id is a single int.
Fix: New MultiInvoiceOfflinePaymentCreate with a list of InvoiceAllocation.

Also fixes: PartialPaymentAllocateRequest only allocated within a single
invoice. New MultiInvoiceAllocateRequest allocates across invoices.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Annotated

from pydantic import Field, field_validator, model_validator

from app.modules.finance.enums import PaymentChannel
from app.modules.finance.schemas.base import BaseSchema


# ── Re-use the same money type as existing payment schemas ────────────────────
_MoneyAmount = Annotated[
    Decimal,
    Field(gt=Decimal("0"), max_digits=12, decimal_places=2),
]

_MoneyAmountNonNeg = Annotated[
    Decimal,
    Field(ge=Decimal("0.00"), max_digits=12, decimal_places=2),
]

_PAISA_TOLERANCE = Decimal("0.01")   # 1 paisa — rounding tolerance for sum checks


# ══════════════════════════════════════════════════════════════════════════════
# InvoiceAllocation — one invoice's share within a multi-invoice payment
# ══════════════════════════════════════════════════════════════════════════════

class InvoiceAllocation(BaseSchema):
    """
    One invoice's share within a multi-invoice payment.

    Used in:
        MultiInvoiceOfflinePaymentCreate.allocations
        MultiInvoiceAllocateRequest.allocations
    """
    invoice_id: int = Field(
        ...,
        description="Invoice to allocate part of the payment to.",
    )
    amount: _MoneyAmount = Field(
        ...,
        description="Rupee amount to allocate to this invoice. Must be > 0.",
    )
    component_id: int | None = Field(
        None,
        description=(
            "Optional. Set when school_choice partial allocation mode is active "
            "and the accountant wants to specify per-component allocation."
        ),
    )
    notes: str | None = Field(
        None,
        max_length=500,
        description="Optional note for this allocation line.",
    )


# ══════════════════════════════════════════════════════════════════════════════
# MultiInvoiceOfflinePaymentCreate
# ══════════════════════════════════════════════════════════════════════════════

class MultiInvoiceOfflinePaymentCreate(BaseSchema):
    """
    Record ONE offline payment that covers MULTIPLE invoices.

    Example: Parent sends Rs15,000 NEFT. School applies:
        - Rs5,000 → Invoice Term 1
        - Rs5,000 → Invoice Term 2
        - Rs5,000 → Invoice Term 3

    Validation rules (enforced by schema and service):
        1. sum(allocations[*].amount) must equal total_amount (within 1 paisa).
        2. At least 2 allocations required (use OfflinePaymentCreate for 1 invoice).
        3. payment_channel must NOT be online_razorpay.
        4. All allocations must reference invoices from the same school (enforced by service).

    Returns:
        One Payment record + N PaymentAllocation records.
        Receipt number generated only for cash_at_school channel.
    """
    student_id: int = Field(
        ...,
        description="Student the payment is for. All invoices must belong to this student.",
    )
    academic_year_id: int = Field(
        ...,
        description="Academic year for receipt book sequence lookup.",
    )
    total_amount: _MoneyAmount = Field(
        ...,
        description=(
            "Total payment amount in rupees. "
            "Must equal sum(allocations[*].amount) within 1 paisa."
        ),
    )
    payment_channel: PaymentChannel = Field(
        ...,
        description="Must not be online_razorpay — use Razorpay flow for online payments.",
    )
    method: str = Field(
        ...,
        max_length=50,
        description="e.g. 'neft', 'cash', 'cheque', 'upi'.",
    )
    payment_date: dt.date = Field(default_factory=dt.date.today)
    reference_number: str | None = Field(
        None,
        max_length=100,
        description="UTR / cheque number / UPI ref.",
    )
    notes: str | None = Field(None, max_length=500)
    allocations: list[InvoiceAllocation] = Field(
        ...,
        min_length=2,
        description=(
            "List of invoice-amount pairs. Min 2 entries. "
            "Sum of amounts must equal total_amount."
        ),
    )

    @field_validator("payment_channel")
    @classmethod
    def reject_online_razorpay(cls, v: PaymentChannel) -> PaymentChannel:
        if v == PaymentChannel.ONLINE_RAZORPAY:
            raise ValueError(
                "payment_channel='online_razorpay' is not valid for offline payments."
            )
        return v

    @model_validator(mode="after")
    def allocations_sum_must_match_total(self) -> "MultiInvoiceOfflinePaymentCreate":
        alloc_sum = sum(a.amount for a in self.allocations)
        diff = abs(alloc_sum - self.total_amount)
        if diff > _PAISA_TOLERANCE:
            raise ValueError(
                f"Sum of allocations ({alloc_sum}) does not match "
                f"total_amount ({self.total_amount}). "
                f"Difference: {diff}. Maximum tolerance: {_PAISA_TOLERANCE}."
            )
        return self

    @model_validator(mode="after")
    def no_duplicate_invoice_ids(self) -> "MultiInvoiceOfflinePaymentCreate":
        ids = [a.invoice_id for a in self.allocations]
        if len(ids) != len(set(ids)):
            raise ValueError(
                "Duplicate invoice_id in allocations. "
                "Each invoice can appear at most once per payment."
            )
        return self


# ══════════════════════════════════════════════════════════════════════════════
# MultiInvoiceAllocateRequest
# ══════════════════════════════════════════════════════════════════════════════

class MultiInvoiceAllocateRequest(BaseSchema):
    """
    Allocate an existing payment across MULTIPLE invoices.

    This replaces the single-invoice PartialPaymentAllocateRequest for
    cases where one payment must be spread across many invoices.

    The existing PartialPaymentAllocateRequest (single invoice_id) is kept
    unchanged for backward compatibility. This is the multi-invoice variant.

    Validation:
        1. sum(allocations[*].amount) <= payment.amount (service enforces)
        2. No duplicate invoice_ids
        3. Each allocation.amount <= invoice.balance_due (service enforces)
    """
    payment_id: int = Field(
        ...,
        description="Existing Payment to allocate.",
    )
    allocations: list[InvoiceAllocation] = Field(
        ...,
        min_length=1,
        description=(
            "One or more invoice-amount pairs. "
            "Sum must not exceed payment.unallocated_amount."
        ),
    )

    @model_validator(mode="after")
    def no_duplicate_invoice_ids(self) -> "MultiInvoiceAllocateRequest":
        ids = [a.invoice_id for a in self.allocations]
        if len(ids) != len(set(ids)):
            raise ValueError(
                "Duplicate invoice_id in allocations. "
                "Each invoice can appear at most once."
            )
        return self


# ══════════════════════════════════════════════════════════════════════════════
# MultiInvoicePaymentResponse
# ══════════════════════════════════════════════════════════════════════════════

class AllocationResultRow(BaseSchema):
    """
    Result for one allocation within a multi-invoice payment.
    Returned in MultiInvoicePaymentResponse.allocations.
    """
    invoice_id: int
    invoice_number: str
    amount_allocated: Decimal
    new_invoice_status: str
    new_balance_due: Decimal


class MultiInvoicePaymentResponse(BaseSchema):
    """
    Response for POST /payments/offline/multi and POST /payments/allocate/multi.

    Shows the payment record plus per-invoice allocation outcomes.
    """
    payment_id: int
    total_amount: Decimal
    receipt_number: str | None = Field(
        None,
        description="Set for cash_at_school payments. Null for NEFT/cheque/UPI.",
    )
    payment_channel: str
    allocations: list[AllocationResultRow] = Field(
        default_factory=list,
        description="One entry per invoice allocated.",
    )
    total_invoices_settled: int = Field(
        0,
        description="Number of invoices whose balance_due reached 0 (status=paid).",
    )