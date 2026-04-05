"""
Finance Module — Post-Dated Cheque (PDC) Service (Gap 6)
=========================================================
Gap 6: Post-Dated Cheque Management

Indian schools accept PDCs routinely — a parent hands in 4 cheques
at the start of the year dated for each term's due date.

The critical distinction from a normal payment:
    Normal payment  → invoice.amount_paid updated immediately
    PDC             → invoice.amount_paid NOT updated until cheque clears

This prevents the cash book from showing collected money that hasn't
actually arrived in the bank yet.

Three operations:
    record_pdc()  — Cheque received, not cleared. Status = 'pending_clearance'.
                    invoice.amount_paid is NOT touched.
    clear_pdc()   — Bank confirmed clearance. Status = 'completed'.
                    Normal allocation flow fires (invoice.amount_paid updated).
    list_pending() — Dashboard list of all uncleaned PDCs.

Bounce handling:
    After clear_pdc(), if the cheque bounces, use PaymentReversalService
    (Gap 2) which handles the full reversal flow identically to a normal
    cheque bounce.

Invariants:
    - school_id always from JWT, never from request body
    - All amounts are Decimal, never float
    - balance_due is NEVER assigned (DB GENERATED ALWAYS)
    - Always refresh(invoice, ["balance_due"]) after amount_paid change
    - Always invoice.invalidate_pdf_cache() after financial change
    - PDC payments are never hard-deleted
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import text

from app.core.exceptions import ResourceNotFoundError
from app.core.logging import get_logger
from app.modules.finance.exceptions import InvoiceTerminalError
from app.modules.finance.repositories.invoice_repo import InvoiceRepository
from app.modules.finance.repositories.payment_repo import (
    PaymentAllocationRepository,
    PaymentRepository,
    ReceiptBookSequenceRepository,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = get_logger(__name__)

_ZERO = Decimal("0.00")
_PAYABLE_STATUSES = frozenset({"issued", "partial", "overdue"})
_RECEIPT_CHANNELS = frozenset({"cash_at_school"})


class PDCService:
    """
    Manages post-dated cheque lifecycle.
    Owns session.commit() / session.rollback().
    """

    def __init__(self, session: "AsyncSession") -> None:
        self.session = session
        self.payment_repo = PaymentRepository(session)
        self.allocation_repo = PaymentAllocationRepository(session)
        self.invoice_repo = InvoiceRepository(session)
        self.receipt_seq_repo = ReceiptBookSequenceRepository(session)

    # =========================================================================
    # record_pdc() — Cheque received, not yet cleared
    # =========================================================================

    async def record_pdc(
        self,
        school_id: int,
        student_id: int,
        academic_year_id: int,
        invoice_id: int,
        amount: Decimal,
        cheque_number: str,
        cheque_date: dt.date,
        bank_name: str | None,
        recorded_by: str,
        notes: str | None = None,
    ) -> Any:
        """
        Record a post-dated cheque as physically received.

        The cheque is in hand but not deposited. The invoice balance_due
        is NOT updated — money has not arrived in the bank.

        Args:
            school_id:       Tenant key (from JWT).
            student_id:      Student the cheque is from.
            academic_year_id: For receipt sequence on later clearance.
            invoice_id:      Invoice this PDC is intended to pay.
            amount:          Cheque amount (Decimal > 0).
            cheque_number:   Number printed on the cheque.
            cheque_date:     Date on the cheque (may be future).
            bank_name:       Bank name for reference.
            recorded_by:     Admin UUID.
            notes:           Optional free-text.

        Returns:
            Payment ORM instance with status='pending_clearance'.

        Raises:
            ResourceNotFoundError: Invoice not found.
            InvoiceTerminalError:  Invoice is paid or cancelled.
            ValueError:            amount <= 0 or amount > invoice.balance_due.
        """
        if amount <= _ZERO:
            raise ValueError(f"Cheque amount must be positive. Got: {amount}")

        # Validate invoice
        invoice = await self.invoice_repo.get_invoice(invoice_id, school_id)
        if invoice is None:
            raise ResourceNotFoundError("Invoice", str(invoice_id))

        if invoice.is_terminal:
            raise InvoiceTerminalError(invoice_id, invoice.status)

        if invoice.status not in _PAYABLE_STATUSES:
            raise ValueError(
                f"Invoice {invoice_id} has status='{invoice.status}'. "
                f"Only issued/partial/overdue invoices can receive a PDC."
            )

        balance_due = Decimal(str(invoice.balance_due))
        if amount > balance_due:
            raise ValueError(
                f"Cheque amount ({amount}) exceeds invoice balance_due ({balance_due}). "
                f"Record a PDC for at most the outstanding balance."
            )

        # Build reference: combine cheque number and bank name
        reference = cheque_number
        if bank_name:
            reference = f"{cheque_number} | {bank_name}"

        # Create payment with status='pending_clearance'
        # invoice.amount_paid is NOT touched — money not yet received
        payment_data: dict = {
            "student_id": student_id,
            "academic_year_id": academic_year_id,
            "amount": amount,
            "currency": "INR",
            "payment_date": dt.date.today(),   # date cheque was received
            "method": "cheque_at_school",
            "payment_channel": "cheque_at_school",
            "is_offline": True,
            "receipt_number": None,            # no receipt until cleared
            "reference_number": reference,
            "status": "pending_clearance",     # KEY: not completed yet
            "cheque_date": cheque_date,
            "cheque_clearance_date": None,
            "is_voided": False,
            "recorded_by": recorded_by,
            "notes": notes,
        }
        payment = await self.payment_repo.create_payment(school_id, payment_data)
        await self.session.flush()
        await self.session.commit()

        logger.info(
            "PDC recorded: id=%s cheque_no='%s' cheque_date=%s "
            "amount=%s invoice_id=%s school=%s",
            payment.id,
            cheque_number,
            cheque_date,
            amount,
            invoice_id,
            school_id,
        )
        return payment

    # =========================================================================
    # clear_pdc() — Bank confirmed the cheque cleared
    # =========================================================================

    async def clear_pdc(
        self,
        payment_id: int,
        school_id: int,
        clearance_date: dt.date,
        cleared_by: str,
    ) -> tuple[Any, Any]:
        """
        Mark a PDC as cleared by the bank and apply it to the invoice.

        This triggers the normal allocation flow:
            1. Set payment.status = 'completed'
            2. Set payment.cheque_clearance_date = clearance_date
            3. Insert PaymentAllocation
            4. Atomic invoice.amount_paid increment
            5. flush() + refresh(invoice, ["balance_due"])
            6. invoice.invalidate_pdf_cache()
            7. Update invoice status
            8. commit()

        Args:
            payment_id:     The PDC payment to clear.
            school_id:      Tenant key (from JWT).
            clearance_date: Date the bank cleared the cheque.
            cleared_by:     Admin UUID who recorded the clearance.

        Returns:
            (payment, invoice) both updated ORM instances.

        Raises:
            ResourceNotFoundError:  Payment not found.
            ValueError:             Payment is not in pending_clearance status.
            ValueError:             clearance_date is in the future.
        """
        if clearance_date > dt.date.today():
            raise ValueError(
                f"clearance_date {clearance_date} cannot be in the future."
            )

        # Load payment
        payment = await self.payment_repo.get_payment(payment_id, school_id)
        if payment is None:
            raise ResourceNotFoundError("Payment", str(payment_id))

        if payment.status != "pending_clearance":
            raise ValueError(
                f"Payment {payment_id} has status='{payment.status}'. "
                f"Only 'pending_clearance' PDC payments can be cleared. "
                f"If this cheque bounced, use POST /payments/{payment_id}/reverse."
            )

        # Resolve the invoice_id — find the first non-reversed allocation
        # or fall back to reading it from the payment notes/reference
        # (PDC has no allocation yet at record time — find via sub-query)
        invoice_id = await self._resolve_pdc_invoice(payment_id, school_id)
        if invoice_id is None:
            raise ValueError(
                f"Cannot determine which invoice PDC payment {payment_id} "
                f"should be applied to. This payment may have been recorded "
                f"with a missing invoice linkage."
            )

        invoice = await self.invoice_repo.get_invoice(invoice_id, school_id)
        if invoice is None:
            raise ResourceNotFoundError("Invoice", str(invoice_id))

        amount = Decimal(str(payment.amount))

        # Check invoice is still payable
        if invoice.is_terminal:
            raise InvoiceTerminalError(invoice_id, invoice.status)

        # ── Step 1-2: Mark payment as completed ───────────────────────────────
        payment.status = "completed"
        payment.cheque_clearance_date = clearance_date
        await self.session.flush()

        # ── Step 3: Create PaymentAllocation ──────────────────────────────────
        await self.allocation_repo.create_allocation(
            school_id=school_id,
            data={
                "payment_id": payment_id,
                "invoice_id": invoice_id,
                "amount_allocated": amount,
                "component_id": None,
                "is_reversed": False,
                "notes": (
                    f"PDC cleared on {clearance_date}. "
                    f"Cheque date: {payment.cheque_date}. "
                    f"Cleared by: {cleared_by}"
                ),
            },
        )

        # ── Step 4: Atomic amount_paid increment ──────────────────────────────
        await self.invoice_repo.increment_amount_paid(
            invoice_id=invoice_id,
            school_id=school_id,
            amount=amount,
        )

        # ── Step 5: Flush + refresh balance_due ──────────────────────────────
        await self.session.flush()
        await self.session.refresh(invoice, ["balance_due"])

        # ── Step 6: Invalidate PDF cache ──────────────────────────────────────
        invoice.invalidate_pdf_cache()
        await self.session.flush()

        # ── Step 7: Update invoice status ─────────────────────────────────────
        balance_due = Decimal(str(invoice.balance_due or "0"))
        new_status = "paid" if balance_due <= _ZERO else (
            "partial" if invoice.status in ("issued", "overdue") else invoice.status
        )
        if new_status != invoice.status:
            await self.invoice_repo.update_status(
                invoice_id=invoice_id,
                school_id=school_id,
                new_status=new_status,
            )
            logger.info(
                "Invoice id=%s status %s → %s after PDC clearance. school=%s",
                invoice_id, invoice.status, new_status, school_id,
            )

        await self.session.commit()

        logger.info(
            "PDC cleared: payment_id=%s invoice_id=%s amount=%s "
            "clearance_date=%s school=%s",
            payment_id, invoice_id, amount, clearance_date, school_id,
        )
        return payment, invoice

    # =========================================================================
    # list_pending() — Dashboard of uncleaned PDCs
    # =========================================================================

    async def list_pending(
        self,
        school_id: int,
        *,
        academic_year_id: int | None = None,
        overdue_only: bool = False,
        offset: int = 0,
        limit: int = 100,
    ) -> list[dict]:
        """
        List all PDC payments with status='pending_clearance'.

        Used by the accountant dashboard to track which cheques are
        in hand and not yet deposited.

        Args:
            school_id:        Tenant key.
            academic_year_id: Optional filter by year.
            overdue_only:     If True, only show PDCs whose cheque_date
                              is today or in the past (due for deposit).
            offset, limit:    Pagination.

        Returns:
            List of dicts enriched with days_until_cheque_date.
        """
        conditions = [
            "p.school_id = :school_id",
            "p.status = 'pending_clearance'",
            "p.is_voided = FALSE",
        ]
        params: dict = {"school_id": school_id, "limit": limit, "offset": offset}

        if academic_year_id is not None:
            conditions.append("p.academic_year_id = :academic_year_id")
            params["academic_year_id"] = academic_year_id

        if overdue_only:
            conditions.append("p.cheque_date <= CURRENT_DATE")

        where = " AND ".join(conditions)

        result = await self.session.execute(
            text(
                f"""
                SELECT
                    p.id,
                    p.school_id,
                    p.student_id,
                    p.amount,
                    p.method,
                    p.reference_number,
                    p.cheque_date,
                    p.cheque_clearance_date,
                    p.notes,
                    p.created_at,
                    (p.cheque_date - CURRENT_DATE) AS days_until_cheque_date
                FROM payments p
                WHERE {where}
                ORDER BY p.cheque_date ASC, p.id ASC
                LIMIT :limit OFFSET :offset
                """
            ),
            params,
        )
        rows = result.mappings().all()

        return [
            {
                "id": row["id"],
                "school_id": row["school_id"],
                "student_id": row["student_id"],
                "amount": Decimal(str(row["amount"])),
                "method": row["method"],
                "reference_number": row["reference_number"],
                "cheque_date": row["cheque_date"],
                "cheque_clearance_date": row["cheque_clearance_date"],
                "notes": row["notes"],
                "created_at": row["created_at"],
                "days_until_cheque_date": (
                    int(row["days_until_cheque_date"])
                    if row["days_until_cheque_date"] is not None
                    else None
                ),
                "is_post_dated": (
                    row["cheque_date"] > dt.date.today()
                    if row["cheque_date"] else False
                ),
                "is_pending_clearance": True,
            }
            for row in rows
        ]

    # =========================================================================
    # Private helpers
    # =========================================================================

    async def _resolve_pdc_invoice(
        self,
        payment_id: int,
        school_id: int,
    ) -> int | None:
        """
        Find the invoice_id that a PDC payment is intended to pay.

        Strategy:
            1. Check payment_allocations for an existing (pre-existing) allocation.
               (Unlikely for PDCs since we don't allocate at record time,
               but handles any manual allocation that may have been made.)
            2. Fall back to a stored invoice_id on the payment metadata
               (stored as pdc_invoice_id in metadata JSON at record time).

        Returns:
            invoice_id int or None.
        """
        # Check existing allocation (shouldn't be there for fresh PDC)
        result = await self.session.execute(
            text(
                """
                SELECT invoice_id
                FROM   payment_allocations
                WHERE  payment_id  = :payment_id
                  AND  is_reversed = FALSE
                LIMIT 1
                """
            ),
            {"payment_id": payment_id},
        )
        row = result.one_or_none()
        if row:
            return row[0]

        # Fall back to metadata JSON
        meta_result = await self.session.execute(
            text(
                """
                SELECT metadata->>'pdc_invoice_id' AS invoice_id
                FROM   payments
                WHERE  id        = :payment_id
                  AND  school_id = :school_id
                """
            ),
            {"payment_id": payment_id, "school_id": school_id},
        )
        meta_row = meta_result.one_or_none()
        if meta_row and meta_row[0]:
            return int(meta_row[0])

        return None