"""
Finance Module — Payment Reversal Service
==========================================
Gap 2: Payment Reversal / Cheque Bounce

Indian schools accept cheques as a primary payment channel. A cheque
recorded as a payment marks the invoice paid/partial immediately.
3 days later the bank returns it as bounced. Without a reversal flow
the invoice is permanently stuck showing "paid" with no correction path.

This service handles:
    1. Full payment reversal (cheque bounce, wrong amount entered)
    2. Receipt cancellation (wrong receipt entry)
    3. Partial reversal is NOT supported — full void only. If partial
       reversal is needed, void the payment and re-record the correct amount.

Reversal sequence (7 steps, all in one transaction):
    Step 1  Load payment + allocations. Guard: not already voided.
    Step 2  Guard: no credit_adjustment payment (those are system-managed).
    Step 3  For each active (non-reversed) allocation:
        3a  Mark allocation.is_reversed = True, set reversed_at + reversal_reason
        3b  Atomically decrement invoice.amount_paid (raw UPDATE, no race)
        3c  flush() + refresh(invoice, ["balance_due"])
        3d  invoice.invalidate_pdf_cache()
        3e  Recompute and update invoice status
    Step 4  Mark payment.is_voided = True, payment.void_reason = reason
    Step 5  flush()
    Step 6  commit()
    Step 7  Return PaymentVoidResult

Invoice status after reversal:
    balance_due == 0                                → "paid" (covered by other payments)
    0 < balance_due < total_amount                  → "partial"
    balance_due == total_amount AND due_date <today → "overdue"
    balance_due == total_amount AND due_date >=today→ "issued"

Invariants (never broken):
    - balance_due is NEVER assigned (DB GENERATED ALWAYS computed column)
    - Always await session.refresh(invoice, ["balance_due"]) after amount_paid change
    - Always call invoice.invalidate_pdf_cache() after any financial change
    - Payments and allocations are never hard-deleted
    - school_id always from JWT, never from request body
    - All arithmetic is Decimal, never float
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import func, text, update

from app.core.exceptions import ResourceNotFoundError
from app.core.logging import get_logger
from app.modules.finance.exceptions import InvoiceTerminalError
from app.modules.finance.repositories.invoice_repo import InvoiceRepository
from app.modules.finance.repositories.payment_repo import (
    PaymentAllocationRepository,
    PaymentRepository,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = get_logger(__name__)

_ZERO = Decimal("0.00")

# Payment methods that cannot be reversed through this service
# Credit adjustments are managed by CreditLedgerService
_NON_REVERSIBLE_METHODS = frozenset({"credit_adjustment"})


# ─────────────────────────────────────────────────────────────────────────────
# Result dataclass
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class AllocationReversalResult:
    """Outcome of reversing one PaymentAllocation."""
    allocation_id: int
    invoice_id: int
    invoice_number: str
    amount_reversed: Decimal
    new_invoice_status: str
    new_balance_due: Decimal


@dataclass
class PaymentVoidResult:
    """Complete result of voiding a payment."""
    payment_id: int
    amount: Decimal
    void_reason: str
    reversed_allocations: list[AllocationReversalResult] = field(
        default_factory=list
    )
    total_reversed: Decimal = _ZERO

    @property
    def invoices_affected(self) -> list[int]:
        return [r.invoice_id for r in self.reversed_allocations]


# ─────────────────────────────────────────────────────────────────────────────
# PaymentReversalService
# ─────────────────────────────────────────────────────────────────────────────

class PaymentReversalService:
    """
    Handles payment voiding and allocation reversal.

    Owns session.commit() / session.rollback().
    """

    def __init__(self, session: "AsyncSession") -> None:
        self.session = session
        self.payment_repo = PaymentRepository(session)
        self.allocation_repo = PaymentAllocationRepository(session)
        self.invoice_repo = InvoiceRepository(session)

    # =========================================================================
    # Public — reverse_payment()
    # =========================================================================

    async def reverse_payment(
        self,
        payment_id: int,
        school_id: int,
        reversed_by: str,
        reason: str,
        void_type: str = "reversal",
    ) -> PaymentVoidResult:
        """
        Void a payment and reverse all its allocations.

        This is the primary entry point for the cheque bounce scenario.

        Args:
            payment_id:  The Payment to void.
            school_id:   Tenant key (from JWT, never from request body).
            reversed_by: UUID of the admin who approved the reversal.
            reason:      Mandatory description (min 10 chars, enforced by schema).

        Returns:
            PaymentVoidResult with summary of all reversals performed.

        Raises:
            ResourceNotFoundError:  Payment not found in this school.
            ValueError:             Payment already voided.
            ValueError:             Credit adjustment — cannot be reversed manually.
            ValueError:             reason < 10 chars.
        """
        if len(reason.strip()) < 10:
            raise ValueError(
                f"Reversal reason must be at least 10 characters. Got: {reason!r}"
            )

        # ── Step 1: Load payment with allocations ──────────────────────────────
        payment = await self.payment_repo.get_with_allocations(payment_id, school_id)
        if payment is None:
            raise ResourceNotFoundError("Payment", str(payment_id))

        # ── Step 2: Guard: already voided ─────────────────────────────────────
        if payment.is_voided:
            raise ValueError(
                f"Payment {payment_id} is already voided. "
                f"Reason: {payment.void_reason!r}. "
                f"Cannot void a payment twice."
            )

        # ── Step 2b: Guard: credit_adjustment payments are system-managed ──────
        if payment.method in _NON_REVERSIBLE_METHODS:
            raise ValueError(
                f"Payment {payment_id} has method='{payment.method}' and cannot "
                f"be reversed through this endpoint. Credit adjustment payments "
                f"are managed by the credit ledger system."
            )

        result = PaymentVoidResult(
            payment_id=payment_id,
            amount=payment.amount,
            void_reason=reason,
        )

        # ── Step 3: Reverse each active allocation ─────────────────────────────
        active_allocations = [a for a in payment.allocations if not a.is_reversed]

        if not active_allocations:
            logger.warning(
                "Payment id=%s has no active allocations to reverse. "
                "Voiding anyway. school_id=%s",
                payment_id,
                school_id,
            )

        for allocation in active_allocations:
            reversal = await self._reverse_one_allocation(
                allocation=allocation,
                school_id=school_id,
                reversal_reason=reason,
            )
            result.reversed_allocations.append(reversal)
            result.total_reversed += reversal.amount_reversed

        # ── Step 4: Mark payment as voided ─────────────────────────────────────
        payment.is_voided = True
        payment.void_reason = reason
        payment.void_type = void_type 

        # ── Step 5: Flush ──────────────────────────────────────────────────────
        await self.session.flush()

        # ── Step 6: Commit ──────────────────────────────────────────────────────
        await self.session.commit()

        logger.info(
            "Payment voided: id=%s amount=%s school=%s reversed_by=%s "
            "reason=%r total_reversed=%s invoices=%s",
            payment_id,
            payment.amount,
            school_id,
            reversed_by,
            reason,
            result.total_reversed,
            result.invoices_affected,
        )
        return result

    # =========================================================================
    # Private helpers
    # =========================================================================

    async def _reverse_one_allocation(
        self,
        allocation: Any,
        school_id: int,
        reversal_reason: str,
    ) -> AllocationReversalResult:
        """
        Reverse a single PaymentAllocation.

        Exact sequence (all within the outer transaction — no commit here):
            3a  Mark allocation.is_reversed = True
            3b  Atomic invoice.amount_paid decrement (raw UPDATE — prevents race)
            3c  flush() + refresh(invoice, ["balance_due"])
            3d  invoice.invalidate_pdf_cache()
            3e  Recompute and update invoice status
        """
        invoice = await self.invoice_repo.get_invoice(
            allocation.invoice_id, school_id
        )
        if invoice is None:
            # Invoice was deleted (should not happen — but be defensive)
            logger.error(
                "PaymentAllocation id=%s references invoice_id=%s "
                "which does not exist in school_id=%s — skipping",
                allocation.id,
                allocation.invoice_id,
                school_id,
            )
            return AllocationReversalResult(
                allocation_id=allocation.id,
                invoice_id=allocation.invoice_id,
                invoice_number="UNKNOWN",
                amount_reversed=allocation.amount_allocated,
                new_invoice_status="unknown",
                new_balance_due=_ZERO,
            )

        amount = Decimal(str(allocation.amount_allocated))

        # 3a: Mark allocation as reversed
        allocation.is_reversed = True
        allocation.reversed_at = dt.datetime.now(dt.timezone.utc)
        allocation.reversal_reason = reversal_reason

        # 3b: Atomic decrement of invoice.amount_paid
        await self._decrement_amount_paid(
            invoice_id=invoice.id,
            school_id=school_id,
            amount=amount,
        )

        # 3c: Flush + refresh balance_due from DB computed column
        await self.session.flush()
        await self.session.refresh(invoice, ["balance_due"])

        # 3d: Invalidate PDF cache — financial state changed
        invoice.invalidate_pdf_cache()
        await self.session.flush()

        # 3e: Recompute invoice status
        new_status = self._compute_status_after_reversal(invoice)
        if new_status != invoice.status:
            await self.invoice_repo.update_status(
                invoice_id=invoice.id,
                school_id=school_id,
                new_status=new_status,
            )
            logger.info(
                "Invoice id=%s status %s → %s after reversal. school=%s",
                invoice.id,
                invoice.status,
                new_status,
                school_id,
            )

        new_balance_due = Decimal(str(invoice.balance_due or "0"))

        return AllocationReversalResult(
            allocation_id=allocation.id,
            invoice_id=invoice.id,
            invoice_number=invoice.invoice_number,
            amount_reversed=amount,
            new_invoice_status=new_status,
            new_balance_due=new_balance_due,
        )

    async def _decrement_amount_paid(
        self,
        invoice_id: int,
        school_id: int,
        amount: Decimal,
    ) -> None:
        """
        Atomically decrement invoice.amount_paid using a raw UPDATE.

        Uses the same atomic pattern as increment_amount_paid() in InvoiceRepository
        to prevent race conditions when multiple concurrent reversals hit the
        same invoice.

        Floors at 0 to prevent going negative due to any rounding edge case.
        """
        stmt = text(
            """
            UPDATE invoices
            SET    amount_paid = GREATEST(0, amount_paid - :amount),
                   updated_at  = NOW()
            WHERE  id        = :invoice_id
              AND  school_id = :school_id
            """
        )
        await self.session.execute(
            stmt,
            {
                "amount": amount,
                "invoice_id": invoice_id,
                "school_id": school_id,
            },
        )

    def _compute_status_after_reversal(self, invoice: Any) -> str:
        """
        Compute the correct invoice status after a reversal decrement.

        Rules (applied in priority order):
            balance_due == 0                                   → "paid"
            0 < balance_due < total_amount                     → "partial"
            balance_due == total_amount AND due_date < today   → "overdue"
            balance_due == total_amount AND due_date >= today  → "issued"

        "cancelled" invoices should never reach reversal — the reversal
        guard at the payment level prevents this (a cancelled invoice has
        no active allocations by definition).
        """
        balance_due = Decimal(str(invoice.balance_due or "0"))
        total_amount = Decimal(str(invoice.total_amount or "0"))
        today = dt.date.today()

        if balance_due <= _ZERO:
            return "paid"

        if balance_due < total_amount:
            return "partial"

        # balance_due == total_amount: no payments remain
        due_date = getattr(invoice, "due_date", None)
        if isinstance(due_date, dt.datetime):
            due_date = due_date.date()
        # In unit tests, due_date may be an untyped MagicMock.
        # Treat unknown/non-date values as "not overdue" and default to issued.
        if due_date is not None and not isinstance(due_date, dt.date):
            due_date = None

        if due_date is not None and due_date < today:
            return "overdue"

        return "issued"
