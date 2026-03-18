"""
Finance Module — Late Fee Schemas
====================================

Covers:
    LateFeeLogResponse  — Computed late fee entry (pending / applied / waived)
    LateFeeWaiveRequest — Accountant waives a pending late fee

Lifecycle:
    Nightly cron inserts pending rows → accountant reviews → Apply or Waive.
    applied: invoice.late_fee_applied and invoice.total_amount are updated.
    waived:  invoice totals are NOT changed. Reason is mandatory for audit.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from pydantic import Field

from app.modules.finance.enums import LateFeeLogStatus
from app.modules.finance.schemas.base import BaseSchema


class LateFeeLogResponse(BaseSchema):
    """
    One computed late fee entry.
    Nightly cron creates one row per overdue invoice per day (idempotent).
    """
    id: int
    school_id: int
    invoice_id: int
    computation_date: dt.date
    days_overdue: int
    computed_amount: Decimal  = Field(description="Amount computed before any waiver or cap")
    applied_amount: Decimal   = Field(description="Amount actually added to invoice. 0 until status='applied'")
    is_waived: bool
    waived_amount: Decimal
    waiver_reason: str | None
    status: LateFeeLogStatus
    created_at: dt.datetime
    # Denormalised — populated via join
    invoice_number: str | None = None
    student_name: str | None   = None
    due_date: dt.date | None   = None
    class_name: str | None     = None


class LateFeeWaiveRequest(BaseSchema):
    """
    Waive a pending late fee entry.
    Waiver reason is mandatory for audit compliance.
    """
    waiver_reason: str = Field(
        ..., min_length=10, max_length=500,
        description="Mandatory reason. e.g. 'System outage during due date — school's error'.",
    )