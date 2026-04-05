"""
Finance Module — Fee Waiver Schemas (Gap 10)
=============================================

FeeWaiverRequest      — Body for POST /invoices/{id}/waive
FeeWaiverResponse     — Result of waiver application
InvoiceWaiverRecord   — One waiver record (for list views)
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Annotated

from pydantic import Field, field_validator

from app.modules.finance.schemas.base import BaseSchema, PaginatedResponse


_PositiveMoney = Annotated[
    Decimal,
    Field(gt=Decimal("0"), max_digits=12, decimal_places=2),
]


class FeeWaiverRequest(BaseSchema):
    """
    Body for POST /invoices/{invoice_id}/waive

    Applies an emergency fee waiver to an outstanding invoice.
    Requires principal-level admin approval (admin role only).
    The waiver permanently reduces invoice.total_amount by waiver_amount.

    Distinct from discounts:
        Discounts are applied at invoice generation time.
        Waivers are applied to already-issued invoices as emergency adjustments.
    """
    waiver_amount: _PositiveMoney = Field(
        ...,
        description=(
            "Rupees to waive. Must be > 0 and <= invoice.balance_due. "
            "This permanently reduces the invoice total."
        ),
    )
    waiver_reason: str = Field(
        ...,
        max_length=1000,
        description=(
            "Mandatory reason for the waiver. Min 10 characters. "
            "e.g. 'Parent medical hardship — principal approved on 15-Mar-2026 "
            "ref: principal note PD/2026/0015'."
        ),
    )
    approved_by: str = Field(
        ...,
        min_length=1,
        description=(
            "UUID of the principal or admin who approved this waiver. "
            "Must be a valid user in this school."
        ),
    )

    @field_validator("waiver_reason")
    @classmethod
    def _validate_waiver_reason_length(cls, value: str) -> str:
        if len(value.strip()) < 10:
            raise ValueError("min_length")
        return value


class FeeWaiverResponse(BaseSchema):
    """
    Result of POST /invoices/{invoice_id}/waive.

    Shows what changed on the invoice and the waiver record created.
    """
    # Waiver record
    waiver_id: int
    invoice_id: int
    waiver_amount: Decimal
    waiver_reason: str
    approved_by: str | None = None
    created_at: dt.datetime

    # Invoice state before and after
    invoice_total_before: Decimal = Field(
        ...,
        description="invoice.total_amount BEFORE the waiver.",
    )
    invoice_balance_before: Decimal = Field(
        ...,
        description="invoice.balance_due BEFORE the waiver.",
    )
    new_total_amount: Decimal = Field(
        ...,
        description="invoice.total_amount AFTER the waiver.",
    )
    new_balance_due: Decimal = Field(
        ...,
        description="invoice.balance_due AFTER the waiver.",
    )
    new_invoice_status: str = Field(
        ...,
        description="Invoice status after waiver (may have transitioned to 'paid').",
    )


class InvoiceWaiverRecord(BaseSchema):
    """
    One waiver record — used in list views (invoice detail, school report).
    """
    id: int
    school_id: int
    invoice_id: int
    waiver_amount: Decimal
    waiver_reason: str
    approved_by: str | None = None
    invoice_total_before: Decimal
    invoice_balance_before: Decimal
    created_by: str | None = None
    created_at: dt.datetime
    updated_at: dt.datetime


# Convenience type
WaiverListPage = PaginatedResponse[InvoiceWaiverRecord]
