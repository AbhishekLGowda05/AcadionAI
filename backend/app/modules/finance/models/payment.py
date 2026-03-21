"""
Finance Module — Payment Models

Tables:
    receipt_book_sequences — Running counter for cash/offline receipt numbers
    payments               — Every financial transaction recorded against the school
    payment_allocations    — Links a payment to one or more invoices (with optional component split)

Critical design notes:
    ALL monetary amounts use Numeric(12,2) — Decimal in Python.
    Never use float anywhere in the payment calculation chain.

    Payment channels:
        online_razorpay → automated via Razorpay webhook
        *_at_school     → manually recorded by accountant

    is_offline = True means the payment was manually recorded by an accountant.
    is_offline = False means it came through Razorpay automatically.

    receipt_number:
        Format: {prefix}/{year_label}/{LPAD(seq, 6, '0')} e.g. RCP/2025-26/000047
        Only set for cash payments (payment_channel = cash_at_school).
        Generated atomically from receipt_book_sequences using SELECT FOR UPDATE.

    PaymentAllocation:
        One Payment can be split across multiple invoices (rare but valid).
        component_id: when set, this allocation row is linked to a specific
        fee component (used by school_choice and fifo_priority allocation modes).
        Sum of amount_allocated across all allocations for a payment
        must equal payment.amount (within 1 paisa tolerance).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    Date,
    Enum,
    ForeignKey,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, relationship

from app.db.base import Base
from app.core.mixins import SchoolIsolatedMixin, TimestampMixin
if TYPE_CHECKING:
    from app.modules.finance.models.invoice import Invoice
    from app.modules.finance.models.fee_structure import FeeComponent


# ──────────────────────────────────────────────────────────────────────────────
# ENUM (already exists in DB — create_type=False)
# ──────────────────────────────────────────────────────────────────────────────

_PAYMENT_CHANNEL_TYPE = Enum(
    "online_razorpay",
    "cash_at_school",
    "neft_rtgs",
    "cheque_at_school",
    "dd_at_school",
    "upi_at_school",
    "card_at_school",
    "other_offline",
    name="payment_channel_type",
    create_type=False,
)


# ──────────────────────────────────────────────────────────────────────────────
# ReceiptBookSequence
# ──────────────────────────────────────────────────────────────────────────────

class ReceiptBookSequence(Base, SchoolIsolatedMixin):
    """
    Running serial number counter for cash/offline payment receipts.

    One row per (school_id, academic_year_id). Incremented atomically
    by the backend PaymentService using SELECT ... FOR UPDATE to prevent
    race conditions when multiple accountants record payments simultaneously.

    Format: {prefix}/{academic_year.name}/{LPAD(last_sequence, 6, '0')}
    Example: RCP/2025-26/000047

    The prefix is school-configurable (default 'RCP').
    Some schools use 'RCT', 'FEE', or their initials.
    """

    __tablename__ = "receipt_book_sequences"

    __table_args__ = (
        UniqueConstraint(
            "school_id", "academic_year_id",
            name="uq_receipt_book_sequence",
        ),
    )

    id: int = Column(Integer, primary_key=True, autoincrement=True)
    academic_year_id: int = Column(
        Integer,
        ForeignKey("academic_years.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    prefix: str = Column(
        String(10),
        nullable=False,
        server_default="RCP",
        comment="Customisable prefix. Default 'RCP'. School may use their initials.",
    )
    last_sequence: int = Column(
        Integer,
        nullable=False,
        server_default="0",
        comment="Last issued sequence number. Increment with SELECT FOR UPDATE.",
    )
    created_at: dt.datetime = Column(
        "created_at",
        __import__("sqlalchemy").DateTime(timezone=True),
        nullable=False,
        server_default=__import__("sqlalchemy").func.now(),
    )
    updated_at: dt.datetime = Column(
        "updated_at",
        __import__("sqlalchemy").DateTime(timezone=True),
        nullable=False,
        server_default=__import__("sqlalchemy").func.now(),
        onupdate=__import__("sqlalchemy").func.now(),
    )

    def __repr__(self) -> str:
        return (
            f"<ReceiptBookSequence school={self.school_id} "
            f"year={self.academic_year_id} last_seq={self.last_sequence}>"
        )


# ──────────────────────────────────────────────────────────────────────────────
# Payment
# ──────────────────────────────────────────────────────────────────────────────

class Payment(Base, SchoolIsolatedMixin):
    """
    A financial transaction recorded against the school.

    Two broad categories:
        Online (is_offline=False):
            Flows from Razorpay webhook → RazorpayWebhookService
            → PaymentService.record_online_payment()
            gateway_order_id, gateway_transaction_id, gateway_signature set.

        Offline (is_offline=True):
            Manually recorded by accountant via admin panel.
            payment_channel identifies the exact method.
            receipt_number set for cash payments (from receipt_book_sequences).

    Status lifecycle:
        pending   → payment initiated (Razorpay order created / cheque deposited)
        completed → payment confirmed and settled
        failed    → payment failed (webhook event / cheque bounced)
        refunded  → fully or partially refunded

    IMPORTANT: amount is always in the major currency unit (rupees).
    Razorpay uses paise; conversion happens in RazorpayService.
    Never store paise in this column.

    Note: No TimestampMixin — the DB table only has created_at, not updated_at.
    """

    __tablename__ = "payments"

    id: int = Column(BigInteger, primary_key=True, autoincrement=True)
    student_id: int | None = Column(
        Integer,
        ForeignKey("students.student_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="NULL for school-level payments (rare edge case). Normally always set.",
    )

    # Amount — always in rupees, always Decimal
    amount: Decimal = Column(
        Numeric(12, 2),
        nullable=False,
        comment="Payment amount in INR (rupees, not paise). Must be > 0.",
    )
    currency: str = Column(String(3), nullable=False, server_default="INR")

    payment_date: dt.date = Column(
        Date,
        nullable=False,
        server_default=__import__("sqlalchemy").func.current_date(),
    )

    # Payment method (legacy VARCHAR column from base schema)
    method: str = Column(
        String(50),
        nullable=False,
        comment="e.g. 'cash', 'upi', 'neft', 'cheque', 'card'. Maps to payment_channel for detail.",
    )

    # Granular channel (migration 140000)
    payment_channel: str | None = Column(
        _PAYMENT_CHANNEL_TYPE,
        nullable=True,
        comment=(
            "Granular channel. online_razorpay=parent paid via app. "
            "*_at_school=accountant manually recorded."
        ),
    )

    # Offline flag (migration 140000)
    is_offline: bool = Column(
        Boolean,
        nullable=False,
        server_default="false",
        comment="True=manually recorded by accountant. False=automated Razorpay webhook.",
    )

    # Receipt book (migration 140000)
    receipt_number: str | None = Column(
        String(50),
        nullable=True,
        unique=False,               # unique partial index handled by DB migration
        comment="Format: RCP/2025-26/000047. Only set for cash_at_school payments.",
    )

    # Reference
    reference_number: str | None = Column(
        String(100),
        nullable=True,
        comment="Cheque number / UTR / UPI reference ID / DD number.",
    )

    # Status
    status: str = Column(
        String(20),
        nullable=False,
        server_default="completed",
        comment="pending | completed | failed | refunded",
    )

    # Razorpay gateway fields
    gateway_name: str | None = Column(String(50), nullable=True)
    gateway_order_id: str | None = Column(
        String(100),
        nullable=True,
        index=True,
        comment="Razorpay order_id. Used to match webhook events to invoices.",
    )
    gateway_transaction_id: str | None = Column(String(100), nullable=True)
    gateway_signature: str | None = Column(
        Text,
        nullable=True,
        comment="Razorpay HMAC-SHA256 signature. Verified during payment confirmation.",
    )

    # Metadata
    metadata: dict | None = Column(
        JSON,
        nullable=True,
        server_default="{}",
        comment="Gateway response payload and other unstructured context.",
    )
    error_description: str | None = Column(Text, nullable=True)

    recorded_by: UUID | None = Column(
        UUID(as_uuid=True),
        ForeignKey("profiles.user_id", ondelete="SET NULL"),
        nullable=True,
        comment="User who recorded this payment. NULL for webhook-automated payments.",
    )
    created_at: dt.datetime = Column(
        "created_at",
        __import__("sqlalchemy").DateTime(timezone=True),
        nullable=False,
        server_default=__import__("sqlalchemy").func.now(),
    )

    # ── Relationships ──────────────────────────────────────────────────────
    allocations: Mapped[list[PaymentAllocation]] = relationship(
        "PaymentAllocation",
        back_populates="payment",
        lazy="select",
        cascade="all, delete-orphan",
    )

    # ── Properties ────────────────────────────────────────────────────────
    @property
    def is_completed(self) -> bool:
        return self.status == "completed"

    @property
    def is_online(self) -> bool:
        return not self.is_offline

    @property
    def total_allocated(self) -> Decimal:
        """
        Sum of all allocation amounts.

        Requires allocations to be loaded. Use only after eager/selectin load
        or explicit await session.refresh(payment, ['allocations']).
        """
        return sum((a.amount_allocated for a in self.allocations), Decimal("0.00"))

    @property
    def unallocated_amount(self) -> Decimal:
        """Rupees not yet linked to any invoice."""
        return self.amount - self.total_allocated

    def __repr__(self) -> str:
        return (
            f"<Payment id={self.id} amount={self.amount} "
            f"status={self.status!r} offline={self.is_offline} "
            f"channel={self.payment_channel!r}>"
        )


# ──────────────────────────────────────────────────────────────────────────────
# PaymentAllocation
# ──────────────────────────────────────────────────────────────────────────────

class PaymentAllocation(Base):
    """
    Links a Payment to a specific Invoice (and optionally a fee component).

    One payment can be split across multiple invoices (uncommon).
    Within an invoice, a payment can be split across specific components
    when partial_allocation_method is 'school_choice' or 'fifo_priority'.

    Invariants maintained by PaymentService:
        sum(amount_allocated WHERE payment_id=X) == payment.amount
            (within 1 paisa tolerance for rounding)
        amount_allocated <= invoice.balance_due at time of allocation

    amount_allocated > 0 enforced by DB CHECK constraint.

    After allocation, PaymentService calls:
        UPDATE invoices SET amount_paid = amount_paid + :amount WHERE id = :invoice_id
    Then: await session.refresh(invoice, ['balance_due'])

    Note: No SchoolIsolatedMixin — isolation enforced through Payment and Invoice.
    No TimestampMixin — DB table has only created_at.
    """

    __tablename__ = "payment_allocations"

    id: int = Column(BigInteger, primary_key=True, autoincrement=True)
    payment_id: int = Column(
        BigInteger,
        ForeignKey("payments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    invoice_id: int = Column(
        BigInteger,
        ForeignKey("invoices.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    amount_allocated: Decimal = Column(
        Numeric(12, 2),
        nullable=False,
        comment="Rupees from this payment allocated to this invoice. Must be > 0.",
    )

    # Component-level split tracking (migration 140000)
    component_id: int | None = Column(
        Integer,
        ForeignKey("fee_components.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment=(
            "Set when partial_allocation_method = school_choice or fifo_priority. "
            "Links this allocation amount to a specific fee component for component-wise reports. "
            "NULL = allocation not broken down by component (pro_rata or full payment)."
        ),
    )
    notes: str | None = Column(Text, nullable=True)

    created_at: dt.datetime = Column(
        "created_at",
        __import__("sqlalchemy").DateTime(timezone=True),
        nullable=False,
        server_default=__import__("sqlalchemy").func.now(),
    )

    # ── Relationships ──────────────────────────────────────────────────────
    payment: Mapped[Payment] = relationship(
        "Payment",
        back_populates="allocations",
        lazy="select",
    )
    invoice: Mapped[Invoice] = relationship(
        "Invoice",
        back_populates="allocations",
        lazy="select",
    )
    component: Mapped[FeeComponent | None] = relationship(
        "FeeComponent",
        lazy="select",
        foreign_keys=[component_id],
    )

    def __repr__(self) -> str:
        return (
            f"<PaymentAllocation id={self.id} payment={self.payment_id} "
            f"invoice={self.invoice_id} amount={self.amount_allocated} "
            f"component={self.component_id}>"
        )