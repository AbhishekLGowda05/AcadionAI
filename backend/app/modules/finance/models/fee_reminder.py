"""
Finance Module — Fee Reminder Models (Gap 12)
==============================================
Tables:
    school_fee_reminder_settings  — per-school reminder config
    fee_reminder_logs             — append-only send log

Design notes:
    FeeReminderLog is append-only — never updated, never deleted.
    A 'failed' log row is retried by creating a new row.
    Idempotency: UNIQUE on (invoice_id, trigger_type, sent_date).

    FeeReminderSettings has a UNIQUE on school_id — one config per school.
    Upsert pattern: create if missing, update if present.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import List

from sqlalchemy import (
    ARRAY,
    BigInteger,
    Boolean,
    Column,
    Date,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID

from app.core.mixins import SchoolIsolatedMixin, TimestampMixin
from app.db.base import Base


class FeeReminderSettings(Base, SchoolIsolatedMixin, TimestampMixin):
    """
    Per-school configuration for automated fee reminders.
    One row per school (UNIQUE on school_id).

    days_schedule: list of integers representing days relative to due_date.
        Positive = days BEFORE due (early reminder).
        Zero     = on due date.
        Negative = days AFTER due (overdue).
        Example: [3, 1, 0, -1, -3, -7]
    """

    __tablename__ = "school_fee_reminder_settings"

    id: int = Column(BigInteger, primary_key=True, autoincrement=True)

    # school_id from SchoolIsolatedMixin + UNIQUE via DB constraint

    days_schedule: List[int] = Column(
        ARRAY(Integer),
        nullable=False,
        server_default="{3,1,0,-1,-3,-7}",
        comment="Days relative to invoice due_date. Positive=before, negative=after.",
    )
    channel: str = Column(
        String(20),
        nullable=False,
        server_default="whatsapp",
        comment="whatsapp | sms | email | both",
    )
    min_balance_threshold: Decimal = Column(
        Numeric(12, 2),
        nullable=False,
        server_default="500.00",
        comment="Minimum outstanding balance to trigger a reminder.",
    )
    is_active: bool = Column(
        Boolean,
        nullable=False,
        server_default="true",
    )
    academic_year_id: int | None = Column(
        Integer,
        ForeignKey("academic_years.id", ondelete="SET NULL"),
        nullable=True,
        comment="NULL = apply to all active academic years.",
    )
    created_by: str | None = Column(
        UUID(as_uuid=True),
        ForeignKey("profiles.user_id", ondelete="SET NULL"),
        nullable=True,
    )
    updated_by: str | None = Column(
        UUID(as_uuid=True),
        ForeignKey("profiles.user_id", ondelete="SET NULL"),
        nullable=True,
    )

    def __repr__(self) -> str:
        return (
            f"<FeeReminderSettings school={self.school_id} "
            f"channel={self.channel!r} active={self.is_active}>"
        )


class FeeReminderLog(Base, SchoolIsolatedMixin):
    """
    Append-only record of every fee reminder event.

    Idempotency key: (invoice_id, trigger_type, sent_date) — UNIQUE in DB.
    The nightly cron checks this before sending to prevent duplicate reminders.

    Status flow:
        pending → sent       (gateway confirmed delivery)
        pending → failed     (gateway returned error)
        pending → skipped    (parent contact not found or opted out)
    """

    __tablename__ = "fee_reminder_logs"

    id: int = Column(BigInteger, primary_key=True, autoincrement=True)

    invoice_id: int = Column(
        BigInteger,
        ForeignKey("invoices.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    student_id: int = Column(
        Integer,
        ForeignKey("students.student_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    trigger_type: str = Column(
        String(50),
        nullable=False,
        comment="e.g. 'days_before_3', 'due_date', 'days_after_1'.",
    )
    channel: str = Column(
        String(20),
        nullable=False,
        comment="whatsapp | sms | email | both",
    )
    status: str = Column(
        String(20),
        nullable=False,
        server_default="pending",
        comment="pending | sent | failed | skipped",
    )
    recipient_contact: str | None = Column(
        String(100),
        nullable=True,
        comment="Phone or email. Stored masked (last 4 digits shown).",
    )
    message_id: str | None = Column(
        String(255),
        nullable=True,
        comment="Gateway message ID (MSG91 / WhatsApp Business API).",
    )
    error_message: str | None = Column(
        Text,
        nullable=True,
    )
    balance_due_at_send: Decimal = Column(
        Numeric(12, 2),
        nullable=False,
        comment="invoice.balance_due at the time the reminder was sent.",
    )
    sent_date: dt.date = Column(
        Date,
        nullable=False,
        server_default="CURRENT_DATE",
        comment="Date of the reminder (for idempotency key).",
    )
    sent_at: dt.datetime = Column(
        "sent_at",
        __import__("sqlalchemy").DateTime(timezone=True),
        nullable=False,
        server_default="NOW()",
    )
    created_at: dt.datetime = Column(
        "created_at",
        __import__("sqlalchemy").DateTime(timezone=True),
        nullable=False,
        server_default="NOW()",
    )

    @property
    def trigger_label(self) -> str:
        """Human-readable trigger label for reports."""
        if self.trigger_type == "due_date":
            return "Due Today"
        if self.trigger_type.startswith("days_before_"):
            days = self.trigger_type.replace("days_before_", "")
            return f"{days} Day{'s' if days != '1' else ''} Before Due"
        if self.trigger_type.startswith("days_after_"):
            days = self.trigger_type.replace("days_after_", "")
            return f"{days} Day{'s' if days != '1' else ''} Overdue"
        return self.trigger_type

    def __repr__(self) -> str:
        return (
            f"<FeeReminderLog id={self.id} "
            f"invoice={self.invoice_id} "
            f"trigger={self.trigger_type!r} "
            f"status={self.status!r}>"
        )