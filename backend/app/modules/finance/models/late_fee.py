"""
Finance Module — Late Fee Log Model

Table:
    fee_late_fee_log — Audit trail for every late fee computation event

Workflow:
    1. Nightly APScheduler cron queries all invoices WHERE status IN
       ('issued', 'partial', 'overdue') AND due_date < today().
    2. For each overdue invoice, LateFeeService computes the late fee
       using FeePaymentPolicy (late_fee_type, late_fee_value, grace_days).
    3. A FeeLateFeeLog row is inserted with status='pending'.
    4. The accountant reviews pending rows in the admin panel.
    5. Accountant clicks 'Apply' → LateFeeService:
          UPDATE invoices SET
              late_fee_applied = late_fee_applied + :amount,
              total_amount = total_amount + :amount
          WHERE id = :invoice_id
          Then: await session.refresh(invoice, ['balance_due'])
          Set log.status = 'applied', log.applied_amount = amount.
    6. Accountant clicks 'Waive' → log.status = 'waived',
       log.waived_amount = computed_amount, log.waiver_reason required.

Idempotency:
    Before inserting, LateFeeService checks:
        SELECT 1 FROM fee_late_fee_log
        WHERE invoice_id = ? AND computation_date = TODAY()
    If a row exists, skip (nightly job is idempotent).

amounts invariant:
    applied_amount + waived_amount <= computed_amount (within floating tolerance)
    This is enforced by the DB CHECK constraint.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    Date,
    Enum,
    ForeignKey,
    Integer,
    Numeric,
    Text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, relationship

from app.db.base import Base
from app.core.mixins import SchoolIsolatedMixin, TimestampMixin

# ──────────────────────────────────────────────────────────────────────────────
# ENUM (already exists in DB — create_type=False)
# ──────────────────────────────────────────────────────────────────────────────

_LATE_FEE_LOG_STATUS = Enum(
    "pending", "applied", "waived",
    name="late_fee_log_status",
    create_type=False,
)


# ──────────────────────────────────────────────────────────────────────────────
# FeeLateFeeLog
# ──────────────────────────────────────────────────────────────────────────────

class FeeLateFeeLog(Base, SchoolIsolatedMixin):
    """
    One row per late fee computation event per invoice per day.

    Provides a complete, immutable audit trail of:
        - When the late fee was computed
        - How many days overdue the invoice was
        - The computed amount before any waiver
        - The amount actually applied vs waived
        - Who applied or waived and why

    Status lifecycle:
        pending → computed by nightly cron; awaiting accountant action
        applied → accountant applied it; invoice.late_fee_applied updated
        waived  → accountant waived it; no change to invoice amounts

    Nightly cron is idempotent: checks computation_date = TODAY() before
    inserting. One row per invoice per day maximum.

    DB constraints:
        computed_amount >= 0
        applied_amount  >= 0
        waived_amount   >= 0
    """

    __tablename__ = "fee_late_fee_log"

    id: int = Column(BigInteger, primary_key=True, autoincrement=True)
    invoice_id: int = Column(
        BigInteger,
        ForeignKey("invoices.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    computation_date: dt.date = Column(
        Date,
        nullable=False,
        server_default=__import__("sqlalchemy").func.current_date(),
        comment="Date on which LateFeeService computed this entry (usually today).",
    )
    days_overdue: int = Column(
        Integer,
        nullable=False,
        server_default="0",
        comment="Number of days invoice.due_date is past as of computation_date.",
    )

    # Amounts
    computed_amount: Decimal = Column(
        Numeric(12, 2),
        nullable=False,
        server_default="0.00",
        comment="Late fee computed by LateFeeService before any waiver or cap.",
    )
    applied_amount: Decimal = Column(
        Numeric(12, 2),
        nullable=False,
        server_default="0.00",
        comment="Amount actually added to invoice.late_fee_applied. 0 until status=applied.",
    )

    # Waiver details
    is_waived: bool = Column(Boolean, nullable=False, server_default="false")
    waived_amount: Decimal = Column(
        Numeric(12, 2),
        nullable=False,
        server_default="0.00",
        comment="Amount waived by accountant. 0 unless status=waived.",
    )
    waiver_reason: str | None = Column(
        Text,
        nullable=True,
        comment="Required when status=waived. Accountant must justify the waiver.",
    )
    waived_by: UUID | None = Column(
        UUID(as_uuid=True),
        ForeignKey("profiles.user_id", ondelete="SET NULL"),
        nullable=True,
    )

    # Attribution
    computed_by: UUID | None = Column(
        UUID(as_uuid=True),
        ForeignKey("profiles.user_id", ondelete="SET NULL"),
        nullable=True,
        comment="NULL = computed by nightly cron. Set if triggered manually by accountant.",
    )

    status: str = Column(
        _LATE_FEE_LOG_STATUS,
        nullable=False,
        server_default="pending",
    )

    created_at: dt.datetime = Column(
        "created_at",
        __import__("sqlalchemy").DateTime(timezone=True),
        nullable=False,
        server_default=__import__("sqlalchemy").func.now(),
    )

    # ── Relationships ──────────────────────────────────────────────────────
    invoice: Mapped["Invoice"] = relationship(  # type: ignore[name-defined]  # noqa: F821
        "Invoice",
        lazy="select",
        foreign_keys=[invoice_id],
    )

    # ── Properties ────────────────────────────────────────────────────────
    @property
    def is_pending(self) -> bool:
        return self.status == "pending"

    @property
    def is_applied(self) -> bool:
        return self.status == "applied"

    @property
    def is_terminal(self) -> bool:
        """Applied and waived entries are final — status cannot change."""
        return self.status in ("applied", "waived")

    @property
    def effective_amount(self) -> Decimal:
        """
        The rupee amount that was/will be applied to the invoice.

        For pending: equal to computed_amount (full amount).
        For applied: the actual applied_amount.
        For waived:  0.
        """
        if self.status == "waived":
            return Decimal("0.00")
        return self.applied_amount if self.status == "applied" else self.computed_amount

    def __repr__(self) -> str:
        return (
            f"<FeeLateFeeLog id={self.id} invoice={self.invoice_id} "
            f"date={self.computation_date} days_overdue={self.days_overdue} "
            f"computed={self.computed_amount} status={self.status!r}>"
        )