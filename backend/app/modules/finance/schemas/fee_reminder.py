"""
Finance Module — Fee Reminder Schemas (Gap 12)
==============================================

FeeReminderSettingsCreate   — Body for POST/PUT /fee-reminders/settings
FeeReminderSettingsResponse — Settings record
FeeReminderLogResponse      — One reminder log entry (masked contact)
FeeReminderRunResponse      — Summary from manual trigger
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Annotated

from pydantic import Field, field_validator

from app.modules.finance.schemas.base import BaseSchema, PaginatedResponse


_NonNegMoney = Annotated[
    Decimal,
    Field(ge=Decimal("0.00"), max_digits=12, decimal_places=2),
]


class FeeReminderSettingsCreate(BaseSchema):
    """
    Body for POST /fee-reminders/settings (create or update).
    One config per school — upserted on school_id.
    """
    days_schedule: list[int] = Field(
        default=[3, 1, 0, -1, -3, -7],
        description=(
            "Days relative to invoice due_date. Positive=before, "
            "zero=on due date, negative=after (overdue). "
            "Example: [3, 1, 0, -1, -3] triggers 5 reminders per invoice."
        ),
    )
    channel: str = Field(
        default="whatsapp",
        description="whatsapp | sms | email | both",
    )
    min_balance_threshold: _NonNegMoney = Field(
        default=Decimal("500.00"),
        description="Minimum outstanding balance to trigger reminder. Default Rs500.",
    )
    is_active: bool = Field(
        default=True,
        description="Set to False to pause all reminders school-wide.",
    )
    academic_year_id: int | None = Field(
        None,
        description="NULL = apply to all active academic years.",
    )

    @field_validator("days_schedule")
    @classmethod
    def validate_schedule(cls, v: list[int]) -> list[int]:
        if not v:
            raise ValueError("days_schedule cannot be empty.")
        if len(v) > 20:
            raise ValueError("days_schedule cannot have more than 20 entries.")
        for d in v:
            if abs(d) > 365:
                raise ValueError(
                    f"days_schedule value {d} out of range (-365 to 365)."
                )
        return v

    @field_validator("channel")
    @classmethod
    def validate_channel(cls, v: str) -> str:
        valid = {"whatsapp", "sms", "email", "both"}
        if v not in valid:
            raise ValueError(f"channel must be one of {valid}.")
        return v


class FeeReminderSettingsResponse(BaseSchema):
    """Full reminder settings record."""
    id: int
    school_id: int
    days_schedule: list[int]
    channel: str
    min_balance_threshold: Decimal
    is_active: bool
    academic_year_id: int | None = None
    created_at: dt.datetime
    updated_at: dt.datetime


class FeeReminderLogResponse(BaseSchema):
    """
    One reminder log entry for the report endpoint.
    recipient_contact is masked (stored as ****1234) for privacy.
    """
    id: int
    school_id: int
    invoice_id: int
    student_id: int
    trigger_type: str
    trigger_label: str = Field(
        ...,
        description="Human-readable trigger label (e.g. '3 Days Before Due').",
    )
    channel: str
    status: str
    recipient_contact: str | None = Field(
        None,
        description="Masked contact (last 4 chars shown). e.g. '****1234'.",
    )
    message_id: str | None = None
    error_message: str | None = None
    balance_due_at_send: Decimal
    sent_date: dt.date
    sent_at: dt.datetime


class FeeReminderRunResponse(BaseSchema):
    """Summary returned by POST /fee-reminders/run (manual trigger)."""
    school_id: int
    as_of_date: dt.date
    academic_year_id: int
    total_invoices: int = Field(
        ...,
        description="Outstanding invoices matching the reminder schedule today.",
    )
    sent: int
    skipped: int = Field(
        ...,
        description="Reminders skipped (no parent contact found).",
    )
    failed: int = Field(
        ...,
        description="Reminders attempted but gateway returned an error.",
    )
    already_sent: int = Field(
        ...,
        description="Reminders already sent today (idempotency — not re-sent).",
    )