"""
Finance Module — Payment Repositories

Repositories:
  ReceiptBookSequenceRepository — receipt_book_sequences
  PaymentRepository             — payments
  PaymentAllocationRepository   — payment_allocations

Critical domain rules (handoff Sections 12, 5.4):

  1. get_next_receipt_number() uses SELECT ... FOR UPDATE on
     receipt_book_sequences to prevent two concurrent offline cash
     payments generating the same receipt number.

  2. get_unallocated_amount() computes: payment.amount - SUM(allocations).
     Used by PaymentService to guard against over-allocation
     (PaymentOverAllocationError).

  3. After recording a payment and updating invoice.amount_paid,
     ALWAYS call session.refresh(invoice, ["balance_due"]) — the
     balance_due computed column must be re-read from the DB.

  4. Never hard-delete payments or allocations — finance records are
     legal artefacts. Use is_voided or status transitions.
"""

from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import and_, func, select, text, update
from sqlalchemy.orm import selectinload

from app.core.logging import get_logger
from app.db.base_repository import BaseRepository
from app.modules.finance.models import (
    Payment,
    PaymentAllocation,
    ReceiptBookSequence,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = get_logger(__name__)


# ===========================================================================
# 1. ReceiptBookSequenceRepository
# ===========================================================================

class ReceiptBookSequenceRepository(BaseRepository[ReceiptBookSequence]):
    """
    Data-access layer for :class:`ReceiptBookSequence`.

    Manages the running serial number for cash receipt books.
    One row per (school, academic_year). Incremented atomically
    using SELECT FOR UPDATE to prevent duplicate receipt numbers
    under concurrent offline payment recording.

    Format: {prefix}/{academic_year_label}/{padded_sequence}
    Example: RCP/2025-26/000047
    """

    model = ReceiptBookSequence
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "id"
    default_order_desc = False

    async def get_next_receipt_number(
        self,
        school_id: int,
        academic_year_id: int,
    ) -> str:
        """
        Atomically increment the receipt sequence and return the formatted
        receipt number.

        Uses SELECT ... FOR UPDATE to lock the row before incrementing.
        This prevents two concurrent offline cash payments from generating
        the same receipt number — the most common race condition in school
        accountant workflows where multiple desks collect fees simultaneously.

        The UPDATE is flushed immediately within the current transaction.
        If the outer transaction rolls back, the increment rolls back too.

        Returns:
            Formatted receipt number, e.g. "RCP/2025-26/000047"

        Raises:
            ValueError: If no receipt book sequence row exists for this
                school+year (sequence must be initialised on academic year
                creation).
        """
        # Lock the row
        lock_stmt = (
            select(ReceiptBookSequence)
            .where(
                ReceiptBookSequence.school_id == school_id,
                ReceiptBookSequence.academic_year_id == academic_year_id,
            )
            .with_for_update()
        )
        result = await self.session.execute(lock_stmt)
        seq_row = result.scalar_one_or_none()

        if seq_row is None:
            raise ValueError(
                f"No receipt book sequence configured for school_id={school_id} "
                f"academic_year_id={academic_year_id}. "
                "Ensure the academic year setup creates a receipt sequence row."
            )

        # Increment
        seq_row.last_sequence += 1
        new_seq = seq_row.last_sequence
        prefix = seq_row.prefix or "RCP"
        await self.session.flush()

        # Fetch academic year label for formatting
        year_label_stmt = text(
            "SELECT year_label FROM academic_years WHERE id = :aid"
        )
        yr_result = await self.session.execute(
            year_label_stmt, {"aid": academic_year_id}
        )
        year_label_row = yr_result.one_or_none()
        year_label = year_label_row[0] if year_label_row else str(academic_year_id)

        receipt_number = f"{prefix}/{year_label}/{str(new_seq).zfill(6)}"
        return receipt_number

    async def get_sequence(
        self,
        school_id: int,
        academic_year_id: int,
    ) -> ReceiptBookSequence | None:
        """
        Peek at the current sequence without incrementing.
        Used by admin screens to display the last-used receipt number.
        """
        stmt = (
            select(ReceiptBookSequence)
            .where(
                ReceiptBookSequence.school_id == school_id,
                ReceiptBookSequence.academic_year_id == academic_year_id,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def create_sequence(
        self,
        school_id: int,
        data: dict[str, Any],
    ) -> ReceiptBookSequence:
        """
        Initialise a receipt book sequence for a school+year.
        Called during academic year setup.
        """
        return await self.create(
            {**data, "school_id": school_id},
            resource_type="ReceiptBookSequence",
            conflicting_field="school_id, academic_year_id",
        )


# ===========================================================================
# 2. PaymentRepository
# ===========================================================================

class PaymentRepository(BaseRepository[Payment]):
    """
    Data-access layer for :class:`Payment`.

    A Payment is a recorded financial transaction. It can cover one or
    more invoices via PaymentAllocation.

    Two channels:
      - Online (Razorpay): is_offline=False. Reconciled via webhook.
      - Offline (cash/NEFT/cheque/DD/UPI): is_offline=True. Recorded
        manually by accountant. May generate a receipt_number.

    Payments are never hard-deleted. Incorrect payments are voided
    (is_voided=True) with a void_reason, and the allocations are reversed
    by PaymentService.reverse_allocation().
    """

    model = Payment
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "payment_date"
    default_order_desc = True

    async def get_payment(
        self,
        payment_id: int,
        school_id: int,
    ) -> Payment | None:
        """Get a payment by ID within a school."""
        return await self.get(payment_id, school_id=school_id)

    async def get_with_allocations(
        self,
        payment_id: int,
        school_id: int,
    ) -> Payment | None:
        """
        Get a payment with all allocation records eager-loaded.
        Used by payment detail view and reconciliation screens.
        """
        stmt = (
            select(Payment)
            .where(
                Payment.id == payment_id,
                Payment.school_id == school_id,
            )
            .options(selectinload(Payment.allocations))
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_gateway_payment_id(
        self,
        gateway_payment_id: str,
        school_id: int,
    ) -> Payment | None:
        """
        Find a payment by its Razorpay payment_id.
        Used by the webhook handler to check for duplicate webhooks
        (handoff Section 13, Step 2: check if event_id already exists).
        """
        stmt = (
            select(Payment)
            .where(
                Payment.gateway_transaction_id == gateway_payment_id,
                Payment.school_id == school_id,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_payments_for_invoice(
        self,
        invoice_id: int,
        school_id: int,
    ) -> list[Payment]:
        """
        Return all non-voided payments linked to an invoice via allocations.

        Used by:
          - Invoice detail view (shows payment history)
          - Partial payment reversal workflow
          - Receipt generation
        """
        stmt = (
            select(Payment)
            .join(PaymentAllocation, Payment.id == PaymentAllocation.payment_id)
            .where(
                PaymentAllocation.invoice_id == invoice_id,
                Payment.school_id == school_id,
            )
            .order_by(Payment.payment_date.desc())
        )
        if hasattr(Payment, "is_voided"):
            stmt = stmt.where(Payment.is_voided.is_(False))
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_unallocated_amount(
        self,
        payment_id: int,
        school_id: int,
    ) -> Decimal:
        """
        Compute how much of this payment is still unallocated.

        Formula:
          unallocated = payment.amount - SUM(payment_allocations.amount_allocated)

        Used by PaymentService.allocate_payment_to_invoice() to validate
        that the requested allocation does not exceed the unallocated balance.
        Raises PaymentOverAllocationError if amount > unallocated.

        Returns Decimal("0.00") if the payment is fully allocated.
        """
        # Get payment total
        payment = await self.get(payment_id, school_id=school_id)
        if payment is None:
            return Decimal("0.00")

        # Sum existing allocations
        allocated_stmt = (
            select(
                func.coalesce(
                    func.sum(PaymentAllocation.amount_allocated), 0
                )
            )
            .where(
                PaymentAllocation.payment_id == payment_id,
                PaymentAllocation.is_reversed.is_(False),
            )
        )
        result = await self.session.execute(allocated_stmt)
        allocated = Decimal(str(result.scalar_one()))

        unallocated = payment.amount - allocated
        # Guard against floating point drift — floor at 0
        return max(unallocated, Decimal("0.00"))

    async def list_for_student(
        self,
        student_id: int,
        school_id: int,
        *,
        academic_year_id: int | None = None,
        is_offline: bool | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> list[Payment]:
        """
        List all non-voided payments for a student, newest first.
        Used by parent app payment history and receipt book.
        """
        stmt = (
            self._base_query()
            .where(
                Payment.student_id == student_id,
                Payment.school_id == school_id,
            )
            .order_by(Payment.payment_date.desc(), Payment.id.desc())
        )
        if hasattr(Payment, "is_voided"):
            stmt = stmt.where(Payment.is_voided.is_(False))
        if academic_year_id is not None:
            stmt = stmt.where(Payment.academic_year_id == academic_year_id)
        if is_offline is not None:
            stmt = stmt.where(Payment.is_offline == is_offline)

        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_for_school(
        self,
        school_id: int,
        *,
        academic_year_id: int | None = None,
        channel: str | None = None,
        date_from: Any | None = None,
        date_to: Any | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[Payment]:
        """
        List payments for a school with date and channel filters.
        Used by fee collection report, cash book, and bank report.
        """
        stmt = (
            self._base_query()
            .where(
                Payment.school_id == school_id,
            )
            .order_by(Payment.payment_date.desc(), Payment.id.desc())
        )
        if hasattr(Payment, "is_voided"):
            stmt = stmt.where(Payment.is_voided.is_(False))
        if academic_year_id is not None:
            stmt = stmt.where(Payment.academic_year_id == academic_year_id)
        if channel is not None:
            stmt = stmt.where(Payment.payment_channel == channel)
        if date_from is not None:
            stmt = stmt.where(Payment.payment_date >= date_from)
        if date_to is not None:
            stmt = stmt.where(Payment.payment_date <= date_to)

        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create_payment(
        self,
        school_id: int,
        data: dict[str, Any],
    ) -> Payment:
        """
        Insert a payment record.

        Called by PaymentService.record_offline_payment() and
        RazorpayWebhookService.process_captured_event().
        """
        return await self.create(
            {**data, "school_id": school_id},
            resource_type="Payment",
            conflicting_field="gateway_transaction_id",
        )

    async def void_payment(
        self,
        payment_id: int,
        school_id: int,
        void_reason: str,
    ) -> Payment | None:
        """
        Mark a payment as voided.
        Voiding does NOT automatically reverse allocations — the service
        calls reverse_allocation() separately for each allocation, then
        decrements invoice.amount_paid and refreshes balance_due.
        """
        instance = await self.get(payment_id, school_id=school_id)
        if instance is None:
            return None
        if hasattr(instance, "is_voided"):
            instance.is_voided = True
            instance.void_reason = void_reason
        else:
            # Backward-compatible fallback for schemas without void flags.
            instance.error_description = void_reason
        await self.session.flush()
        return instance

    async def sum_collected_by_channel(
        self,
        school_id: int,
        academic_year_id: int,
        *,
        date_from: Any | None = None,
        date_to: Any | None = None,
    ) -> dict[str, Decimal]:
        """
        Return {channel: total_collected} breakdown.
        Used by cash book and bank report to separate cash vs NEFT vs UPI.
        """
        stmt = (
            select(Payment.payment_channel, func.sum(Payment.amount))
            .where(
                Payment.school_id == school_id,
                Payment.academic_year_id == academic_year_id,
            )
            .group_by(Payment.payment_channel)
        )
        if hasattr(Payment, "is_voided"):
            stmt = stmt.where(Payment.is_voided.is_(False))
        if date_from is not None:
            stmt = stmt.where(Payment.payment_date >= date_from)
        if date_to is not None:
            stmt = stmt.where(Payment.payment_date <= date_to)

        result = await self.session.execute(stmt)
        return {
            row[0]: Decimal(str(row[1])) for row in result.all()
        }


# ===========================================================================
# 3. PaymentAllocationRepository
# ===========================================================================

class PaymentAllocationRepository(BaseRepository[PaymentAllocation]):
    """
    Data-access layer for :class:`PaymentAllocation`.

    Links a Payment to the Invoice(s) it covers.
    One payment can be split across multiple invoices (rare but supported).
    One invoice can receive partial payments from multiple payments
    (common for instalment payers).

    Allocations are never hard-deleted. Incorrect allocations are reversed
    (is_reversed=True, reversed_at=now()) by PaymentService.
    After reversal, the corresponding invoice.amount_paid must be decremented
    and balance_due refreshed.
    """

    model = PaymentAllocation
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "created_at"
    default_order_desc = True

    async def get_allocation(
        self,
        allocation_id: int,
        school_id: int,
    ) -> PaymentAllocation | None:
        """Get an allocation by ID within a school."""
        return await self.get(allocation_id, school_id=school_id)

    async def list_by_payment(
        self,
        payment_id: int,
        school_id: int,
        *,
        include_reversed: bool = False,
    ) -> list[PaymentAllocation]:
        """
        Fetch all allocations for a payment.
        Used to show which invoices a payment was applied to.
        """
        stmt = (
            self._base_query()
            .where(
                PaymentAllocation.payment_id == payment_id,
                PaymentAllocation.school_id == school_id,
            )
            .order_by(PaymentAllocation.created_at.asc())
        )
        if not include_reversed:
            stmt = stmt.where(PaymentAllocation.is_reversed.is_(False))

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_by_invoice(
        self,
        invoice_id: int,
        school_id: int,
        *,
        include_reversed: bool = False,
    ) -> list[PaymentAllocation]:
        """
        Fetch all allocations for an invoice.
        Used to show the payment history on an invoice detail view.
        """
        stmt = (
            self._base_query()
            .where(
                PaymentAllocation.invoice_id == invoice_id,
                PaymentAllocation.school_id == school_id,
            )
            .order_by(PaymentAllocation.created_at.asc())
        )
        if not include_reversed:
            stmt = stmt.where(PaymentAllocation.is_reversed.is_(False))

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create_allocation(
        self,
        school_id: int,
        data: dict[str, Any],
    ) -> PaymentAllocation:
        """
        Record that a payment has been allocated to an invoice.

        The caller (PaymentService) must BEFORE calling this:
          1. Check payment.unallocated_amount >= amount_to_allocate
          2. Check invoice.balance_due >= amount_to_allocate

        After calling this:
          1. Update invoice.amount_paid += amount_to_allocate
          2. await session.flush()
          3. await session.refresh(invoice, ["balance_due"])
          4. invoice.invalidate_pdf_cache()
        """
        return await self.create(
            {**data, "school_id": school_id},
            resource_type="PaymentAllocation",
        )

    async def reverse_allocation(
        self,
        allocation_id: int,
        school_id: int,
        reversed_by: str,
        reason: str,
    ) -> PaymentAllocation | None:
        """
        Mark an allocation as reversed.

        After calling this, the service MUST:
          1. Decrement invoice.amount_paid by the allocation amount
          2. await session.flush()
          3. await session.refresh(invoice, ["balance_due"])
          4. invoice.invalidate_pdf_cache()
          5. Update invoice status if it was 'paid' → 'partial' or 'issued'

        The full allocation reversal workflow is documented in handoff
        Section 17 risk flag: PARTIAL PAYMENT REVERSAL.
        """
        instance = await self.get(allocation_id, school_id=school_id)
        if instance is None:
            return None
        instance.is_reversed = True
        instance.reversed_at = func.now()
        instance.reversal_reason = f"Reversed by {reversed_by}: {reason}"
        await self.session.flush()
        return instance

    async def sum_allocated_to_invoice(
        self,
        invoice_id: int,
        school_id: int,
    ) -> Decimal:
        """
        Sum of all non-reversed allocation amounts for an invoice.
        Should always equal invoice.amount_paid (DB computed from payments).
        Used by nightly reconciliation check:
          SELECT id FROM invoices WHERE balance_due != (total_amount - amount_paid)
        which should always return 0 rows.
        """
        stmt = (
            select(
                func.coalesce(
                    func.sum(PaymentAllocation.amount_allocated), 0
                )
            )
            .where(
                PaymentAllocation.invoice_id == invoice_id,
                PaymentAllocation.school_id == school_id,
                PaymentAllocation.is_reversed.is_(False),
            )
        )
        result = await self.session.execute(stmt)
        return Decimal(str(result.scalar_one()))

    async def get_component_allocation(
        self,
        payment_id: int,
        invoice_id: int,
        component_id: int,
        school_id: int,
    ) -> PaymentAllocation | None:
        """
        Find a specific component-level allocation.
        Used by school_choice partial payment mode where the accountant
        specifies per-component amounts.
        """
        stmt = (
            select(PaymentAllocation)
            .where(
                PaymentAllocation.payment_id == payment_id,
                PaymentAllocation.invoice_id == invoice_id,
                PaymentAllocation.component_id == component_id,
                PaymentAllocation.school_id == school_id,
                PaymentAllocation.is_reversed.is_(False),
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
