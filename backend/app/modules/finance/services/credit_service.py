"""
Finance Module — Credit Ledger Service
=========================================
Business logic for student credit balance management.

Gap 1: Advance Payment / Credit Balance (Sprint 9)
---------------------------------------------------
Indian schools commonly receive advance (lump-sum) payments at the start
of the year. If a parent pays Rs70,000 against Rs60,000 annual fees,
the Rs10,000 surplus must be tracked and auto-applied to future invoices.

Two entry points:
  1. add_credit()               — admin manually adds credit (advance payment)
  2. auto_apply_to_invoice()    — called by InvoiceGenerationService after Step 5
  3. apply_credit_to_invoice()  — manually apply to an already-issued invoice

Concurrency safety:
    _apply_credit_internal() acquires a PostgreSQL advisory lock via
    get_balance_for_update() BEFORE reading the balance or inserting a debit.
    This prevents two concurrent invoice generations for the same student
    from both seeing a positive balance and double-applying it.

System Payment design:
    Credit application creates a real Payment record (method='credit_adjustment',
    gateway_name='credit_ledger') and a PaymentAllocation. This keeps
    invoice.amount_paid consistent with the sum of all allocations (the
    reconciliation invariant: amount_paid == SUM(PaymentAllocation.amount_allocated)).

    Report filters that should EXCLUDE credit adjustments:
        WHERE method != 'credit_adjustment'
        OR WHERE gateway_name != 'credit_ledger'

Invariants:
    - balance never goes negative (advisory lock + balance check guard this)
    - balance_due is NEVER assigned directly (DB GENERATED ALWAYS column)
    - Always await session.refresh(invoice, ["balance_due"]) after amount_paid change
    - Always call invoice.invalidate_pdf_cache() after any financial change
    - All amounts are Decimal. Never float.
    - Entries are immutable once created.
    - school_id always from JWT, never from request body.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from app.core.exceptions import ResourceNotFoundError
from app.core.logging import get_logger
from app.modules.finance.exceptions import InvoiceTerminalError
from app.modules.finance.models.credit import StudentCreditLedger
from app.modules.finance.repositories.credit_repo import StudentCreditLedgerRepository
from app.modules.finance.repositories.invoice_repo import InvoiceRepository
from app.modules.finance.repositories.payment_repo import (
    PaymentAllocationRepository,
    PaymentRepository,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = get_logger(__name__)

_ZERO = Decimal("0.00")

# Payable statuses — credit can only be applied to these
_PAYABLE_STATUSES = {"issued", "partial", "overdue"}


class CreditLedgerService:
    """
    Manages the student credit balance lifecycle.

    Owns session.commit() / session.rollback() ONLY for public methods
    that are called directly from routers (add_credit, apply_credit_to_invoice).

    auto_apply_to_invoice() does NOT commit — it is called from inside
    InvoiceGenerationService._generate_for_student_inner() which owns
    the outer transaction.
    """

    def __init__(self, session: "AsyncSession") -> None:
        self.session = session
        self.credit_repo = StudentCreditLedgerRepository(session)
        self.invoice_repo = InvoiceRepository(session)
        self.payment_repo = PaymentRepository(session)
        self.allocation_repo = PaymentAllocationRepository(session)

    # =========================================================================
    # Public — called from router (own commit)
    # =========================================================================

    async def add_credit(
        self,
        school_id: int,
        student_id: int,
        academic_year_id: int,
        amount: Decimal,
        reason: str,
        created_by: str,
        reference_payment_id: int | None = None,
    ) -> StudentCreditLedger:
        """
        Manually add credit to a student's balance.

        Use cases:
          - Accountant records an advance payment from a parent.
          - Admin transfers an overpayment surplus to credit.

        Args:
            school_id:           Tenant key (from JWT).
            student_id:          Student receiving the credit.
            academic_year_id:    Year the credit applies to.
            amount:              Rupee amount to add (Decimal > 0).
            reason:              Mandatory description (min 10 chars enforced by schema).
            created_by:          UUID of the admin/accountant.
            reference_payment_id: Optional Payment ID if this credit originated
                                  from a specific payment record.

        Returns:
            The created :class:`StudentCreditLedger` entry.

        Raises:
            ValueError: amount <= 0.
        """
        if amount <= _ZERO:
            raise ValueError(
                f"Credit amount must be positive. Got: {amount}"
            )

        entry = await self.credit_repo.create_credit_entry(
            school_id=school_id,
            student_id=student_id,
            academic_year_id=academic_year_id,
            amount=amount,
            reason=reason,
            created_by=created_by,
            reference_payment_id=reference_payment_id,
        )
        await self.session.commit()

        logger.info(
            "Added credit: student_id=%s amount=%s year=%s school=%s by=%s",
            student_id,
            amount,
            academic_year_id,
            school_id,
            created_by,
        )
        return entry

    async def apply_credit_to_invoice(
        self,
        school_id: int,
        student_id: int,
        academic_year_id: int,
        invoice_id: int,
        applied_by: str,
    ) -> Decimal:
        """
        Manually apply available credit to an existing outstanding invoice.

        Used for invoices that were generated BEFORE credit was added to the
        account — so the auto-apply during generation did not fire.

        Args:
            school_id:        Tenant key (from JWT).
            student_id:       The student whose credit to use.
            academic_year_id: Year scope for the credit balance.
            invoice_id:       The invoice to apply credit to.
            applied_by:       UUID of the admin/accountant applying the credit.

        Returns:
            The Decimal amount of credit that was applied.

        Raises:
            ResourceNotFoundError: Invoice not found in this school.
            InvoiceTerminalError:  Invoice is paid or cancelled.
            ValueError:            No credit balance available.
        """
        invoice = await self.invoice_repo.get_invoice(invoice_id, school_id)
        if invoice is None:
            raise ResourceNotFoundError("Invoice", str(invoice_id))

        if invoice.is_terminal:
            raise InvoiceTerminalError(invoice_id, invoice.status)

        if invoice.status not in _PAYABLE_STATUSES:
            raise ValueError(
                f"Invoice {invoice_id} has status='{invoice.status}'. "
                f"Only invoices with status in {_PAYABLE_STATUSES} can receive credit."
            )

        credit_applied = await self._apply_credit_internal(
            school_id=school_id,
            student_id=student_id,
            academic_year_id=academic_year_id,
            invoice=invoice,
            applied_by=applied_by,
        )

        if credit_applied <= _ZERO:
            raise ValueError(
                f"No credit balance available for student_id={student_id} "
                f"in academic_year_id={academic_year_id}. "
                f"Add credit first via POST /students/{student_id}/credits."
            )

        await self.session.commit()

        logger.info(
            "Manual credit apply: student_id=%s invoice_id=%s "
            "credit_applied=%s school=%s by=%s",
            student_id,
            invoice_id,
            credit_applied,
            school_id,
            applied_by,
        )
        return credit_applied

    async def get_balance(
        self,
        school_id: int,
        student_id: int,
        academic_year_id: int,
    ) -> Decimal:
        """
        Return the current credit balance for a student.

        Read-only (no lock). Safe for display purposes.
        """
        return await self.credit_repo.get_balance(
            student_id=student_id,
            school_id=school_id,
            academic_year_id=academic_year_id,
        )

    async def list_credit_history(
        self,
        school_id: int,
        student_id: int,
        academic_year_id: int,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[list[StudentCreditLedger], int]:
        """
        Paginated list of all credit/debit entries for a student.

        Returns:
            (items, total_count) tuple.
        """
        items = await self.credit_repo.list_for_student(
            student_id=student_id,
            school_id=school_id,
            academic_year_id=academic_year_id,
            offset=offset,
            limit=limit,
        )
        total = await self.credit_repo.count_for_student(
            student_id=student_id,
            school_id=school_id,
            academic_year_id=academic_year_id,
        )
        return items, total

    async def get_credit_balance_report(
        self,
        school_id: int,
        academic_year_id: int,
        offset: int = 0,
        limit: int = 100,
    ) -> list[dict]:
        """
        All students with a positive credit balance.

        Used by the Credit Balance Report endpoint to help accountants
        identify advance payments that are yet to be consumed.

        Returns:
            List of dicts: {student_id, credit_total, debit_total, balance}
        """
        return await self.credit_repo.get_students_with_positive_balance(
            school_id=school_id,
            academic_year_id=academic_year_id,
            offset=offset,
            limit=limit,
        )

    # =========================================================================
    # Semi-public — called by InvoiceGenerationService (NO commit)
    # =========================================================================

    async def auto_apply_to_invoice(
        self,
        school_id: int,
        student_id: int,
        academic_year_id: int,
        invoice: Any,
    ) -> Decimal:
        """
        Auto-apply student credit during invoice generation (Step 5.5).

        Called from InvoiceGenerationService._generate_for_student_inner()
        AFTER the invoice row has been inserted and flushed, but BEFORE
        the outer commit.

        This method does NOT commit. The caller (InvoiceGenerationService)
        owns the transaction.

        Args:
            invoice: The Invoice ORM instance (already flushed, has invoice.id).

        Returns:
            Amount of credit applied (Decimal). 0 if no credit available.
        """
        # Auto-apply should never mutate terminal invoices.
        if getattr(invoice, "is_terminal", False) or getattr(invoice, "status", None) in ("paid", "cancelled"):
            return _ZERO

        return await self._apply_credit_internal(
            school_id=school_id,
            student_id=student_id,
            academic_year_id=academic_year_id,
            invoice=invoice,
            applied_by=None,  # system-generated
        )

    # =========================================================================
    # Private — core credit application logic
    # =========================================================================

    async def _apply_credit_internal(
        self,
        school_id: int,
        student_id: int,
        academic_year_id: int,
        invoice: Any,
        applied_by: str | None,
    ) -> Decimal:
        """
        Core credit application with advisory-lock safety.

        Exact sequence (all within caller's transaction — no commit here):

          Step 1  Acquire pg_advisory_xact_lock(student_id × 1_000_000 + year_id)
          Step 2  Compute current balance (inside the lock)
          Step 3  Return 0 immediately if balance == 0
          Step 4  credit_to_apply = min(balance, invoice.balance_due)
          Step 5  Create system Payment  (method='credit_adjustment')
          Step 6  Create PaymentAllocation linking payment → invoice
          Step 7  Atomic invoice.amount_paid increment (UPDATE ... + amount)
          Step 8  flush() then refresh(invoice, ["balance_due"])
          Step 9  invoice.invalidate_pdf_cache()
          Step 10 Update invoice status (paid | partial)
          Step 11 Insert debit entry in student_credit_ledger
          Step 12 flush()

        Returns:
            Amount of credit applied. Returns 0 without side effects if
            balance or invoice.balance_due is zero.
        """
        # ── Step 1-2: Advisory lock + balance read ────────────────────────────
        balance = await self.credit_repo.get_balance_for_update(
            student_id=student_id,
            school_id=school_id,
            academic_year_id=academic_year_id,
        )

        # ── Step 3: Short-circuit if nothing to apply ─────────────────────────
        if balance <= _ZERO:
            return _ZERO

        # Some call sites/tests provide a stale/unrefreshed balance_due (often 0)
        # even though total_amount - amount_paid is still outstanding.
        # Derive an effective due as a safe fallback so credit application logic
        # remains correct for both fresh and stale invoice objects.
        balance_due = Decimal(str(invoice.balance_due or "0"))
        if balance_due <= _ZERO:
            total_amount = Decimal(str(getattr(invoice, "total_amount", "0") or "0"))
            amount_paid = Decimal(str(getattr(invoice, "amount_paid", "0") or "0"))
            derived_due = total_amount - amount_paid
            if derived_due > _ZERO:
                balance_due = derived_due
        if balance_due <= _ZERO:
            return _ZERO

        # ── Step 4: How much credit to apply ──────────────────────────────────
        credit_to_apply = min(balance, balance_due)

        # ── Step 5: Create system Payment ─────────────────────────────────────
        # This Payment record is the audit trail visible in payment history.
        # gateway_name='credit_ledger' lets reports filter these out if needed.
        payment_data: dict = {
            "student_id": student_id,
            "amount": credit_to_apply,
            "currency": "INR",
            "payment_date": dt.date.today(),
            "method": "credit_adjustment",
            "payment_channel": "other_offline",
            "is_offline": False,          # system-automated, not manually recorded
            "receipt_number": None,
            "reference_number": (
                f"CREDIT_ADJ/student={student_id}/year={academic_year_id}"
            ),
            "status": "completed",
            "gateway_name": "credit_ledger",
            "recorded_by": applied_by,
            "is_voided": False,
        }
        payment = await self.payment_repo.create_payment(school_id, payment_data)
        await self.session.flush()

        # ── Step 6: Create PaymentAllocation ─────────────────────────────────
        await self.allocation_repo.create_allocation(
            school_id=school_id,
            data={
                "payment_id": payment.id,
                "invoice_id": invoice.id,
                "amount_allocated": credit_to_apply,
                "component_id": None,
                "is_reversed": False,
                "notes": (
                    f"Auto-applied from student credit balance. "
                    f"Invoice: {invoice.invoice_number}"
                ),
            },
        )

        # ── Step 7: Atomic amount_paid increment ──────────────────────────────
        # Raw UPDATE prevents read-modify-write races.
        await self.invoice_repo.increment_amount_paid(
            invoice_id=invoice.id,
            school_id=school_id,
            amount=credit_to_apply,
        )

        # ── Step 8: Flush + refresh balance_due from DB computed column ───────
        await self.session.flush()
        await self.session.refresh(invoice, ["balance_due"])

        # ── Step 9: Invalidate PDF cache ──────────────────────────────────────
        # Financial state changed — next download must regenerate the PDF.
        invoice.invalidate_pdf_cache()
        await self.session.flush()

        # ── Step 10: Update invoice status ────────────────────────────────────
        new_balance_due = Decimal(str(invoice.balance_due or "0"))
        if new_balance_due <= _ZERO:
            new_status = "paid"
        elif invoice.status in ("issued", "overdue"):
            new_status = "partial"
        else:
            new_status = invoice.status  # already partial — keep it

        if new_status != invoice.status:
            await self.invoice_repo.update_status(
                invoice_id=invoice.id,
                school_id=school_id,
                new_status=new_status,
            )
            logger.info(
                "Invoice status %s → %s after credit apply: "
                "invoice_id=%s student_id=%s school_id=%s",
                invoice.status,
                new_status,
                invoice.id,
                student_id,
                school_id,
            )

        # ── Step 11: Insert debit entry in credit ledger ──────────────────────
        await self.credit_repo.create_debit_entry(
            school_id=school_id,
            student_id=student_id,
            academic_year_id=academic_year_id,
            amount=credit_to_apply,
            reference_invoice_id=invoice.id,
            reason=(
                f"Applied to invoice {invoice.invoice_number}. "
                f"Payment ref: credit_adjustment/{payment.id}"
            ),
            created_by=applied_by,
        )

        # ── Step 12: Final flush ──────────────────────────────────────────────
        await self.session.flush()

        logger.info(
            "Credit applied: student_id=%s invoice_id=%s invoice_number=%s "
            "credit_to_apply=%s remaining_balance_due=%s school_id=%s",
            student_id,
            invoice.id,
            invoice.invoice_number,
            credit_to_apply,
            new_balance_due,
            school_id,
        )
        return credit_to_apply
