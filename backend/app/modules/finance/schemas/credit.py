"""
Finance Module — Student Credit Ledger Schemas
================================================

CreditEntryCreate         — Body for POST /students/{id}/credits
CreditApplyRequest        — Body for POST /students/{id}/credits/apply
CreditEntryResponse       — Single ledger entry (credit or debit)
CreditBalanceResponse     — Current balance summary for one student
CreditBalanceReportRow    — One row in the school-wide credit balance report
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Literal

from pydantic import Field, field_validator

from app.modules.finance.schemas.base import BaseSchema, PaginatedResponse


# ══════════════════════════════════════════════════════════════════════════════
# Request schemas
# ══════════════════════════════════════════════════════════════════════════════

class CreditEntryCreate(BaseSchema):
    """
    Body for POST /students/{student_id}/credits

    Admin/accountant records an advance payment or manual credit.
    """
    academic_year_id: int = Field(
        ...,
        description="Academic year this credit belongs to.",
    )
    amount: Decimal = Field(
        ...,
        description="Rupee amount to add to the credit balance. Must be > 0.",
    )
    reason: str = Field(
        ...,
        max_length=500,
        description=(
            "Mandatory description. e.g. 'Advance payment for 2025-26 received "
            "on 01-Apr-2025 via NEFT UTR12345'. Min 10 characters."
        ),
    )
    reference_payment_id: int | None = Field(
        None,
        description=(
            "Optional: ID of the Payment record that generated this surplus. "
            "Set when transferring an overpayment to the credit balance."
        ),
    )

    @field_validator("amount")
    @classmethod
    def validate_amount(cls, v: Decimal) -> Decimal:
        if v <= Decimal("0"):
            raise ValueError("amount must be greater than 0")
        if v.as_tuple().exponent < -2:
            raise ValueError("amount supports at most 2 decimal places")
        return v

    @field_validator("reason")
    @classmethod
    def validate_reason_min_length(cls, v: str) -> str:
        if len(v) < 10:
            raise ValueError("min_length")
        return v


class CreditApplyRequest(BaseSchema):
    """
    Body for POST /students/{student_id}/credits/apply

    Admin/accountant manually applies available credit to an outstanding invoice.
    Used when the invoice was generated before the credit was added
    (so auto-apply during generation did not fire).
    """
    academic_year_id: int = Field(
        ...,
        description="Academic year scope for the credit balance lookup.",
    )
    invoice_id: int = Field(
        ...,
        description="The outstanding invoice to apply credit to.",
    )


# ══════════════════════════════════════════════════════════════════════════════
# Response schemas
# ══════════════════════════════════════════════════════════════════════════════

class CreditEntryResponse(BaseSchema):
    """
    One ledger entry returned from the credit history endpoint.
    """
    id: int
    school_id: int
    student_id: int
    academic_year_id: int
    entry_type: Literal["credit", "debit"]
    amount: Decimal
    reference_invoice_id: int | None = None
    reference_payment_id: int | None = None
    reason: str
    created_by: str | None = None
    created_at: dt.datetime
    updated_at: dt.datetime


class CreditBalanceResponse(BaseSchema):
    """
    Current credit balance for one student in one academic year.
    """
    student_id: int
    school_id: int
    academic_year_id: int
    balance: Decimal = Field(
        ...,
        description="Available credit balance in rupees. Always >= 0.",
    )


class CreditApplyResponse(BaseSchema):
    """
    Result of applying credit to an invoice (manual or auto).
    """
    invoice_id: int
    invoice_number: str
    credit_applied: Decimal = Field(
        ...,
        description="Rupees of credit that were applied to this invoice.",
    )
    new_balance_due: Decimal = Field(
        ...,
        description="Invoice's remaining balance_due after credit application.",
    )
    new_invoice_status: str = Field(
        ...,
        description="Invoice status after credit application (paid | partial | issued).",
    )
    remaining_credit_balance: Decimal = Field(
        ...,
        description="Student's remaining credit balance after this application.",
    )


class CreditBalanceReportRow(BaseSchema):
    """
    One row in the school-wide Credit Balance Report.
    Lists every student with a positive credit balance.
    """
    student_id: int
    credit_total: Decimal = Field(..., description="Total credits ever added.")
    debit_total: Decimal = Field(..., description="Total credits consumed.")
    balance: Decimal = Field(..., description="Available balance (credit - debit).")


# ── Convenience type for the paginated history endpoint ───────────────────────
CreditHistoryPage = PaginatedResponse[CreditEntryResponse]
