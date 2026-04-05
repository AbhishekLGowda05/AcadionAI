"""
Finance Module — Post-Dated Cheque (PDC) Schemas (Gap 6)
=========================================================

PDCRecordRequest     — Body for POST /payments/pdc
PDCClearRequest      — Body for POST /payments/{id}/clear-pdc
PDCPaymentResponse   — Single PDC payment response
PDCListResponse      — One row in the pending-clearance dashboard
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Annotated

from pydantic import Field, field_validator

from app.modules.finance.schemas.base import BaseSchema


_PositiveMoney = Annotated[
    Decimal,
    Field(gt=Decimal("0"), max_digits=12, decimal_places=2),
]


# ══════════════════════════════════════════════════════════════════════════════
# PDCRecordRequest
# ══════════════════════════════════════════════════════════════════════════════

class PDCRecordRequest(BaseSchema):
    """
    Body for POST /payments/pdc

    Records a post-dated cheque as received by the school.
    The invoice balance_due is NOT updated — money has not arrived.
    Status is set to 'pending_clearance'.

    When the cheque clears, call POST /payments/{id}/clear-pdc.
    If the cheque bounces, call POST /payments/{id}/reverse (Gap 2).
    """
    invoice_id: int = Field(
        ...,
        description="Invoice this PDC is intended to pay.",
    )
    student_id: int = Field(
        ...,
        description="Student the cheque is from.",
    )
    academic_year_id: int = Field(
        ...,
        description="Academic year for receipt sequence lookup on clearance.",
    )
    amount: _PositiveMoney = Field(
        ...,
        description="Cheque amount in rupees.",
    )
    cheque_number: str = Field(
        ...,
        min_length=1,
        max_length=50,
        description="Cheque number printed on the instrument.",
    )
    cheque_date: dt.date = Field(
        ...,
        description=(
            "Date printed on the cheque. May be today or a future date. "
            "This is the date the bank will honour the cheque."
        ),
    )
    bank_name: str | None = Field(
        None,
        max_length=100,
        description="Bank the cheque is drawn on (e.g. 'HDFC Bank, MG Road').",
    )
    notes: str | None = Field(None, max_length=500)

    @field_validator("cheque_date")
    @classmethod
    def cheque_date_not_too_old(cls, v: dt.date) -> dt.date:
        """Reject cheques dated more than 3 months in the past (likely stale)."""
        cutoff = dt.date.today() - dt.timedelta(days=90)
        if v < cutoff:
            raise ValueError(
                f"cheque_date {v} is more than 90 days in the past. "
                f"Cheques older than 3 months are typically not honoured by banks."
            )
        return v


# ══════════════════════════════════════════════════════════════════════════════
# PDCClearRequest
# ══════════════════════════════════════════════════════════════════════════════

class PDCClearRequest(BaseSchema):
    """
    Body for POST /payments/{payment_id}/clear-pdc

    Marks the PDC as cleared by the bank.
    This triggers the normal invoice.amount_paid update flow.
    """
    clearance_date: dt.date = Field(
        default_factory=dt.date.today,
        description=(
            "Date the bank cleared the cheque. "
            "Defaults to today. Cannot be in the future."
        ),
    )

    @field_validator("clearance_date")
    @classmethod
    def clearance_not_in_future(cls, v: dt.date) -> dt.date:
        if v > dt.date.today():
            raise ValueError(
                f"clearance_date {v} cannot be in the future. "
                f"The cheque must have already cleared."
            )
        return v


# ══════════════════════════════════════════════════════════════════════════════
# Response schemas
# ══════════════════════════════════════════════════════════════════════════════

class PDCPaymentResponse(BaseSchema):
    """
    Full response after recording or clearing a PDC.
    Extends the normal PaymentResponse with PDC-specific fields.
    """
    id: int
    school_id: int
    student_id: int | None
    amount: Decimal
    payment_date: dt.date
    method: str
    payment_channel: str | None
    status: str
    receipt_number: str | None = None
    reference_number: str | None = None

    # PDC-specific fields
    cheque_date: dt.date | None = None
    cheque_clearance_date: dt.date | None = None
    is_pending_clearance: bool = Field(
        False,
        description="True when status = 'pending_clearance'.",
    )
    is_post_dated: bool = Field(
        False,
        description="True when cheque_date is in the future.",
    )

    # Invoice impact (populated on clearance, null on initial record)
    invoice_id: int | None = Field(
        None,
        description=(
            "Invoice updated on clearance. "
            "NULL when just recorded (money not yet arrived)."
        ),
    )
    new_invoice_status: str | None = None
    new_balance_due: Decimal | None = None

    notes: str | None = None
    created_at: dt.datetime


class PDCListRow(BaseSchema):
    """
    One row in GET /payments/pending-clearance dashboard.
    Shows accountants which cheques are in hand and not yet deposited.
    """
    id: int
    school_id: int
    student_id: int | None
    amount: Decimal
    method: str
    reference_number: str | None = Field(
        None, description="Cheque number stored in reference_number column."
    )
    cheque_date: dt.date | None = None
    cheque_clearance_date: dt.date | None = None
    is_post_dated: bool
    days_until_cheque_date: int | None = Field(
        None,
        description=(
            "Positive = cheque date is N days in the future. "
            "0 = due today. Negative = overdue for deposit."
        ),
    )
    notes: str | None = None
    created_at: dt.datetime