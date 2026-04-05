"""
Finance Module — Payment Models (Gap 2 update)
================================================
Gap 2 adds two columns to Payment:
    is_voided   BOOLEAN NOT NULL DEFAULT FALSE
    void_reason TEXT    NULL

Gap 2 adds six columns to PaymentAllocation:
    school_id       INTEGER NULL FK → schools
    component_id    INTEGER NULL FK → fee_components
    notes           TEXT NULL
    is_reversed     BOOLEAN NOT NULL DEFAULT FALSE
    reversed_at     TIMESTAMPTZ NULL
    reversal_reason TEXT NULL

All other content is identical to the existing models/payment.py.
Only the two + six column additions are shown in context below.

APPLY INSTRUCTIONS
------------------
In your existing app/modules/finance/models/payment.py:

[A] On the Payment class, add these two Column declarations
    directly after the `error_description` column:

    is_voided: bool = Column(
        Boolean,
        nullable=False,
        server_default="false",
        comment=(
            "TRUE when this payment has been voided (cheque bounced, "
            "wrong amount). Voided payments are never hard-deleted."
        ),
    )
    void_reason: str | None = Column(
        Text,
        nullable=True,
        comment="Required when is_voided=TRUE. Min 10 chars enforced by DB CHECK.",
    )

    Also add this property to Payment (after is_online):

    @property
    def is_voided_payment(self) -> bool:
        \"\"\"True when this payment has been voided and should not be counted.\"\"\"
        return bool(self.is_voided)

[B] On the PaymentAllocation class, add these six Column declarations
    directly after the existing `amount_allocated` column (before notes if
    notes already exists, or at the end if it does not):

    school_id: int | None = Column(
        Integer,
        ForeignKey("schools.school_id", ondelete="CASCADE"),
        nullable=True,
        index=True,
        comment="Tenant key. Populated from payment.school_id on insert.",
    )
    component_id: int | None = Column(
        Integer,
        ForeignKey("fee_components.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment=(
            "Set when partial_allocation_method = school_choice or fifo_priority. "
            "NULL = full payment or pro_rata allocation."
        ),
    )
    notes: str | None = Column(
        Text,
        nullable=True,
        comment="Free-text context (e.g. 'Applied from credit adjustment').",
    )
    is_reversed: bool = Column(
        Boolean,
        nullable=False,
        server_default="false",
        comment="TRUE when reversed (payment voided / cheque bounced). Never deleted.",
    )
    reversed_at: dt.datetime | None = Column(
        "reversed_at",
        __import__("sqlalchemy").DateTime(timezone=True),
        nullable=True,
        comment="Timestamp when this allocation was reversed.",
    )
    reversal_reason: str | None = Column(
        Text,
        nullable=True,
        comment="Required when is_reversed=TRUE. Mirrors payment.void_reason.",
    )

    Also add this property to PaymentAllocation:

    @property
    def is_active(self) -> bool:
        \"\"\"True when this allocation has NOT been reversed.\"\"\"
        return not bool(self.is_reversed)

[C] Remove all hasattr() guards from payment_repo.py
    that check for is_voided and is_reversed — the columns now exist.
    Specifically replace:

        if hasattr(Payment, "is_voided"):
            stmt = stmt.where(Payment.is_voided.is_(False))

    with just:

        stmt = stmt.where(Payment.is_voided.is_(False))

    And replace:

        if hasattr(instance, "is_voided"):
            instance.is_voided = True
            instance.void_reason = void_reason

    with:

        instance.is_voided = True
        instance.void_reason = void_reason
"""

# ─────────────────────────────────────────────────────────────────────────────
# Below is the complete updated models/payment.py for reference.
# Copy this file in full to replace your existing models/payment.py
# ─────────────────────────────────────────────────────────────────────────────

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
    from app.modules.finance.models import Invoice
    from app.modules.finance.models import FeeComponent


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
    """Running serial number for cash receipt books."""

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
    prefix: str = Column(String(10), nullable=False, server_default="RCP")
    last_sequence: int = Column(Integer, nullable=False, server_default="0")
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

    Gap 2 additions:
        is_voided   — TRUE when payment reversed (cheque bounced, wrong amount)
        void_reason — Mandatory reason text when is_voided = TRUE (min 10 chars)

    Voiding sequence (PaymentReversalService):
        1. For each active allocation: reverse it, decrement invoice.amount_paid
        2. Set is_voided = True, void_reason = reason
        3. Commit

    Finance records are NEVER hard-deleted. Voided payments remain in
    the ledger as a permanent audit trail.
    """

    __tablename__ = "payments"

    id: int = Column(BigInteger, primary_key=True, autoincrement=True)
    student_id: int | None = Column(
        Integer,
        ForeignKey("students.student_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    academic_year_id: int | None = Column(
        Integer,
        ForeignKey("academic_years.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
        comment="Populated from invoice.academic_year_id. Used for receipt sequence lookup.",
    )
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
    method: str = Column(String(50), nullable=False)
    payment_channel: str | None = Column(_PAYMENT_CHANNEL_TYPE, nullable=True)
    is_offline: bool = Column(Boolean, nullable=False, server_default="false")
    receipt_number: str | None = Column(String(50), nullable=True)
    reference_number: str | None = Column(String(100), nullable=True)
    status: str = Column(String(20), nullable=False, server_default="completed")
    gateway_name: str | None = Column(String(50), nullable=True)
    gateway_order_id: str | None = Column(String(100), nullable=True, index=True)
    gateway_transaction_id: str | None = Column(String(100), nullable=True)
    gateway_signature: str | None = Column(Text, nullable=True)
    payment_metadata: dict | None = Column(
        JSON, nullable=True, server_default="{}"
    )
    error_description: str | None = Column(Text, nullable=True)
    payer_type: str = Column(
        String(20),
        nullable=False,
        server_default="parent",
        comment=(
            "Who made the payment. "
            "parent | scholarship | employer | government | other"
        ),
    )
    payer_name: str | None = Column(
        String(200),
        nullable=True,
        comment="Name of third-party payer (e.g. 'PM Vidyalakshmi Scholarship').",
    )
    payer_reference: str | None = Column(
        String(200),
        nullable=True,
        comment="Scholarship sanction order number or employer reference.",
    )
    recorded_by: UUID | None = Column(
        UUID(as_uuid=True),
        ForeignKey("profiles.user_id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: dt.datetime = Column(
        "created_at",
        __import__("sqlalchemy").DateTime(timezone=True),
        nullable=False,
        server_default=__import__("sqlalchemy").func.now(),
    )

    # ── Gap 2: Voiding columns ────────────────────────────────────────────────
    is_voided: bool = Column(
        Boolean,
        nullable=False,
        server_default="false",
        comment=(
            "TRUE when this payment has been voided (cheque bounced, "
            "wrong amount entered). Allocations are reversed separately. "
            "Finance records are never deleted."
        ),
    )
    void_reason: str | None = Column(
        Text,
        nullable=True,
        comment=(
            "Mandatory when is_voided=TRUE. Min 10 chars enforced by DB CHECK. "
            "e.g. 'Cheque no. 001234 returned — insufficient funds'."
        ),
    )
    void_type: str | None = Column(
        String(20),
        nullable=True,
        comment=(
            "NULL = not voided. "
            "'cancellation' = wrong amount entered (receipt cancellation). "
            "'reversal' = cheque bounced or bank reversal. "
            "Always set when is_voided = TRUE."
        ),
    )
    cheque_date: dt.date | None = Column(
        Date,
        nullable=True,
        comment=(
            "Date printed on the post-dated cheque. May be a future date. "
            "NULL for non-cheque payments."
        ),
    )
    cheque_clearance_date: dt.date | None = Column(
        Date,
        nullable=True,
        comment=(
            "Date the cheque was cleared by the bank. "
            "NULL = not yet cleared. Set by PDCService.clear_pdc()."
        ),
    )

    # ── Relationships ──────────────────────────────────────────────────────────
    allocations: Mapped[list[PaymentAllocation]] = relationship(
        "PaymentAllocation",
        back_populates="payment",
        lazy="select",
        cascade="all, delete-orphan",
    )

    # ── Properties ────────────────────────────────────────────────────────────
    @property
    def is_completed(self) -> bool:
        return self.status == "completed"

    @property
    def is_online(self) -> bool:
        return not self.is_offline

    @property
    def is_voided_payment(self) -> bool:
        """True when this payment has been voided and must not be counted."""
        return bool(self.is_voided)
    
    @property
    def is_cancellation(self) -> bool:
        """True when this payment was cancelled (wrong amount — receipt error)."""
        return self.void_type == "cancellation"
 
    @property
    def is_reversal(self) -> bool:
        """True when this payment was reversed (cheque bounce, bank reversal)."""
        return self.void_type == "reversal"

    @property
    def total_allocated(self) -> Decimal:
        """Sum of all non-reversed allocation amounts."""
        return sum(
            (
                a.amount_allocated
                for a in self.allocations
                if not bool(getattr(a, "is_reversed", False))
            ),
            Decimal("0.00"),
        )

    @property
    def unallocated_amount(self) -> Decimal:
        """Rupees not yet linked to any invoice."""
        return self.amount - self.total_allocated
    
    @property
    def is_pending_clearance(self) -> bool:
        """True when this is a PDC that has not yet cleared."""
        return self.status == "pending_clearance"
 
    @property
    def is_post_dated(self) -> bool:
        """True when cheque_date is in the future relative to today."""
        if self.cheque_date is None:
            return False
        import datetime as dt
        return self.cheque_date > dt.date.today()
    
    @property
    def is_third_party_payment(self) -> bool:
        """True when payment is from a scholarship, employer, or government."""
        return self.payer_type != "parent"

    def __repr__(self) -> str:
        return (
            f"<Payment id={self.id} amount={self.amount} "
            f"status={self.status!r} voided={self.is_voided}>"
        )


# ──────────────────────────────────────────────────────────────────────────────
# PaymentAllocation
# ──────────────────────────────────────────────────────────────────────────────

class PaymentAllocation(Base):
    """
    Links a Payment to a specific Invoice (and optionally a fee component).

    Gap 2 additions:
        school_id       — tenant isolation (mirrors payment.school_id)
        component_id    — optional component-level split tracking
        notes           — free-text context
        is_reversed     — TRUE when reversed (audit trail — never deleted)
        reversed_at     — when the reversal occurred
        reversal_reason — why it was reversed (mirrors payment.void_reason)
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

    # ── Gap 2 columns ─────────────────────────────────────────────────────────
    school_id: int | None = Column(
        Integer,
        ForeignKey("schools.school_id", ondelete="CASCADE"),
        nullable=True,
        index=True,
        comment="Tenant key. Populated from payment.school_id on insert.",
    )
    component_id: int | None = Column(
        Integer,
        ForeignKey("fee_components.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment=(
            "Set when partial_allocation_method = school_choice or fifo_priority. "
            "NULL = full payment or pro_rata allocation."
        ),
    )
    notes: str | None = Column(
        Text,
        nullable=True,
        comment="Optional context (e.g. 'Applied from credit adjustment').",
    )
    is_reversed: bool = Column(
        Boolean,
        nullable=False,
        server_default="false",
        comment="TRUE when reversed. Reversed allocations are never deleted.",
    )
    reversed_at: dt.datetime | None = Column(
        "reversed_at",
        __import__("sqlalchemy").DateTime(timezone=True),
        nullable=True,
        comment="Timestamp when this allocation was reversed.",
    )
    reversal_reason: str | None = Column(
        Text,
        nullable=True,
        comment="Required when is_reversed=TRUE. Mirrors payment.void_reason.",
    )

    created_at: dt.datetime = Column(
        "created_at",
        __import__("sqlalchemy").DateTime(timezone=True),
        nullable=False,
        server_default=__import__("sqlalchemy").func.now(),
    )

    # ── Relationships ──────────────────────────────────────────────────────────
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

    # ── Properties ────────────────────────────────────────────────────────────
    @property
    def is_active(self) -> bool:
        """True when this allocation has NOT been reversed."""
        return not bool(self.is_reversed)

    def __repr__(self) -> str:
        return (
            f"<PaymentAllocation id={self.id} payment={self.payment_id} "
            f"invoice={self.invoice_id} amount={self.amount_allocated} "
            f"reversed={self.is_reversed}>"
        )
