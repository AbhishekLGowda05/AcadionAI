"""
Finance Module — Payment Schemas
==================================

Covers:
    OfflinePaymentCreate              — Accountant records a manual payment
    ComponentAllocation               — One component's slice in a partial payment
    PartialPaymentAllocateRequest     — school_choice / fifo allocation request body
    RazorpayOrderCreateRequest        — Parent initiates online payment
    RazorpayOrderResponse             — Returns Razorpay order_id to frontend
    RazorpayPaymentConfirmRequest     — Frontend sends after Razorpay checkout
    RazorpayPaymentConfirmResponse    — Confirmation after signature verification
    PaymentAllocationResponse         — Single allocation record
    PaymentResponse                   — Full payment with allocations
    ReceiptBookSequenceResponse       — Current state of receipt counter

Currency note:
    All amount fields in these schemas use RUPEES (Decimal).
    Razorpay internally uses PAISE (integer). The conversion:
        paise = int(rupees * 100)
    happens ONLY inside RazorpayService — never in schemas or routers.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Annotated

from pydantic import Field, field_validator

from app.modules.finance.enums import PaymentChannel
from app.modules.finance.schemas.base import BaseSchema


MoneyAmount = Annotated[
    Decimal,
    Field(gt=Decimal("0"), max_digits=12, decimal_places=2),
]

MoneyAmountNonNeg = Annotated[
    Decimal,
    Field(ge=Decimal("0.00"), max_digits=12, decimal_places=2),
]


# ══════════════════════════════════════════════════════════════════════════════
# Offline Payment
# ══════════════════════════════════════════════════════════════════════════════

class OfflinePaymentCreate(BaseSchema):
    """
    Record a manually collected payment (cash / cheque / NEFT / UPI-at-school etc.).
    Used by accountants via the admin panel.

    amount: rupees. Must be > 0.
    invoice_id: which invoice this payment is for.
    payment_channel: must NOT be online_razorpay (that flow uses RazorpayService).
    reference_number: cheque no / UTR / UPI ref / DD number.
    """
    invoice_id: int
    amount: MoneyAmount
    payment_channel: PaymentChannel  = Field(...,
                                             description="Must not be online_razorpay — use Razorpay flow for online payments.")
    method: str                      = Field(..., max_length=50,
                                             description="Human-readable method. e.g. 'cash', 'cheque', 'neft', 'upi'.")
    payment_date: dt.date            = Field(default_factory=dt.date.today)
    reference_number: str | None     = Field(None, max_length=100,
                                             description="Cheque no / UTR / UPI ref / DD number.")
    notes: str | None                = Field(None, max_length=500)

    @field_validator("payment_channel")
    @classmethod
    def reject_online_razorpay(cls, v: PaymentChannel) -> PaymentChannel:
        if v == PaymentChannel.ONLINE_RAZORPAY:
            raise ValueError(
                "payment_channel='online_razorpay' is not valid for offline payments. "
                "Use POST /payments/razorpay/create-order instead."
            )
        return v


# ══════════════════════════════════════════════════════════════════════════════
# Partial Payment Allocation (school_choice mode)
# ══════════════════════════════════════════════════════════════════════════════

class ComponentAllocation(BaseSchema):
    """One component's slice within a partial payment split."""
    component_id: int
    amount: MoneyAmount


class PartialPaymentAllocateRequest(BaseSchema):
    """
    Manually allocate a payment across specific components.
    Used when FeePaymentPolicy.partial_allocation_method = 'school_choice'.

    Invariant enforced by PaymentService:
        sum(allocations[*].amount) == payment.amount  (within 1 paisa tolerance)
    """
    payment_id: int
    invoice_id: int
    allocations: list[ComponentAllocation] = Field(..., min_length=1)


# ══════════════════════════════════════════════════════════════════════════════
# Razorpay Online Payment Flow
# ══════════════════════════════════════════════════════════════════════════════

class RazorpayOrderCreateRequest(BaseSchema):
    """Create a Razorpay order for an invoice. Returns order_id to the frontend."""
    invoice_id: int


class RazorpayOrderResponse(BaseSchema):
    """
    Razorpay order creation result.
    Pass these fields to the Razorpay checkout widget in the frontend.
    """
    razorpay_order_id: str  = Field(..., description="Razorpay order ID. Format: order_XXXXXXXXXX")
    amount_paise: int        = Field(..., description="Invoice total in paise (rupees × 100). Integer.")
    currency: str            = Field("INR")
    invoice_id: int
    invoice_number: str
    receipt: str             = Field(..., description="invoice_number — used as Razorpay receipt for reconciliation")


class RazorpayPaymentConfirmRequest(BaseSchema):
    """
    Sent by frontend after parent completes Razorpay checkout.

    Razorpay checkout.js returns these three values on success.
    RazorpayService verifies the HMAC-SHA256 signature:
        signature = HMAC(key_secret, '{order_id}|{payment_id}')
    before recording the payment. Invalid signature → PaymentSignatureInvalidError.
    """
    razorpay_order_id: str
    razorpay_payment_id: str
    razorpay_signature: str  = Field(..., description="HMAC-SHA256 from Razorpay checkout response.")


class RazorpayPaymentConfirmResponse(BaseSchema):
    """Returned to frontend after successful signature verification + payment recording."""
    payment_id: int
    invoice_id: int
    amount: Decimal
    new_invoice_status: str
    balance_due: Decimal
    receipt_url: str | None  = Field(None,
                                     description="Presigned R2 URL for the receipt PDF. NULL if not yet generated.")


# ══════════════════════════════════════════════════════════════════════════════
# Payment Response Shapes
# ══════════════════════════════════════════════════════════════════════════════

class PaymentAllocationResponse(BaseSchema):
    """One allocation entry — links a payment to an invoice (and optionally a component)."""
    id: int
    payment_id: int
    invoice_id: int
    amount_allocated: Decimal
    component_id: int | None
    notes: str | None
    created_at: dt.datetime
    # Denormalised
    invoice_number: str | None  = None
    component_name: str | None  = None


class PaymentResponse(BaseSchema):
    """Full payment record with all allocations."""
    id: int
    school_id: int
    student_id: int | None
    amount: Decimal
    currency: str
    payment_date: dt.date
    method: str
    payment_channel: PaymentChannel | None
    is_offline: bool
    receipt_number: str | None
    reference_number: str | None
    status: str
    gateway_name: str | None
    gateway_order_id: str | None
    gateway_transaction_id: str | None
    created_at: dt.datetime
    allocations: list[PaymentAllocationResponse] = Field(default_factory=list)
    # Denormalised
    student_name: str | None        = None
    recorded_by_name: str | None    = Field(None,
                                            description="Accountant's name. NULL for webhook-automated payments.")


class ReceiptBookSequenceResponse(BaseSchema):
    """Current state of the receipt book counter for a school + academic year."""
    id: int
    school_id: int
    academic_year_id: int
    prefix: str
    last_sequence: int
    updated_at: dt.datetime