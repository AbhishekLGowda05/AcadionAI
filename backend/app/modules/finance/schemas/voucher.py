"""
Finance Module — Expense Voucher Schemas
==========================================

Covers:
    ExpenseCategory             — Cost centre definitions (Transport, Admin, etc.)
    VoucherNumberSequenceResponse — Current state of voucher counter
    ExpenseVoucher              — Daily expense with async principal approval

Approval flow (non-blocking):
    Accountant creates voucher → funds disbursed immediately → status='pending'
    Principal receives FCM push → reviews → approves or rejects (post-facto).
    Rejected vouchers are immutable after rejection.

Voucher number format: EXP/2025-26/000042 (server-generated — never in request body).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import Field, model_validator

from app.modules.finance.enums import ExpenseVoucherStatus, TallyVoucherType
from app.modules.finance.schemas.base import BaseSchema


MoneyAmount = Annotated[
    Decimal,
    Field(gt=Decimal("0"), max_digits=12, decimal_places=2),
]

_PAYMENT_METHOD = Literal["cash", "upi", "neft", "rtgs", "cheque", "dd", "card", "other"]


# ══════════════════════════════════════════════════════════════════════════════
# ExpenseCategory
# ══════════════════════════════════════════════════════════════════════════════

class ExpenseCategoryCreate(BaseSchema):
    """
    Create an expense category (cost centre).
    tally_ledger_name must match the exact ledger in the school's Tally company.
    """
    name: str                     = Field(..., min_length=1, max_length=100)
    description: str | None       = Field(None, max_length=500)
    tally_ledger_name: str | None = Field(None, max_length=100,
                                          description="Exact Tally ledger e.g. 'Transport Expenses'")


class ExpenseCategoryUpdate(BaseSchema):
    name: str | None              = Field(None, min_length=1, max_length=100)
    description: str | None       = None
    tally_ledger_name: str | None = None
    is_active: bool | None        = None


class ExpenseCategoryResponse(BaseSchema):
    id: int
    school_id: int
    name: str
    description: str | None
    tally_ledger_name: str | None
    is_active: bool
    created_at: dt.datetime


# ══════════════════════════════════════════════════════════════════════════════
# VoucherNumberSequence
# ══════════════════════════════════════════════════════════════════════════════

class VoucherNumberSequenceResponse(BaseSchema):
    """Current state of the voucher number counter."""
    id: int
    school_id: int
    academic_year_id: int
    prefix: str
    last_sequence: int
    updated_at: dt.datetime


# ══════════════════════════════════════════════════════════════════════════════
# ExpenseVoucher
# ══════════════════════════════════════════════════════════════════════════════

class ExpenseVoucherCreate(BaseSchema):
    """
    Create an expense voucher.

    Funds may be disbursed immediately.  The principal is notified via FCM
    for async (post-facto) approval.  voucher_number is server-generated.
    """
    academic_year_id: int
    title: str                           = Field(..., min_length=1, max_length=255)
    description: str | None              = Field(None, max_length=1000)
    category_id: int
    amount: MoneyAmount
    payment_method: _PAYMENT_METHOD
    payment_date: dt.date                = Field(default_factory=dt.date.today)
    payee_name: str | None               = Field(None, max_length=255,
                                                 description="Vendor / employee who received the payment.")
    reference_number: str | None         = Field(None, max_length=100,
                                                 description="Cheque no / UTR / UPI ref.")
    tally_voucher_type: TallyVoucherType = Field(TallyVoucherType.PAYMENT)
    is_tally_reportable: bool            = Field(True)


class ExpenseVoucherApproveRequest(BaseSchema):
    """
    Approve or reject a voucher.
    Only admin / super_admin may call this endpoint.
    notes is required when action='reject'.
    """
    action: Literal["approve", "reject"]
    notes: str | None = Field(None, max_length=500,
                              description="Required when action='reject'. Optional for approval.")

    @model_validator(mode="after")
    def notes_required_on_reject(self) -> "ExpenseVoucherApproveRequest":
        if self.action == "reject" and not self.notes:
            raise ValueError("notes (rejection reason) is required when action='reject'")
        return self


class ExpenseVoucherResponse(BaseSchema):
    id: int
    school_id: int
    academic_year_id: int
    voucher_number: str
    title: str
    description: str | None
    category_id: int
    amount: Decimal
    payment_method: str
    payment_date: dt.date
    payee_name: str | None
    reference_number: str | None
    receipt_r2_key: str | None
    tally_voucher_type: TallyVoucherType
    is_tally_reportable: bool
    status: ExpenseVoucherStatus
    approved_at: dt.datetime | None
    approval_notes: str | None
    created_at: dt.datetime
    updated_at: dt.datetime
    # Denormalised
    category_name: str | None    = None
    created_by_name: str | None  = None
    approved_by_name: str | None = None