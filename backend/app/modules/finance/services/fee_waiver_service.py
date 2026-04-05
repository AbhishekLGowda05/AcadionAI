"""
Finance Module — Fee Waiver Service (Gap 10)
=============================================
Gap 10: Full Fee Waiver by Principal

Use case:
    A student's parent is seriously ill. The principal decides to waive
    the entire outstanding Rs8,000 balance. This is different from a
    discount (applied at generation) — it is an emergency adjustment on
    an already-issued invoice.

What happens to the invoice:
    invoice.discount_total += waiver_amount   (reflects the concession)
    invoice.total_amount   -= waiver_amount   (invoice face value decreases)
    balance_due recomputed by DB: GENERATED ALWAYS AS (total_amount - amount_paid)
    Invoice status updated if balance_due reaches 0 → 'paid'

What is NOT changed:
    invoice.amount_paid — this is unchanged (no money was received)
    invoice.subtotal    — unchanged (original fee breakdown preserved)
    invoice.tax_total   — unchanged

Multiple waivers:
    Multiple waivers can be applied to the same invoice.
    Guard: sum(all waivers) + waiver_amount <= invoice.total_amount_original
    In practice: waiver_amount <= invoice.balance_due is sufficient guard
    since balance_due = total_amount - amount_paid and total_amount decreases
    with each waiver.

Invariants:
    - school_id always from JWT, never from request body
    - All amounts Decimal, never float
    - balance_due is NEVER assigned (DB GENERATED ALWAYS)
    - Always refresh(invoice, ["balance_due"]) after total_amount change
    - Always invoice.invalidate_pdf_cache() after any financial change
    - Waivers are immutable once created
    - Terminal invoices (paid/cancelled) cannot be waived
      Exception: a waiver that makes balance_due = 0 is fine —
      the invoice transitions to paid AS A RESULT of the waiver
"""

from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import text

from app.core.exceptions import ResourceNotFoundError
from app.core.logging import get_logger
from app.modules.finance.exceptions import InvoiceTerminalError
from app.modules.finance.models.invoice_waiver import InvoiceWaiver
from app.modules.finance.repositories.invoice_repo import InvoiceRepository
from app.modules.finance.repositories.invoice_waiver_repo import (
    InvoiceWaiverRepository,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = get_logger(__name__)

_ZERO = Decimal("0.00")
_PAISA = Decimal("0.01")

# Invoices in these statuses can receive a waiver
_WAIVABLE_STATUSES = frozenset({"issued", "partial", "overdue"})


class FeeWaiverService:
    """
    Applies emergency fee waivers to already-issued invoices.
    Owns session.commit() / session.rollback().
    """

    def __init__(self, session: "AsyncSession") -> None:
        self.session = session
        self.invoice_repo = InvoiceRepository(session)
        self.waiver_repo = InvoiceWaiverRepository(session)

    async def apply_waiver(
        self,
        school_id: int,
        invoice_id: int,
        waiver_amount: Decimal,
        waiver_reason: str,
        approved_by: str,
        created_by: str,
    ) -> tuple[InvoiceWaiver, Any]:
        """
        Apply an emergency fee waiver to an outstanding invoice.

        Sequence (all within one transaction):
            Step 1  Validate invoice: exists, not cancelled, amount <= balance_due
            Step 2  Snapshot invoice state for audit record
            Step 3  UPDATE invoice: discount_total += amount, total_amount -= amount
            Step 4  flush() → refresh(invoice, ["balance_due"])
            Step 5  invoice.invalidate_pdf_cache()
            Step 6  Recompute and update invoice status
            Step 7  Insert InvoiceWaiver record
            Step 8  flush()
            Step 9  commit()

        Args:
            school_id:     Tenant key (from JWT).
            invoice_id:    Invoice to waive.
            waiver_amount: Rupees to waive (Decimal > 0, <= balance_due).
            waiver_reason: Mandatory reason (min 10 chars).
            approved_by:   Principal/admin UUID who approved the waiver.
            created_by:    Accountant UUID who recorded it.

        Returns:
            (InvoiceWaiver record, updated Invoice ORM instance)

        Raises:
            ResourceNotFoundError: Invoice not found in this school.
            InvoiceTerminalError:  Invoice is already cancelled.
            ValueError:            waiver_amount <= 0 or > balance_due or
                                   reason < 10 chars or invoice is draft.
        """
        # ── Validation ────────────────────────────────────────────────────────
        if waiver_amount <= _ZERO:
            raise ValueError(
                f"Waiver amount must be positive. Got: {waiver_amount}"
            )
        if len(waiver_reason.strip()) < 10:
            raise ValueError(
                f"waiver_reason must be at least 10 characters. "
                f"Got: {waiver_reason!r}"
            )

        # ── Step 1: Load and validate invoice ─────────────────────────────────
        invoice = await self.invoice_repo.get_invoice(invoice_id, school_id)
        if invoice is None:
            raise ResourceNotFoundError("Invoice", str(invoice_id))

        if invoice.status == "cancelled":
            raise InvoiceTerminalError(invoice_id, invoice.status)

        if invoice.status == "paid":
            raise InvoiceTerminalError(invoice_id, invoice.status)

        if invoice.status == "draft":
            raise ValueError(
                f"Invoice {invoice_id} has status='draft'. "
                f"Only issued/partial/overdue invoices can receive a waiver. "
                f"Issue the invoice first."
            )

        balance_due = Decimal(str(invoice.balance_due))
        if waiver_amount > balance_due + _PAISA:
            raise ValueError(
                f"Waiver amount ({waiver_amount}) exceeds invoice balance_due "
                f"({balance_due}). Cannot waive more than the outstanding balance."
            )

        # ── Step 2: Snapshot invoice state before mutation ────────────────────
        total_before = Decimal(str(invoice.total_amount))
        balance_before = balance_due

        # ── Step 3: Apply waiver to invoice ───────────────────────────────────
        # Use raw UPDATE to ensure atomicity — same pattern as amount_paid increment
        await self.session.execute(
            text(
                """
                UPDATE invoices
                SET
                    discount_total = discount_total + :amount,
                    total_amount   = total_amount   - :amount,
                    updated_at     = NOW()
                WHERE id        = :invoice_id
                  AND school_id = :school_id
                """
            ),
            {
                "amount": waiver_amount,
                "invoice_id": invoice_id,
                "school_id": school_id,
            },
        )

        # ── Step 4: Flush + refresh balance_due ──────────────────────────────
        await self.session.flush()
        await self.session.refresh(invoice, ["balance_due"])

        # ── Step 5: Invalidate PDF cache ──────────────────────────────────────
        invoice.invalidate_pdf_cache()
        await self.session.flush()

        # ── Step 6: Recompute invoice status ──────────────────────────────────
        new_balance_due = Decimal(str(invoice.balance_due or "0"))
        new_status = self._compute_new_status(invoice, new_balance_due)
        if new_status != invoice.status:
            await self.invoice_repo.update_status(
                invoice_id=invoice_id,
                school_id=school_id,
                new_status=new_status,
            )
            logger.info(
                "Invoice id=%s status %s → %s after waiver. school=%s",
                invoice_id, invoice.status, new_status, school_id,
            )

        # ── Step 7: Create waiver audit record ────────────────────────────────
        waiver = await self.waiver_repo.create_waiver(
            school_id,
            {
                "invoice_id": invoice_id,
                "waiver_amount": waiver_amount,
                "waiver_reason": waiver_reason.strip(),
                "approved_by": approved_by,
                "invoice_total_before": total_before,
                "invoice_balance_before": balance_before,
                "created_by": created_by,
            },
        )

        # ── Step 8: Final flush ───────────────────────────────────────────────
        await self.session.flush()

        # ── Step 9: Commit ────────────────────────────────────────────────────
        await self.session.commit()

        logger.info(
            "Fee waiver applied: invoice_id=%s waiver_amount=%s "
            "balance_before=%s balance_after=%s school=%s approved_by=%s",
            invoice_id, waiver_amount, balance_before, new_balance_due,
            school_id, approved_by,
        )
        return waiver, invoice

    async def list_waivers_for_invoice(
        self,
        invoice_id: int,
        school_id: int,
    ) -> list[InvoiceWaiver]:
        """All waivers applied to a specific invoice (for invoice detail view)."""
        return await self.waiver_repo.list_for_invoice(
            invoice_id=invoice_id,
            school_id=school_id,
        )

    async def list_waivers_for_school(
        self,
        school_id: int,
        academic_year_id: int | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[InvoiceWaiver]:
        """School-level waiver report."""
        return await self.waiver_repo.list_for_school(
            school_id=school_id,
            academic_year_id=academic_year_id,
            offset=offset,
            limit=limit,
        )

    def _compute_new_status(
        self,
        invoice: Any,
        new_balance_due: Decimal,
    ) -> str:
        """
        Recompute invoice status after a waiver.

        Rules (same as payment status transitions):
            balance_due == 0                                   → 'paid'
            0 < balance_due < total_amount, was 'issued'       → 'partial'
            0 < balance_due < total_amount, was 'overdue'      → 'partial'
            already 'partial', balance_due still > 0           → 'partial'
        """
        if new_balance_due <= _ZERO:
            return "paid"
        if invoice.status in ("issued", "overdue"):
            return "partial"
        return invoice.status  # already partial — keep it
