"""
Finance Module — Invoice Repositories

Repositories:
  InvoiceNumberSequenceRepository — invoice_number_sequences
  InvoicePdfTemplateRepository    — invoice_pdf_templates
  InvoiceRepository               — invoices  ← MOST CRITICAL
  InvoiceItemRepository           — invoice_items
  InvoiceAppliedDiscountRepository — invoice_applied_discounts

Critical domain rules enforced here (see handoff Sections 6.3, 6.4, Rules 4-7):

  1. balance_due is a GENERATED ALWAYS AS (total_amount - amount_paid) STORED
     column. NEVER assign it in Python. After any amount_paid change, call:
       await session.refresh(invoice, ["balance_due"])

  2. invoice.is_terminal → never mutate a paid/cancelled invoice.
     Services check this BEFORE calling any repository write.

  3. Idempotency key format: "{school_id}:{student_id}:{fee_term_id}"
     Query-first before insert. The DB UNIQUE index is the last line of
     defence against concurrent duplicate generation — not the first.

  4. Never hard-delete invoices. Use status='cancelled' with notes.

  5. InvoiceNumberSequenceRepository.next_invoice_number() calls the
     generate_invoice_number() DB function — MUST be called within the
     same transaction as the Invoice INSERT.
"""

from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import and_, func, select, text, update
from sqlalchemy.orm import selectinload

from app.core.logging import get_logger
from app.db.base_repository import BaseRepository
from app.modules.finance.models import (
    Invoice,
    InvoiceAppliedDiscount,
    InvoiceItem,
    InvoiceNumberSequence,
    InvoicePdfTemplate,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = get_logger(__name__)


# ===========================================================================
# 1. InvoiceNumberSequenceRepository
# ===========================================================================

class InvoiceNumberSequenceRepository(BaseRepository[InvoiceNumberSequence]):
    """
    Data-access layer for :class:`InvoiceNumberSequence`.

    Wraps the generate_invoice_number() PostgreSQL function.
    This function atomically increments the sequence and returns the
    formatted invoice number (e.g., 'DPS/2025-26/000042').

    CRITICAL (handoff Section 11 Step 5):
      next_invoice_number() MUST be called WITHIN the same DB transaction
      as the Invoice INSERT. If the outer transaction rolls back, the
      sequence increment also rolls back — no gaps, no waste.
    """

    model = InvoiceNumberSequence
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "id"
    default_order_desc = False

    async def next_invoice_number(
        self,
        school_id: int,
        academic_year_id: int,
    ) -> str:
        """
        Call the generate_invoice_number() DB function to atomically
        reserve the next invoice number for this school+year.

        The function signature on production:
          SELECT generate_invoice_number(:school_id, :academic_year_id)
          Returns: "DPS/2025-26/000042"

        The school must have a non-NULL school_code in the schools table.
        FeeStructureService verifies this before allowing invoice generation
        to start (see handoff risk flag: SCHOOL_CODE MUST EXIST).

        This method MUST be called within the same transaction as the
        Invoice INSERT — not before starting the transaction, not after
        committing it.
        """
        stmt = text(
            "SELECT generate_invoice_number(:school_id, :academic_year_id)"
        )
        result = await self.session.execute(
            stmt,
            {
                "school_id": school_id,
                "academic_year_id": academic_year_id,
            },
        )
        invoice_number: str = result.scalar_one()
        return invoice_number

    async def get_current_sequence(
        self,
        school_id: int,
        academic_year_id: int,
    ) -> InvoiceNumberSequence | None:
        """
        Peek at the current sequence row without incrementing.
        Used by admin screens to display the last-used invoice number.
        """
        stmt = (
            select(InvoiceNumberSequence)
            .where(
                InvoiceNumberSequence.school_id == school_id,
                InvoiceNumberSequence.academic_year_id == academic_year_id,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()


# ===========================================================================
# 2. InvoicePdfTemplateRepository
# ===========================================================================

class InvoicePdfTemplateRepository(BaseRepository[InvoicePdfTemplate]):
    """
    Data-access layer for :class:`InvoicePdfTemplate`.

    Stores Jinja2 HTML templates for invoice, receipt, and voucher PDFs.
    The DB table is the source of truth; R2 is the optional CDN cache.
    """

    model = InvoicePdfTemplate
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "created_at"
    default_order_desc = True

    async def get_template(
        self,
        template_id: int,
        school_id: int,
    ) -> InvoicePdfTemplate | None:
        """Get a PDF template by ID within a school."""
        return await self.get(template_id, school_id=school_id)

    async def get_default_for_type(
        self,
        school_id: int,
        template_type: str,
        component_id: int | None = None,
    ) -> InvoicePdfTemplate | None:
        """
        Resolve the PDF template for a given type and optional component.

        Resolution order (from handoff Section 8 — Tally Export):
          1. school_id + component_id + template_type (most specific)
          2. school_id + component_id=NULL + template_type (school default)
          3. None (PDFService falls back to a hardcoded base template)

        Used by PDFService to select the Jinja2 HTML template before
        rendering the invoice/receipt/voucher PDF.
        """
        # Try component-specific first
        if component_id is not None:
            stmt = (
                select(InvoicePdfTemplate)
                .where(
                    InvoicePdfTemplate.school_id == school_id,
                    InvoicePdfTemplate.template_type == template_type,
                    InvoicePdfTemplate.component_id == component_id,
                    InvoicePdfTemplate.is_active.is_(True),
                )
                .order_by(InvoicePdfTemplate.is_default.desc())
                .limit(1)
            )
            result = await self.session.execute(stmt)
            specific = result.scalar_one_or_none()
            if specific is not None:
                return specific

        # Fall back to school-level default
        stmt = (
            select(InvoicePdfTemplate)
            .where(
                InvoicePdfTemplate.school_id == school_id,
                InvoicePdfTemplate.template_type == template_type,
                InvoicePdfTemplate.component_id.is_(None),
                InvoicePdfTemplate.is_active.is_(True),
            )
            .order_by(InvoicePdfTemplate.is_default.desc())
            .limit(1)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_templates(
        self,
        school_id: int,
        *,
        template_type: str | None = None,
        is_active: bool | None = True,
        offset: int = 0,
        limit: int = 50,
    ) -> list[InvoicePdfTemplate]:
        """List PDF templates for a school."""
        stmt = self._base_query()
        stmt = self._apply_school_filter(stmt, school_id)

        if template_type is not None:
            stmt = stmt.where(
                InvoicePdfTemplate.template_type == template_type
            )
        if is_active is not None:
            stmt = stmt.where(InvoicePdfTemplate.is_active == is_active)

        stmt = stmt.order_by(
            InvoicePdfTemplate.template_type.asc(),
            InvoicePdfTemplate.is_default.desc(),
        )
        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create_template(
        self,
        school_id: int,
        data: dict[str, Any],
    ) -> InvoicePdfTemplate:
        """Create a PDF template."""
        return await self.create(
            {**data, "school_id": school_id},
            resource_type="InvoicePdfTemplate",
            conflicting_field="template_name",
        )

    async def update_template(
        self,
        template_id: int,
        school_id: int,
        updates: dict[str, Any],
    ) -> InvoicePdfTemplate | None:
        """Update a PDF template (e.g., edit HTML content)."""
        return await self.update(template_id, updates, school_id=school_id)


# ===========================================================================
# 3. InvoiceRepository
# ===========================================================================

class InvoiceRepository(BaseRepository[Invoice]):
    """
    Data-access layer for :class:`Invoice`.

    This is the most critical repository in the module. Every write
    to this table has financial and legal implications.

    Key invariants this repository enforces:
      - balance_due is NEVER assigned — it is a DB computed column.
        Always call session.refresh(invoice, ["balance_due"]) after
        any amount_paid change.
      - No hard-deletes — use status='cancelled'.
      - Idempotency key lookups are query-first, DB constraint is
        the safety net.
    """

    model = Invoice
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False  # Finance: use status='cancelled'
    default_order_field = "created_at"
    default_order_desc = True

    # ------------------------------------------------------------------
    # Critical read methods
    # ------------------------------------------------------------------

    async def get_invoice(
        self,
        invoice_id: int,
        school_id: int,
    ) -> Invoice | None:
        """Get an invoice by ID within a school."""
        return await self.get(invoice_id, school_id=school_id)

    async def get_with_items(
        self,
        invoice_id: int,
        school_id: int,
    ) -> Invoice | None:
        """
        Get an invoice with all InvoiceItem rows eager-loaded.

        This is the standard fetch for:
          - Displaying a full invoice breakdown to the frontend
          - Generating a PDF (PDFService needs the items)
          - Payment allocation screen (shows per-component amounts)

        Uses selectinload on Invoice.items (lazy="selectin" on the model).
        """
        stmt = (
            select(Invoice)
            .where(
                Invoice.id == invoice_id,
                Invoice.school_id == school_id,
            )
            .options(selectinload(Invoice.items))
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_idempotency_key(
        self,
        idempotency_key: str,
        school_id: int,
    ) -> Invoice | None:
        """
        Look up an invoice by its idempotency key.

        Format: "{school_id}:{student_id}:{fee_term_id}"

        ALWAYS call this BEFORE attempting an insert in the invoice
        generation engine (handoff Rule 7). The DB UNIQUE index on
        idempotency_key is the last line of defence, not the first.

        If an invoice with this key already exists, the generation engine
        returns the existing invoice without re-generating — idempotent.
        """
        stmt = (
            select(Invoice)
            .where(
                Invoice.idempotency_key == idempotency_key,
                Invoice.school_id == school_id,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_invoice_number(
        self,
        invoice_number: str,
        school_id: int,
    ) -> Invoice | None:
        """
        Look up an invoice by its human-readable number
        (e.g., 'DPS/2025-26/000042').
        Used by receipt generation and Razorpay webhook reconciliation.
        """
        stmt = (
            select(Invoice)
            .where(
                Invoice.invoice_number == invoice_number,
                Invoice.school_id == school_id,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_gateway_order_id(
        self,
        gateway_order_id: str,
        school_id: int,
    ) -> Invoice | None:
        """
        Find an invoice by its Razorpay order_id.
        Used by the Razorpay webhook handler to match the payment to
        the invoice (handoff Section 13, Step 4 — payment.captured).
        """
        stmt = (
            select(Invoice)
            .where(
                Invoice.gateway_order_id == gateway_order_id,
                Invoice.school_id == school_id,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def bulk_get_for_class(
        self,
        class_id: int,
        fee_term_id: int,
        school_id: int,
    ) -> list[Invoice]:
        """
        Fetch all invoices for a class+term combination.

        Used by the bulk invoice generation engine to check which
        students in a class already have an invoice for this term
        (idempotency pre-check before the per-student loop).

        Returns all invoices regardless of status so the caller can
        distinguish: already_exists (any status) vs not_found.
        """
        stmt = (
            select(Invoice)
            .where(
                Invoice.class_id == class_id,
                Invoice.fee_term_id == fee_term_id,
                Invoice.school_id == school_id,
            )
            .order_by(Invoice.student_id.asc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_for_student(
        self,
        student_id: int,
        school_id: int,
        *,
        academic_year_id: int | None = None,
        status: str | None = None,
        offset: int = 0,
        limit: int = 20,
    ) -> list[Invoice]:
        """
        List all invoices for a student, ordered newest first.
        Used by parent app and student fee summary screens.
        """
        stmt = (
            self._base_query()
            .where(
                Invoice.student_id == student_id,
                Invoice.school_id == school_id,
            )
            .order_by(Invoice.created_at.desc())
        )
        if academic_year_id is not None:
            stmt = stmt.where(Invoice.academic_year_id == academic_year_id)
        if status is not None:
            stmt = stmt.where(Invoice.status == status)

        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_for_class_term(
        self,
        class_id: int,
        fee_term_id: int,
        school_id: int,
        *,
        status: str | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[Invoice]:
        """
        List invoices for an entire class+term.
        Used by accountant dashboard — 'View all invoices for Grade 5A, Term 1'.
        """
        stmt = (
            self._base_query()
            .where(
                Invoice.class_id == class_id,
                Invoice.fee_term_id == fee_term_id,
                Invoice.school_id == school_id,
            )
            .order_by(Invoice.student_id.asc())
        )
        if status is not None:
            stmt = stmt.where(Invoice.status == status)

        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_outstanding(
        self,
        school_id: int,
        academic_year_id: int,
        *,
        class_id: int | None = None,
        student_id: int | None = None,
        min_balance: Decimal | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[Invoice]:
        """
        Fetch invoices with balance_due > 0 (outstanding invoices).

        Used by:
          - Outstanding fee report
          - Monthly fee reminder job (sends WhatsApp/email to parents)
          - Accountant 'pending collection' dashboard

        Filters to status IN ('issued', 'partial', 'overdue') — only
        invoices that can still receive a payment.
        """
        stmt = (
            self._base_query()
            .where(
                Invoice.school_id == school_id,
                Invoice.academic_year_id == academic_year_id,
                Invoice.status.in_(["issued", "partial", "overdue"]),
                Invoice.balance_due > Decimal("0.00"),
            )
            .order_by(Invoice.balance_due.desc(), Invoice.student_id.asc())
        )
        if class_id is not None:
            stmt = stmt.where(Invoice.class_id == class_id)
        if student_id is not None:
            stmt = stmt.where(Invoice.student_id == student_id)
        if min_balance is not None:
            stmt = stmt.where(Invoice.balance_due >= min_balance)

        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_overdue(
        self,
        school_id: int,
        academic_year_id: int,
        as_of_date: Any,  # datetime.date
    ) -> list[Invoice]:
        """
        Return invoices past their due date with balance_due > 0.
        Used by the nightly APScheduler late fee computation job
        (handoff Section 9, Sprint 6).
        """
        stmt = (
            self._base_query()
            .where(
                Invoice.school_id == school_id,
                Invoice.academic_year_id == academic_year_id,
                Invoice.status.in_(["issued", "partial", "overdue"]),
                Invoice.balance_due > Decimal("0.00"),
                Invoice.due_date < as_of_date,
            )
            .order_by(Invoice.due_date.asc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    # ------------------------------------------------------------------
    # Write methods
    # ------------------------------------------------------------------

    async def create_invoice(
        self,
        school_id: int,
        data: dict[str, Any],
    ) -> Invoice:
        """
        Insert a new invoice row.

        Do NOT pass balance_due in data — it is a DB-computed column.
        The caller (InvoiceGenerationService) must call:
          await session.flush()
          await session.refresh(invoice, ["balance_due"])
        after this returns to get the computed value.

        Idempotency key must be set in data by the caller before
        calling this method.
        """
        return await self.create(
            {**data, "school_id": school_id},
            resource_type="Invoice",
            conflicting_field="idempotency_key",
        )

    async def update_invoice(
        self,
        invoice_id: int,
        school_id: int,
        updates: dict[str, Any],
    ) -> Invoice | None:
        """
        Update an invoice.

        SAFETY: The service layer MUST check invoice.is_terminal before
        calling this method. This repository does not enforce that check —
        it is a service-layer responsibility.

        Do NOT include balance_due in updates — it is computed by the DB.
        After updating amount_paid, call:
          await session.refresh(invoice, ["balance_due"])
        """
        # Guard: silently remove balance_due if somehow included
        updates.pop("balance_due", None)
        return await self.update(invoice_id, updates, school_id=school_id)

    async def increment_amount_paid(
        self,
        invoice_id: int,
        school_id: int,
        amount: Decimal,
    ) -> Invoice | None:
        """
        Atomically add `amount` to invoice.amount_paid using a DB-level
        UPDATE ... SET amount_paid = amount_paid + :amount.

        This avoids the read-modify-write race condition where two concurrent
        payments both read the same amount_paid before either commits.

        After calling this, the caller MUST:
          await session.flush()
          await session.refresh(invoice, ["balance_due"])
        to get the refreshed computed column value.
        """
        stmt = (
            update(Invoice)
            .where(
                Invoice.id == invoice_id,
                Invoice.school_id == school_id,
            )
            .values(amount_paid=Invoice.amount_paid + amount)
            .returning(Invoice)
        )
        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.scalar_one_or_none()

    async def cancel_invoice(
        self,
        invoice_id: int,
        school_id: int,
        cancelled_by_user_id: str,
        reason: str,
    ) -> Invoice | None:
        """
        Soft-cancel an invoice.

        Sets status='cancelled' and appends a note identifying who cancelled
        it and why. Never hard-deletes — finance records are legal artefacts.

        Returns the updated invoice, or None if not found.
        """
        instance = await self.get(invoice_id, school_id=school_id)
        if instance is None:
            return None
        instance.status = "cancelled"
        instance.notes = (
            f"Cancelled by {cancelled_by_user_id}: {reason}"
        )
        instance.invalidate_pdf_cache()
        await self.session.flush()
        return instance

    async def mark_pdf_generated(
        self,
        invoice_id: int,
        school_id: int,
        r2_key: str,
    ) -> None:
        """
        Record the R2 object key of the generated PDF and set
        pdf_generated_at = now().

        Called by PDFService after successfully uploading the PDF to R2.
        Subsequent requests for the same invoice PDF check pdf_r2_key
        first — if set, return the presigned URL directly without
        regenerating (R2 cache hit).
        """
        stmt = (
            update(Invoice)
            .where(
                Invoice.id == invoice_id,
                Invoice.school_id == school_id,
            )
            .values(
                pdf_r2_key=r2_key,
                pdf_generated_at=func.now(),
            )
        )
        await self.session.execute(stmt)
        await self.session.flush()

    async def invalidate_pdf(
        self,
        invoice_id: int,
        school_id: int,
    ) -> None:
        """
        Clear the cached PDF key so the next download triggers regeneration.

        Called by handoff Rule 6 after any financial change:
          - Late fee applied
          - Discount added post-generation
          - Payment recorded

        Uses the model method invalidate_pdf_cache() which sets
        pdf_r2_key=None and pdf_generated_at=None.
        """
        stmt = (
            update(Invoice)
            .where(
                Invoice.id == invoice_id,
                Invoice.school_id == school_id,
            )
            .values(
                pdf_r2_key=None,
                pdf_generated_at=None,
            )
        )
        await self.session.execute(stmt)
        await self.session.flush()

    async def update_status(
        self,
        invoice_id: int,
        school_id: int,
        new_status: str,
    ) -> Invoice | None:
        """
        Update the status of an invoice.
        Status transitions are validated in the service layer; this method
        only performs the DB write.

        Valid statuses: draft, issued, partial, paid, overdue, cancelled.
        """
        return await self.update(
            invoice_id,
            {"status": new_status},
            school_id=school_id,
        )

    async def store_gateway_order_id(
        self,
        invoice_id: int,
        school_id: int,
        gateway_order_id: str,
    ) -> None:
        """
        Store the Razorpay order_id on the invoice after
        RazorpayService.create_order() returns.
        Used by the webhook handler to find the invoice via order_id.
        """
        stmt = (
            update(Invoice)
            .where(
                Invoice.id == invoice_id,
                Invoice.school_id == school_id,
            )
            .values(gateway_order_id=gateway_order_id)
        )
        await self.session.execute(stmt)
        await self.session.flush()

    # ------------------------------------------------------------------
    # Aggregate / reporting helpers
    # ------------------------------------------------------------------

    async def count_by_status(
        self,
        school_id: int,
        academic_year_id: int,
    ) -> dict[str, int]:
        """
        Return a {status: count} breakdown for a school+year.
        Used by finance dashboard KPIs.
        """
        stmt = (
            select(Invoice.status, func.count(Invoice.id))
            .where(
                Invoice.school_id == school_id,
                Invoice.academic_year_id == academic_year_id,
            )
            .group_by(Invoice.status)
        )
        result = await self.session.execute(stmt)
        return {row[0]: row[1] for row in result.all()}

    async def sum_collected(
        self,
        school_id: int,
        academic_year_id: int,
        *,
        class_id: int | None = None,
        fee_term_id: int | None = None,
    ) -> Decimal:
        """
        Sum of amount_paid across all non-cancelled invoices.
        Used by fee collection report and demand summary.
        """
        stmt = (
            select(func.coalesce(func.sum(Invoice.amount_paid), 0))
            .where(
                Invoice.school_id == school_id,
                Invoice.academic_year_id == academic_year_id,
                Invoice.status != "cancelled",
            )
        )
        if class_id is not None:
            stmt = stmt.where(Invoice.class_id == class_id)
        if fee_term_id is not None:
            stmt = stmt.where(Invoice.fee_term_id == fee_term_id)

        result = await self.session.execute(stmt)
        return Decimal(str(result.scalar_one()))

    async def sum_outstanding(
        self,
        school_id: int,
        academic_year_id: int,
        *,
        class_id: int | None = None,
    ) -> Decimal:
        """
        Sum of balance_due across all non-cancelled, non-paid invoices.
        Used by outstanding balance report.
        """
        stmt = (
            select(func.coalesce(func.sum(Invoice.balance_due), 0))
            .where(
                Invoice.school_id == school_id,
                Invoice.academic_year_id == academic_year_id,
                Invoice.status.in_(["issued", "partial", "overdue"]),
            )
        )
        if class_id is not None:
            stmt = stmt.where(Invoice.class_id == class_id)

        result = await self.session.execute(stmt)
        return Decimal(str(result.scalar_one()))


# ===========================================================================
# 4. InvoiceItemRepository
# ===========================================================================

class InvoiceItemRepository(BaseRepository[InvoiceItem]):
    """
    Data-access layer for :class:`InvoiceItem`.

    Each InvoiceItem is one component line on an invoice, with full
    GST breakdown (base_amount, gst_rate, gst_amount, total_amount,
    discount_amount, net_amount).

    Items are inserted once during invoice generation and are immutable
    after the invoice is issued (financial record integrity).
    """

    model = InvoiceItem
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "id"
    default_order_desc = False

    async def list_by_invoice(
        self,
        invoice_id: int,
        school_id: int,
    ) -> list[InvoiceItem]:
        """
        Fetch all line items for an invoice, ordered by display_order.
        Used when building the invoice PDF and the payment breakdown view.
        """
        stmt = (
            select(InvoiceItem)
            .join(Invoice, InvoiceItem.invoice_id == Invoice.id)
            .where(
                InvoiceItem.invoice_id == invoice_id,
                Invoice.school_id == school_id,
            )
            .order_by(InvoiceItem.id.asc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def bulk_create_items(
        self,
        school_id: int,
        items: list[dict[str, Any]],
    ) -> list[InvoiceItem]:
        """
        Insert all line items for an invoice in a single flush.
        Called immediately after the Invoice row is created.
        Every item gets the same school_id as the parent invoice.
        """
        for item in items:
            item["school_id"] = school_id
        return await self.bulk_create(items, resource_type="InvoiceItem")

    async def sum_gst_for_invoice(
        self,
        invoice_id: int,
        school_id: int,
    ) -> Decimal:
        """
        Sum gst_amount across all items for a given invoice.
        Used by Tally export to separate the GST portion for ledger mapping.
        """
        stmt = (
            select(func.coalesce(func.sum(InvoiceItem.gst_amount), 0))
            .select_from(InvoiceItem)
            .join(Invoice, InvoiceItem.invoice_id == Invoice.id)
            .where(
                InvoiceItem.invoice_id == invoice_id,
                Invoice.school_id == school_id,
            )
        )
        result = await self.session.execute(stmt)
        return Decimal(str(result.scalar_one()))

    async def get_item_for_component(
        self,
        invoice_id: int,
        component_id: int,
        school_id: int,
    ) -> InvoiceItem | None:
        """
        Find the line item for a specific component on an invoice.
        Used by partial payment allocation (school_choice mode) to
        identify the remaining balance per component.
        """
        stmt = (
            select(InvoiceItem)
            .join(Invoice, InvoiceItem.invoice_id == Invoice.id)
            .where(
                InvoiceItem.invoice_id == invoice_id,
                InvoiceItem.component_id == component_id,
                Invoice.school_id == school_id,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()


# ===========================================================================
# 5. InvoiceAppliedDiscountRepository
# ===========================================================================

class InvoiceAppliedDiscountRepository(
    BaseRepository[InvoiceAppliedDiscount]
):
    """
    Data-access layer for :class:`InvoiceAppliedDiscount`.

    Records every discount applied to an invoice at generation time.
    This is the audit trail proving which discounts were factored into
    the final amounts — critical for Tally reconciliation and disputes.

    Immutable after invoice generation — discounts applied after the
    fact trigger an invoice regeneration, not a new record.
    """

    model = InvoiceAppliedDiscount
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "id"
    default_order_desc = False

    async def list_by_invoice(
        self,
        invoice_id: int,
        school_id: int,
    ) -> list[InvoiceAppliedDiscount]:
        """Fetch all discount records applied to an invoice."""
        stmt = (
            select(InvoiceAppliedDiscount)
            .join(Invoice, InvoiceAppliedDiscount.invoice_id == Invoice.id)
            .where(
                InvoiceAppliedDiscount.invoice_id == invoice_id,
                Invoice.school_id == school_id,
            )
            .order_by(InvoiceAppliedDiscount.id.asc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def bulk_create_applied_discounts(
        self,
        school_id: int,
        records: list[dict[str, Any]],
    ) -> list[InvoiceAppliedDiscount]:
        """
        Insert all applied discount records for an invoice in a single flush.
        Called immediately after InvoiceItem rows are created.
        """
        return await self.bulk_create(
            records,
            resource_type="InvoiceAppliedDiscount",
        )

    async def sum_discounts_for_invoice(
        self,
        invoice_id: int,
        school_id: int,
    ) -> Decimal:
        """
        Sum of all applied discount amounts for an invoice.
        Used as a cross-check against invoice.discount_total.
        """
        stmt = (
            select(
                func.coalesce(
                    func.sum(InvoiceAppliedDiscount.amount_deducted), 0
                )
            )
            .select_from(InvoiceAppliedDiscount)
            .join(Invoice, InvoiceAppliedDiscount.invoice_id == Invoice.id)
            .where(
                InvoiceAppliedDiscount.invoice_id == invoice_id,
                Invoice.school_id == school_id,
            )
        )
        result = await self.session.execute(stmt)
        return Decimal(str(result.scalar_one()))
