"""
Finance Module — Payment Service
===================================
Business logic for recording, allocating, and reconciling payments.

Offline flow (Cash/NEFT/Cheque/DD/UPI at school):
  1. Validate invoice is issued/partial AND amount > 0 AND amount <= balance_due
  2. If channel == cash_at_school → generate receipt_number from sequence (SELECT FOR UPDATE)
  3. Insert Payment (is_offline=True)
  4. Call allocate_payment_to_invoice()
  5. UPDATE invoices SET amount_paid = amount_paid + amount (atomic)
  6. session.flush()
  7. await session.refresh(invoice, ["balance_due"])   ← CRITICAL
  8. invoice.invalidate_pdf_cache()
  9. Update invoice status (issued→partial or partial/issued→paid)
  10. session.commit()

Online flow (Razorpay) — orchestrated by RazorpayWebhookService.
PaymentService.record_online_payment() is called from the async
background task after webhook verification.

Allocation:
  allocate_payment_to_invoice() validates:
  - payment.unallocated >= amount  → raises PaymentOverAllocationError
  - invoice.balance_due >= amount  → raises PaymentAmountMismatchError
  Then inserts PaymentAllocation and atomically increments amount_paid.

Reversal (future Sprint):
  reverse_allocation() decrements amount_paid, refreshes balance_due,
  updates invoice status, and marks allocation as reversed.

Invariants:
  - balance_due is NEVER assigned directly (DB computed column)
  - Always refresh(invoice, ["balance_due"]) after any amount_paid change
  - Always call invoice.invalidate_pdf_cache() after any financial change
  - Never hard-delete payments (is_voided=True for corrections)
  - Decimal everywhere — no float in financial math
"""

from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING, Any

from app.core.exceptions import DuplicateResourceError, ResourceNotFoundError
from app.core.logging import get_logger
from app.modules.finance.constants import INVOICE_STATUS_TRANSITIONS
from app.modules.finance.exceptions import (
    InvoiceTerminalError,
    PaymentAmountMismatchError,
    PaymentOverAllocationError,
)
from app.modules.finance.repositories import (
    InvoiceRepository,
    PaymentAllocationRepository,
    PaymentRepository,
    ReceiptBookSequenceRepository,
)
from app.modules.finance.schemas.payment import OfflinePaymentCreate

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = get_logger(__name__)

_ZERO = Decimal("0.00")

# Channels that generate a physical receipt with a serial number
_RECEIPT_CHANNELS = {"cash_at_school"}

# Invoice statuses that can receive a payment
_PAYABLE_STATUSES = {"issued", "partial", "overdue"}

_PAISA_TOLERANCE = Decimal("0.01")


class PaymentService:
    """
    Business logic for all payment operations.
    Owns session.commit() / session.rollback().
    """

    def __init__(self, session: "AsyncSession") -> None:
        self.session = session
        self.payment_repo = PaymentRepository(session)
        self.allocation_repo = PaymentAllocationRepository(session)
        self.invoice_repo = InvoiceRepository(session)
        self.receipt_seq_repo = ReceiptBookSequenceRepository(session)

    # =========================================================================
    # Offline Payment Recording
    # =========================================================================

    async def record_offline_payment(
        self,
        school_id: int,
        invoice_id: int,
        amount: Decimal,
        channel: str,
        payment_date: Any,
        recorded_by: str,
        academic_year_id: int | None = None,
        student_id: int | None = None,
        method: str | None = None,
        reference_number: str | None = None,
        cheque_number: str | None = None,
        bank_name: str | None = None,
        notes: str | None = None,
        component_id: int | None = None,
        body: OfflinePaymentCreate | None = None,
    ) -> Any:
        """
        Record an offline payment (cash/NEFT/cheque/DD/UPI at school).

        Exact flow from handoff Section 12 Offline Flow:
          1. Validate invoice payable and amount fits balance_due
          2. Generate receipt_number if cash_at_school (SELECT FOR UPDATE)
          3. Insert Payment
          4. allocate_payment_to_invoice()
          5. Atomic amount_paid increment + flush + refresh balance_due
          6. Invalidate PDF cache
          7. Update invoice status
          8. Commit

        Args:
            school_id: Tenant key (from JWT).
            invoice_id: Invoice being paid.
            amount: Amount being paid (Decimal, > 0, <= balance_due).
            channel: PaymentChannel enum value.
            academic_year_id: For receipt sequence lookup.
            student_id: For payment record.
            payment_date: Date of payment (date object).
            recorded_by: User UUID of accountant recording this.
            reference_number: UTR/UPI ref/bank ref.
            cheque_number: For cheque/DD payments.
            bank_name: For NEFT/cheque/DD.
            notes: Free-text notes.
            component_id: For component-level allocation (school_choice mode).

        Returns:
            The created Payment ORM instance (with invoice attached).

        Raises:
            ResourceNotFoundError: Invoice not found.
            InvoiceTerminalError: Invoice is paid or cancelled.
            ValueError: amount <= 0.
            PaymentAmountMismatchError: amount > invoice.balance_due.
        """
        
        # --- Validation ---
        if amount <= _ZERO:
            raise ValueError(f"Payment amount must be positive. Got: {amount}")

        invoice = await self.invoice_repo.get_invoice(invoice_id, school_id)
        if invoice is None:
            raise ResourceNotFoundError("Invoice", str(invoice_id))

        if invoice.status not in _PAYABLE_STATUSES:
            raise InvoiceTerminalError(invoice_id, invoice.status)

        # Resolve student_id and academic_year_id from invoice if not provided
        if student_id is None:
            student_id = invoice.student_id
        if academic_year_id is None:
            academic_year_id = invoice.academic_year_id

        balance_due = Decimal(str(invoice.balance_due))
        if amount > balance_due:
            raise PaymentAmountMismatchError(
                invoice_id=invoice_id,
                expected_paise=int(balance_due * 100),
                received_paise=int(amount * 100),
            )

        # --- Receipt number (SELECT FOR UPDATE — prevents duplicates) ---
        receipt_number: str | None = None
        if channel in _RECEIPT_CHANNELS:
            receipt_number = await self.receipt_seq_repo.get_next_receipt_number(
                school_id=school_id,
                academic_year_id=academic_year_id,
            )

        # --- Insert Payment ---
        resolved_method = method or (body.method if body is not None else channel)
        payment_data: dict = {
            "student_id": student_id,
            "invoice_id": invoice_id,
            "academic_year_id": academic_year_id,
            "amount": amount,
            "method": resolved_method,
            "payment_channel": channel,
            "is_offline": True,
            "payment_date": payment_date,
            "receipt_number": receipt_number,
            "reference_number": reference_number,
            "cheque_number": cheque_number,
            "bank_name": bank_name,
            "notes": notes,
            "recorded_by": recorded_by,
            "is_voided": False,
            "gateway_payment_id": None,
            "payer_type": body.payer_type if body is not None else "parent",
            "payer_name": body.payer_name if body is not None else None,
            "payer_reference": body.payer_reference if body is not None else None,
        }
        payment = await self.payment_repo.create_payment(school_id, payment_data)
        await self.session.flush()

        # --- Allocate payment to invoice ---
        await self._allocate_and_update_invoice(
            payment_id=payment.id,
            invoice=invoice,
            amount=amount,
            school_id=school_id,
            component_id=component_id,
        )

        await self.session.commit()

        logger.info(
            "Recorded offline payment id=%s invoice=%s amount=%s "
            "channel='%s' receipt='%s' school=%s",
            payment.id,
            invoice_id,
            amount,
            channel,
            receipt_number,
            school_id,
        )
        return payment

    # =========================================================================
    # Online Payment (Razorpay — called by webhook service)
    # =========================================================================

     
    async def record_multi_invoice_offline_payment(
        self,
        school_id: int,
        student_id: int,
        academic_year_id: int,
        total_amount: Decimal,
        channel: str,
        method: str,
        payment_date: Any,
        allocations: list[dict],   # [{invoice_id, amount, component_id?, notes?}]
        recorded_by: str,
        reference_number: str | None = None,
        notes: str | None = None,
    ) -> tuple[Any, list[dict]]:
        """
        Record ONE offline payment that covers MULTIPLE invoices.
    
        Used when a parent sends a single NEFT/cheque that covers several
        outstanding fee invoices from the same student.
    
        Sequence:
            1. Validate total_amount > 0 and sum(allocations) == total_amount.
            2. Validate every invoice: exists, payable, amount <= balance_due.
            3. Generate receipt_number if cash_at_school (SELECT FOR UPDATE).
            4. Insert ONE Payment record.
            5. For each allocation (in order supplied):
                a. Insert PaymentAllocation
                b. Atomic invoice.amount_paid += amount
                c. flush() + refresh(invoice, ["balance_due"])
                d. invoice.invalidate_pdf_cache()
                e. Update invoice status
            6. commit()
            7. Return (payment, allocation_results)
    
        Args:
            school_id:        Tenant key (from JWT).
            student_id:       Student the payment is for.
            academic_year_id: For receipt book sequence.
            total_amount:     Full payment amount (Decimal).
            channel:          PaymentChannel value.
            method:           e.g. 'neft', 'cash'.
            payment_date:     Date of payment.
            allocations:      List of {invoice_id, amount, component_id?, notes?}.
            recorded_by:      Admin UUID.
            reference_number: UTR / cheque no / UPI ref.
            notes:            Free-text notes on the payment.
    
        Returns:
            (Payment ORM instance, list of allocation result dicts)
    
        Raises:
            ValueError:                 total_amount <= 0 or sum mismatch.
            ResourceNotFoundError:      Any invoice not found.
            InvoiceTerminalError:       Any invoice is paid/cancelled.
            PaymentAmountMismatchError: Any allocation.amount > invoice.balance_due.
        """
        if total_amount <= _ZERO:
            raise ValueError(f"Payment amount must be positive. Got: {total_amount}")
    
        # ── Step 1: Validate allocation sum == total_amount ────────────────────────
        alloc_sum = sum(Decimal(str(a["amount"])) for a in allocations)
        diff = abs(alloc_sum - total_amount)
        if diff > _PAISA_TOLERANCE:
            raise ValueError(
                f"Sum of allocations ({alloc_sum}) does not match "
                f"total_amount ({total_amount}). Difference: {diff}."
            )
    
        # ── Step 2: Pre-validate all invoices ──────────────────────────────────────
        invoices: list[Any] = []
        for alloc in allocations:
            invoice = await self.invoice_repo.get_invoice(
                alloc["invoice_id"], school_id
            )
            if invoice is None:
                raise ResourceNotFoundError("Invoice", str(alloc["invoice_id"]))
    
            if invoice.status in ("paid", "cancelled"):
                raise InvoiceTerminalError(alloc["invoice_id"], invoice.status)
    
            if invoice.status not in _PAYABLE_STATUSES:
                raise ValueError(
                    f"Invoice {alloc['invoice_id']} has status='{invoice.status}' "
                    f"which cannot receive a payment."
                )
    
            alloc_amount = Decimal(str(alloc["amount"]))
            balance_due = Decimal(str(invoice.balance_due))
            if alloc_amount > balance_due + _PAISA_TOLERANCE:
                raise PaymentAmountMismatchError(
                    invoice_id=alloc["invoice_id"],
                    expected_paise=int(balance_due * 100),
                    received_paise=int(alloc_amount * 100),
                )
            invoices.append(invoice)
    
        # ── Step 3: Receipt number (SELECT FOR UPDATE) ─────────────────────────────
        receipt_number: str | None = None
        if channel in _RECEIPT_CHANNELS:
            receipt_number = await self.receipt_seq_repo.get_next_receipt_number(
                school_id=school_id,
                academic_year_id=academic_year_id,
            )
    
        # ── Step 4: Insert Payment ─────────────────────────────────────────────────
        payment_data: dict = {
            "student_id": student_id,
            "academic_year_id": academic_year_id,
            "amount": total_amount,
            "currency": "INR",
            "payment_date": payment_date,
            "method": method,
            "payment_channel": channel,
            "is_offline": True,
            "receipt_number": receipt_number,
            "reference_number": reference_number,
            "notes": notes,
            "recorded_by": recorded_by,
            "status": "completed",
            "is_voided": False,
        }
        payment = await self.payment_repo.create_payment(school_id, payment_data)
        await self.session.flush()
    
        # ── Step 5: Allocate to each invoice ──────────────────────────────────────
        allocation_results: list[dict] = []
    
        for alloc, invoice in zip(allocations, invoices):
            alloc_amount = Decimal(str(alloc["amount"]))
            component_id = alloc.get("component_id")
            alloc_notes = alloc.get("notes")
    
            # Insert allocation
            await self.allocation_repo.create_allocation(
                school_id=school_id,
                data={
                    "payment_id": payment.id,
                    "invoice_id": invoice.id,
                    "amount_allocated": alloc_amount,
                    "component_id": component_id,
                    "notes": alloc_notes,
                    "is_reversed": False,
                },
            )
    
            # Atomic increment (same pattern as single-invoice flow)
            await self.invoice_repo.increment_amount_paid(
                invoice_id=invoice.id,
                school_id=school_id,
                amount=alloc_amount,
            )
            await self.session.flush()
            await self.session.refresh(invoice, ["balance_due"])
            invoice.invalidate_pdf_cache()
            await self.session.flush()
    
            # Status transition
            new_status = self._compute_new_status(invoice)
            if new_status != invoice.status:
                await self.invoice_repo.update_status(
                    invoice_id=invoice.id,
                    school_id=school_id,
                    new_status=new_status,
                )
    
            allocation_results.append({
                "invoice_id": invoice.id,
                "invoice_number": invoice.invoice_number,
                "amount_allocated": alloc_amount,
                "new_invoice_status": new_status,
                "new_balance_due": Decimal(str(invoice.balance_due or "0")),
            })
    
        await self.session.commit()
    
        logger.info(
            "Multi-invoice payment: id=%s total=%s channel='%s' "
            "invoices=%s school=%s",
            payment.id,
            total_amount,
            channel,
            [a["invoice_id"] for a in allocations],
            school_id,
        )
        return payment, allocation_results
    
    
    async def allocate_payment_to_multiple_invoices(
        self,
        school_id: int,
        payment_id: int,
        allocations: list[dict],   # [{invoice_id, amount, component_id?, notes?}]
    ) -> list[dict]:
        """
        Allocate an existing payment across MULTIPLE invoices.
    
        Used when a payment was recorded without specifying invoice splits
        (e.g. online payment, or an advance that must now be distributed).
    
        Validation:
            sum(allocations) <= payment.unallocated_amount
            each allocation.amount <= invoice.balance_due
    
        Args:
            school_id:   Tenant key (from JWT).
            payment_id:  Existing payment to allocate.
            allocations: [{invoice_id, amount, component_id?, notes?}]
    
        Returns:
            List of allocation result dicts.
    
        Raises:
            ResourceNotFoundError:    Payment or invoice not found.
            PaymentOverAllocationError: sum > payment.unallocated.
            PaymentAmountMismatchError: Any amount > invoice.balance_due.
        """
        # Load payment
        payment = await self.payment_repo.get_payment(payment_id, school_id)
        if payment is None:
            raise ResourceNotFoundError("Payment", str(payment_id))
    
        # Total requested allocation
        total_requested = sum(Decimal(str(a["amount"])) for a in allocations)
    
        # Check unallocated balance
        unallocated = await self.payment_repo.get_unallocated_amount(
            payment_id=payment_id,
            school_id=school_id,
        )
        if total_requested > unallocated + _PAISA_TOLERANCE:
            raise PaymentOverAllocationError(
                payment_id=payment_id,
                requested=str(total_requested),
                available=str(unallocated),
            )
    
        allocation_results: list[dict] = []
    
        for alloc in allocations:
            invoice = await self.invoice_repo.get_invoice(
                alloc["invoice_id"], school_id
            )
            if invoice is None:
                raise ResourceNotFoundError("Invoice", str(alloc["invoice_id"]))
    
            alloc_amount = Decimal(str(alloc["amount"]))
            balance_due = Decimal(str(invoice.balance_due))
    
            if alloc_amount > balance_due + _PAISA_TOLERANCE:
                raise PaymentAmountMismatchError(
                    invoice_id=alloc["invoice_id"],
                    expected_paise=int(balance_due * 100),
                    received_paise=int(alloc_amount * 100),
                )
    
            await self.allocation_repo.create_allocation(
                school_id=school_id,
                data={
                    "payment_id": payment_id,
                    "invoice_id": invoice.id,
                    "amount_allocated": alloc_amount,
                    "component_id": alloc.get("component_id"),
                    "notes": alloc.get("notes"),
                    "is_reversed": False,
                },
            )
    
            await self.invoice_repo.increment_amount_paid(
                invoice_id=invoice.id,
                school_id=school_id,
                amount=alloc_amount,
            )
            await self.session.flush()
            await self.session.refresh(invoice, ["balance_due"])
            invoice.invalidate_pdf_cache()
            await self.session.flush()
    
            new_status = self._compute_new_status(invoice)
            if new_status != invoice.status:
                await self.invoice_repo.update_status(
                    invoice_id=invoice.id,
                    school_id=school_id,
                    new_status=new_status,
                )
    
            allocation_results.append({
                "invoice_id": invoice.id,
                "invoice_number": invoice.invoice_number,
                "amount_allocated": alloc_amount,
                "new_invoice_status": new_status,
                "new_balance_due": Decimal(str(invoice.balance_due or "0")),
            })
    
        await self.session.commit()
    
        logger.info(
            "Multi-invoice allocation: payment_id=%s invoices=%s school=%s",
            payment_id,
            [a["invoice_id"] for a in allocations],
            school_id,
        )
        return allocation_results
 

    async def record_online_payment(
        self,
        school_id: int,
        invoice_id: int,
        amount: Decimal,
        gateway_payment_id: str,
        gateway_order_id: str,
        academic_year_id: int,
        student_id: int,
        payment_date: Any,
        channel: str = "online_razorpay",
    ) -> Any:
        """
        Record a Razorpay payment after webhook verification.
        Called by RazorpayWebhookService in an async background task.

        Does NOT generate a receipt_number (Razorpay confirmation is the receipt).

        Raises:
            PaymentAmountMismatchError: amount != invoice.total_amount
                (rare — Razorpay rounding or multi-currency edge case).
        """
        invoice = await self.invoice_repo.get_invoice(invoice_id, school_id)
        if invoice is None:
            raise ResourceNotFoundError("Invoice", str(invoice_id))

        if invoice.status not in _PAYABLE_STATUSES:
            raise InvoiceTerminalError(invoice_id, invoice.status)

        existing = await self.payment_repo.get_by_gateway_payment_id(
            gateway_payment_id, school_id
        )
        if existing is not None:
            return existing

        payment_data: dict = {
            "student_id": student_id,
            "invoice_id": invoice_id,
            "academic_year_id": academic_year_id,
            "amount": amount,
            "payment_channel": channel,
            "is_offline": False,
            "payment_date": payment_date,
            "receipt_number": None,
            "gateway_transaction_id": gateway_payment_id,
            "gateway_order_id": gateway_order_id,
            "is_voided": False,
        }
        try:
            payment = await self.payment_repo.create_payment(school_id, payment_data)
        except DuplicateResourceError:
            dup = await self.payment_repo.get_by_gateway_payment_id(
                gateway_payment_id, school_id
            )
            if dup is not None:
                return dup
            raise
        await self.session.flush()

        await self._allocate_and_update_invoice(
            payment_id=payment.id,
            invoice=invoice,
            amount=amount,
            school_id=school_id,
            component_id=None,
        )

        await self.session.commit()

        logger.info(
            "Recorded online payment id=%s gateway_payment_id='%s' "
            "invoice=%s amount=%s school=%s",
            payment.id,
            gateway_payment_id,
            invoice_id,
            amount,
            school_id,
        )
        return payment

    # =========================================================================
    # Explicit Allocation (for school_choice partial allocation)
    # =========================================================================

    async def allocate_payment_to_invoice(
        self,
        school_id: int,
        payment_id: int,
        invoice_id: int,
        amount: Decimal,
        component_id: int | None = None,
    ) -> Any:
        """
        Explicitly allocate an existing payment to an invoice.
        Used for school_choice partial allocation mode where the accountant
        specifies per-component allocations manually.

        Validates:
          - payment.unallocated >= amount
          - invoice.balance_due >= amount

        Raises:
            PaymentOverAllocationError: Payment doesn't have enough unallocated.
            PaymentAmountMismatchError: Invoice balance too low.
        """
        invoice = await self.invoice_repo.get_invoice(invoice_id, school_id)
        if invoice is None:
            raise ResourceNotFoundError("Invoice", str(invoice_id))

        await self._allocate_and_update_invoice(
            payment_id=payment_id,
            invoice=invoice,
            amount=amount,
            school_id=school_id,
            component_id=component_id,
        )

        await self.session.commit()
        logger.info(
            "Allocated payment_id=%s to invoice_id=%s amount=%s school=%s",
            payment_id,
            invoice_id,
            amount,
            school_id,
        )
        return await self.invoice_repo.get_invoice(invoice_id, school_id)

    # =========================================================================
    # Payment Queries
    # =========================================================================

    async def get_payment(
        self,
        payment_id: int,
        school_id: int,
    ) -> Any:
        """Get a payment with allocations."""
        payment = await self.payment_repo.get_with_allocations(payment_id, school_id)
        if payment is None:
            raise ResourceNotFoundError("Payment", str(payment_id))
        return payment

    async def list_payments_for_student(
        self,
        student_id: int,
        school_id: int,
        *,
        academic_year_id: int | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> list[Any]:
        """List all non-voided payments for a student."""
        return await self.payment_repo.list_for_student(
            student_id=student_id,
            school_id=school_id,
            academic_year_id=academic_year_id,
            offset=offset,
            limit=limit,
        )

    async def list_payments_for_school(
        self,
        school_id: int,
        *,
        academic_year_id: int | None = None,
        channel: str | None = None,
        date_from: Any | None = None,
        date_to: Any | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[Any]:
        """List payments for a school with filters. Used by cash book report."""
        return await self.payment_repo.list_for_school(
            school_id=school_id,
            academic_year_id=academic_year_id,
            channel=channel,
            date_from=date_from,
            date_to=date_to,
            offset=offset,
            limit=limit,
        )

    # =========================================================================
    # Private helpers
    # =========================================================================

    async def _allocate_and_update_invoice(
        self,
        payment_id: int,
        invoice: Any,
        amount: Decimal,
        school_id: int,
        component_id: int | None,
    ) -> None:
        """
        Core allocation sequence (from handoff Section 12 Payment Allocation):

          1. Check payment unallocated balance >= amount
          2. Check invoice balance_due >= amount
          3. Insert PaymentAllocation
          4. Atomically increment invoice.amount_paid
          5. flush() then refresh(invoice, ["balance_due"])
          6. invoice.invalidate_pdf_cache()
          7. Update invoice status based on new balance_due

        All steps within the caller's transaction — no commit here.
        """
        # 1. Check payment unallocated balance
        unallocated = await self.payment_repo.get_unallocated_amount(
            payment_id=payment_id,
            school_id=school_id,
        )
        if amount > unallocated:
            raise PaymentOverAllocationError(
                payment_id=payment_id,
                requested=str(amount),
                available=str(unallocated),
            )

        # 2. Check invoice balance
        balance_due = Decimal(str(invoice.balance_due))
        if amount > balance_due:
            raise PaymentAmountMismatchError(
                invoice_id=invoice.id,
                expected_paise=int(balance_due * 100),
                received_paise=int(amount * 100),
            )

        # 3. Insert PaymentAllocation
        await self.allocation_repo.create_allocation(
            school_id=school_id,
            data={
                "payment_id": payment_id,
                "invoice_id": invoice.id,
                "amount_allocated": amount,
                "component_id": component_id,
                "is_reversed": False,
            },
        )

        # 4. Atomically increment invoice.amount_paid (prevents read-modify-write race)
        await self.invoice_repo.increment_amount_paid(
            invoice_id=invoice.id,
            school_id=school_id,
            amount=amount,
        )

        # 5. flush + refresh balance_due from DB computed column
        await self.session.flush()
        await self.session.refresh(invoice, ["balance_due"])

        # 6. Invalidate PDF cache — financial state changed
        invoice.invalidate_pdf_cache()
        await self.session.flush()

        # 7. Update status
        new_status = self._compute_new_status(invoice)
        if new_status != invoice.status:
            await self.invoice_repo.update_status(
                invoice_id=invoice.id,
                school_id=school_id,
                new_status=new_status,
            )
            logger.info(
                "Invoice id=%s status %s → %s school=%s",
                invoice.id,
                invoice.status,
                new_status,
                school_id,
            )

    def _compute_new_status(self, invoice: Any) -> str:
        """
        Determine the correct invoice status after a payment.

        Rules:
          balance_due == 0  → 'paid'
          balance_due >  0  → 'partial'
          (overdue stays overdue if still balance_due > 0)
        """
        balance_due = Decimal(str(invoice.balance_due or "0"))
        if balance_due <= _ZERO:
            return "paid"
        # If was 'issued', now has partial payment → 'partial'
        if invoice.status in {"issued", "overdue"}:
            return "partial"
        return invoice.status  # already 'partial', keep it
