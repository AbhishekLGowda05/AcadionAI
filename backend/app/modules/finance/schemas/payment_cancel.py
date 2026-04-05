"""
Finance Module — Receipt Cancellation Schemas (Gap 9)
======================================================

PaymentCancelRequest  — Body for POST /payments/{id}/cancel
PaymentCancelResponse — Result of cancellation (extends PaymentVoidResponse)

Distinction from Gap 2 PaymentReverseRequest:
    Gap 2 reverse: any payment type (cheque, NEFT, Razorpay), void_type='reversal'
    Gap 9 cancel:  cash_at_school payments with receipt_number only,
                   void_type='cancellation', validated at service layer.

The reason field has the same 10-char minimum — cancellations must always
have a documented reason for the audit trail and receipt book report.
"""

from __future__ import annotations

from decimal import Decimal

from pydantic import Field, field_validator

from app.modules.finance.schemas.base import BaseSchema
from app.modules.finance.schemas.payment import (
    AllocationReversalRow,
)


class PaymentCancelRequest(BaseSchema):
    """
    Body for POST /payments/{payment_id}/cancel

    Cancel a cash receipt that was entered with the wrong amount.
    The receipt_number is retained in the sequence — no gap-filling.
    The cancelled record shows void_type='cancellation' in the receipt
    book report (displayed with a CANCELLED watermark on the PDF).

    Only valid for payments with a receipt_number (cash_at_school channel).
    For cheque bounce / NEFT reversal, use POST /payments/{id}/reverse.
    """
    reason: str = Field(
        ...,
        max_length=1000,
        description=(
            "Mandatory reason for cancelling this receipt. Min 10 characters. "
            "e.g. 'Wrong amount entered: Rs5000 instead of Rs4500. "
            "Re-entering correct amount as new receipt.'."
        ),
    )

    @field_validator("reason")
    @classmethod
    def validate_reason_min_length(cls, v: str) -> str:
        if len(v) < 10:
            raise ValueError("min_length")
        return v


class PaymentCancelResponse(BaseSchema):
    """
    Result of POST /payments/{payment_id}/cancel.

    Mirrors PaymentVoidResponse (Gap 2) but with:
        void_type = 'cancellation'
        receipt_number = preserved (not NULL — sequential integrity maintained)
    """
    payment_id: int
    receipt_number: str | None = Field(
        None,
        description=(
            "The original receipt number. Retained in the sequence. "
            "Shows as CANCELLED in receipt book report. Never reused."
        ),
    )
    amount: Decimal
    void_reason: str
    void_type: str = Field(
        "cancellation",
        description="Always 'cancellation' for this endpoint.",
    )
    total_reversed: Decimal = Field(
        ...,
        description="Total rupees de-applied from the invoice.",
    )
    reversed_allocations: list[AllocationReversalRow] = Field(
        default_factory=list,
    )
    invoices_affected: list[int] = Field(default_factory=list)
