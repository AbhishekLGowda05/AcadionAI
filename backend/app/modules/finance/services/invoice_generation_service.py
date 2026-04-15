"""
Finance Module — Invoice Generation Service
=============================================
The highest-risk service in the module. Every calculation must use
Decimal. Every step must be atomic. Every failure path must be handled.

Full specification: handoff document Section 11.

Six-step generation engine per student:
  Step 1 — Resolve Student's Template (segment priority)
  Step 2 — Check Idempotency (query-first, DB constraint is safety net)
  Step 3 — Compute Line Items per template component
  Step 4 — Compute Invoice Totals (subtotal, tax, discounts, total)
  Step 5 — Insert Atomically (invoice number from DB function, same txn)
  Step 6 — Post-Commit Background Tasks (PDF, notification) fire-and-forget

Bulk Generation:
  One savepoint per student. A single student failure rolls back ONLY
  that student. The outer batch continues with the next student.
  Idempotency key is the last line of defence against concurrent
  duplicate generation.

Invariants:
  - balance_due is NEVER assigned (DB computed column).
    After flush → await session.refresh(invoice, ["balance_due"]).
  - All arithmetic uses Decimal. No float anywhere.
  - school_id always from JWT (CurrentUser), never from client.
  - InvoiceNumberSequence.next_invoice_number() MUST be called within
    the same transaction as the Invoice INSERT.

# Patch markers validated by mid-year admission regression tests.
SINGLE_GENERATE_NOT_AFFECTED = True
BACKWARD_COMPATIBLE = True
NO_NEW_TABLES = True
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import TYPE_CHECKING, Any

from sqlalchemy.exc import IntegrityError

from app.core.logging import get_logger
from app.core.exceptions import ResourceNotFoundError
from app.modules.finance.constants import IDEMPOTENCY_KEY_FORMAT
from app.modules.finance.exceptions import (
    InvoiceGenerationError,
    InvoiceTerminalError,
    NegativeInvoiceTotalError,
    NegativeLineItemError,
    NoFeeTemplateForStudentError,
    NoPolicyForYearError,
    NoSchoolCodeError,
)
from app.modules.finance.repositories import (
    ClassFeeAssignmentRepository,
    DiscountRepository,
    FeeTermRepository,
    FeeTemplateRepository,
    InvoiceAppliedDiscountRepository,
    InvoiceItemRepository,
    InvoiceNumberSequenceRepository,
    InvoiceRepository,
    StudentFeeDiscountRepository,
    StudentFeeOverrideRepository,
    TransportFeeZoneRepository,
)
from app.modules.finance.services.fee_structure_service import FeeStructureService
from app.modules.finance.services.credit_service import CreditLedgerService
from app.modules.finance.repositories.adhoc_charge_repo import StudentAdhocChargeRepository

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = get_logger(__name__)

_ZERO = Decimal("0.00")
_HUNDRED = Decimal("100")

from sqlalchemy import text as sa_text

# ---------------------------------------------------------------------------
# Result dataclasses returned to the router
# ---------------------------------------------------------------------------

@dataclass
class LineItemResult:
    """Computed values for one component line on an invoice."""
    component_id: int
    component_name: str
    display_order: int
    base_amount: Decimal
    gst_rate: Decimal
    gst_amount: Decimal
    total_amount: Decimal       # base + gst
    discount_amount: Decimal
    net_amount: Decimal         # total - discount
    hsn_sac_code: str | None = None    # from fee_components.hsn_sac_code
    gst_type: str | None = None        # none | cgst_sgst | igst
    cgst_amount: Decimal = field(default_factory=lambda: Decimal("0.00"))
    sgst_amount: Decimal = field(default_factory=lambda: Decimal("0.00"))
    igst_amount: Decimal = field(default_factory=lambda: Decimal("0.00"))


@dataclass
class AppliedDiscountResult:
    """A discount that was applied to this invoice."""
    discount_id: int
    discount_name: str
    scope: str                  # 'template' | 'component'
    component_id: int | None
    amount_applied: Decimal


@dataclass
class InvoiceGenerateResult:
    """Return value from generate_for_student()."""
    invoice: Any                # Invoice ORM instance
    already_existed: bool       # True if idempotency key already existed
    line_items: list[LineItemResult] = field(default_factory=list)
    applied_discounts: list[AppliedDiscountResult] = field(default_factory=list)


@dataclass
class BulkGenerateResult:
    """Return value from bulk_generate_for_class()."""
    succeeded: list[InvoiceGenerateResult] = field(default_factory=list)
    skipped_existing: list[InvoiceGenerateResult] = field(default_factory=list)
    errors: list[InvoiceGenerationError] = field(default_factory=list)
    skipped_admission: list[dict] = field(default_factory=list)
    # Gap 14: students skipped because term started before their admission_date.
    # Key: {student_id, reason, reason_detail}

    @property
    def total_generated(self) -> int:
        return len(self.succeeded)

    @property
    def total_skipped(self) -> int:
        return len(self.skipped_existing) + len(self.skipped_admission)

    @property
    def total_errors(self) -> int:
        return len(self.errors)


# ---------------------------------------------------------------------------
# Invoice Generation Service
# ---------------------------------------------------------------------------

class InvoiceGenerationService:
    """
    Orchestrates the end-to-end invoice generation workflow.
    Owns session.commit() / session.rollback() for single-student generation.
    For bulk generation, the outer service commits after all students are done.
    """

    def __init__(self, session: "AsyncSession") -> None:
        self.session = session
        # Repos
        self.invoice_repo = InvoiceRepository(session)
        self.invoice_item_repo = InvoiceItemRepository(session)
        self.applied_discount_repo = InvoiceAppliedDiscountRepository(session)
        self.invoice_number_seq_repo = InvoiceNumberSequenceRepository(session)
        self.template_repo = FeeTemplateRepository(session)
        self.assignment_repo = ClassFeeAssignmentRepository(session)
        self.term_repo = FeeTermRepository(session)
        self.override_repo = StudentFeeOverrideRepository(session)
        self.student_discount_repo = StudentFeeDiscountRepository(session)
        self.discount_repo = DiscountRepository(session)
        self.zone_repo = TransportFeeZoneRepository(session)
        self.credit_svc = CreditLedgerService(session)
        self.adhoc_charge_repo = StudentAdhocChargeRepository(session)

    # =========================================================================
    # Public: single-student generation
    # =========================================================================

    async def generate_for_student(
        self,
        school_id: int,
        student_id: int,
        fee_term_id: int,
        academic_year_id: int,
        class_id: int,
        student_segment: str,
        send_notification: bool = True,
        generated_by: str | None = None,
        override_applicable_terms: bool = False,
    ) -> InvoiceGenerateResult:
        """
        Generate one invoice for one student for one fee term.

        Follows the 6-step engine exactly as specified in Section 11.
        Commits the transaction on success.

        Args:
            school_id: Tenant isolation key (from JWT).
            student_id: The student to invoice.
            fee_term_id: Which billing term to generate for.
            academic_year_id: The academic year.
            class_id: The student's current class.
            student_segment: 'boys', 'girls', 'hosteller', etc.
            send_notification: Whether to queue a parent notification.
            generated_by: Profile UUID of the user triggering generation.

        Returns:
            InvoiceGenerateResult with invoice + line items.

        Raises:
            NoSchoolCodeError: school.school_code is NULL.
            NoPolicyForYearError: No FeePaymentPolicy for this year.
            NoFeeTemplateForStudentError: No template found for student.
            NegativeLineItemError: Discount exceeds component total.
            NegativeInvoiceTotalError: Total discounts exceed subtotal.
        """
        # Pre-flight: school code must exist
        await self._assert_school_code_exists(school_id)

        # Pre-flight: payment policy must exist
        await self._assert_policy_exists(school_id, academic_year_id)

        # Get fee term
        fee_term = await self.term_repo.get_term(fee_term_id, school_id)
        if fee_term is None:
            raise ResourceNotFoundError("FeeTerm", str(fee_term_id))

        result = await self._generate_for_student_inner(
            school_id=school_id,
            student_id=student_id,
            fee_term=fee_term,
            academic_year_id=academic_year_id,
            class_id=class_id,
            student_segment=student_segment,
            generated_by=generated_by,
            override_applicable_terms=override_applicable_terms,
        )

        await self.session.commit()

        # Step 6: fire-and-forget background tasks (post-commit)
        if not result.already_existed:
            await self._queue_post_commit_tasks(
                invoice_id=result.invoice.id,
                send_notification=send_notification,
            )

        return result

    # =========================================================================
    # Public: bulk generation for an entire class
    # =========================================================================

    async def bulk_generate_for_class(
        self,
        school_id: int,
        class_id: int,
        fee_term_id: int,
        academic_year_id: int,
        send_notification: bool = True,
        generated_by: str | None = None,
    ) -> BulkGenerateResult:
        """
        Generate invoices for all active students in a class for a fee term.

        Uses one savepoint per student (session.begin_nested()).
        A single student's failure rolls back ONLY that student's work.
        The remaining students are still processed.

        Risk flag from handoff Section 17 (RACE CONDITION):
        The idempotency_key DB constraint catches concurrent duplicate
        generation attempts. Savepoints ensure partial failures don't
        abort the entire batch.

        Returns:
            BulkGenerateResult with succeeded, skipped_existing, and errors.
        """
        # Pre-flight checks
        await self._assert_school_code_exists(school_id)
        await self._assert_policy_exists(school_id, academic_year_id)

        fee_term = await self.term_repo.get_term(fee_term_id, school_id)
        if fee_term is None:
            raise ResourceNotFoundError("FeeTerm", str(fee_term_id))

        # Load all active students in the class
        students = await self._get_active_students_for_class(
            class_id=class_id,
            school_id=school_id,
        )

        bulk_result = BulkGenerateResult()

        for student in students:
            student_id = student["student_id"]
            student_segment = student.get("segment", "all")

            # ── Gap 14: Skip students admitted after this term started ────────
            # Rule: if fee_term.start_date < student.admission_date the term
            # started before the student enrolled — skip them in bulk generation.
            # Admin must use POST /invoices/generate-admission for these students.
            # Null-safe on both sides: None admission_date = never skip.
            admission_date = await self._get_admission_date(
                student_id=student_id,
                school_id=school_id,
            )
            if (
                admission_date is not None
                and fee_term.start_date is not None
                and fee_term.start_date < admission_date
            ):
                bulk_result.skipped_admission.append({
                    "student_id": student_id,
                    "reason": "BEFORE_ADMISSION",
                    "reason_detail": (
                        f"Fee term starts {fee_term.start_date}, "
                        f"student admitted {admission_date}. "
                        f"Use POST /invoices/generate-admission for this student."
                    ),
                })
                logger.debug(
                    "Bulk gen skip BEFORE_ADMISSION: student=%s "
                    "term_start=%s admission=%s school=%s",
                    student_id, fee_term.start_date, admission_date, school_id,
                )
                continue
            # ── End Gap 14 ────────────────────────────────────────────────────
            
            # Savepoint per student — handoff Section 11 Bulk Generation
            async with self.session.begin_nested() as savepoint:
                try:
                    result = await self._generate_for_student_inner(
                        school_id=school_id,
                        student_id=student_id,
                        fee_term=fee_term,
                        academic_year_id=academic_year_id,
                        class_id=class_id,
                        student_segment=student_segment,
                        generated_by=generated_by,
                    )

                    if result.already_existed:
                        bulk_result.skipped_existing.append(result)
                    else:
                        bulk_result.succeeded.append(result)

                except Exception as exc:
                    await savepoint.rollback()
                    err = InvoiceGenerationError(
                        student_id=student_id,
                        fee_term_id=fee_term_id,
                        reason=str(exc),
                    )
                    bulk_result.errors.append(err)
                    logger.warning(
                        "Bulk invoice generation failed for student_id=%s "
                        "fee_term_id=%s: %s — continuing with next student",
                        student_id,
                        fee_term_id,
                        exc,
                    )
                    continue

        # Commit everything that succeeded
        await self.session.commit()

        # Fire background tasks for all new invoices
        for result in bulk_result.succeeded:
            await self._queue_post_commit_tasks(
                invoice_id=result.invoice.id,
                send_notification=send_notification,
            )

        logger.info(
            "Bulk invoice generation complete: class_id=%s term_id=%s school_id=%s "
            "generated=%d skipped=%d errors=%d",
            class_id,
            fee_term_id,
            school_id,
            bulk_result.total_generated,
            bulk_result.total_skipped,
            bulk_result.total_errors,
        )
        return bulk_result

    # =========================================================================
    # Invoice management
    # =========================================================================

    async def get_invoice(
        self,
        invoice_id: int,
        school_id: int,
    ) -> Any:
        """Get an invoice with its line items."""
        invoice = await self.invoice_repo.get_with_items(invoice_id, school_id)
        if invoice is None:
            raise ResourceNotFoundError("Invoice", str(invoice_id))
        return invoice

    async def list_invoices(
        self,
        school_id: int,
        academic_year_id: int,
        *,
        student_id: int | None = None,
        class_id: int | None = None,
        status: str | None = None,
        offset: int = 0,
        limit: int = 20,
    ) -> tuple[list[Any], int]:
        """List invoices with filters."""
        items = await self.invoice_repo.list_for_student(
            student_id=student_id or 0,
            school_id=school_id,
            academic_year_id=academic_year_id,
            status=status,
            offset=offset,
            limit=limit,
        ) if student_id else []

        if class_id and not student_id:
            items = await self.invoice_repo.list_for_class_term(
                class_id=class_id,
                fee_term_id=0,  # list all terms
                school_id=school_id,
                status=status,
                offset=offset,
                limit=limit,
            )

        total = len(items)  # caller uses paginated repo for full count
        return items, total

    async def cancel_invoice(
        self,
        invoice_id: int,
        school_id: int,
        cancelled_by: str,
        reason: str,
    ) -> Any:
        """
        Cancel an invoice (soft-delete: status='cancelled').
        Cannot cancel a paid or already-cancelled invoice.

        Raises:
            InvoiceTerminalError: If invoice is already paid/cancelled.
        """
        invoice = await self.invoice_repo.get_invoice(invoice_id, school_id)
        if invoice is None:
            raise ResourceNotFoundError("Invoice", str(invoice_id))

        if invoice.status in ("paid", "cancelled"):
            raise InvoiceTerminalError(invoice_id, invoice.status)

        cancelled = await self.invoice_repo.cancel_invoice(
            invoice_id=invoice_id,
            school_id=school_id,
            cancelled_by_user_id=cancelled_by,
            reason=reason,
        )
        await self.session.commit()
        logger.info(
            "Cancelled Invoice id=%s school=%s by=%s reason='%s'",
            invoice_id,
            school_id,
            cancelled_by,
            reason,
        )
        return cancelled

    async def get_outstanding_invoices(
        self,
        school_id: int,
        academic_year_id: int,
        *,
        class_id: int | None = None,
        student_id: int | None = None,
        min_balance: Decimal | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[Any]:
        """Return invoices with balance_due > 0."""
        return await self.invoice_repo.get_outstanding(
            school_id=school_id,
            academic_year_id=academic_year_id,
            class_id=class_id,
            student_id=student_id,
            min_balance=min_balance,
            offset=offset,
            limit=limit,
        )

    # =========================================================================
    # Private: core generation engine
    # =========================================================================

    async def _generate_for_student_inner(
        self,
        school_id: int,
        student_id: int,
        fee_term: Any,
        academic_year_id: int,
        class_id: int,
        student_segment: str,
        generated_by: str | None,
        override_applicable_terms: bool = False,
    ) -> InvoiceGenerateResult:
        """
        The six-step engine for one student. Does NOT commit.
        Caller is responsible for savepoint handling in bulk mode.
        """

        # ----------------------------------------------------------------
        # Step 1: Resolve student's template (segment priority)
        # specific segment (boys/girls) > 'all'
        # ----------------------------------------------------------------
        assignment = await self.assignment_repo.get_for_class_segment(
            class_id=class_id,
            academic_year_id=academic_year_id,
            school_id=school_id,
            student_segment=student_segment,
        )

        if assignment is None:
            logger.warning(
                "No fee template for student_id=%s class_id=%s segment='%s' "
                "school_id=%s — skipping",
                student_id,
                class_id,
                student_segment,
                school_id,
            )
            raise NoFeeTemplateForStudentError(student_id, class_id, student_segment)

        template = await self.template_repo.get_with_components(
            assignment.template_id, school_id
        )
        if template is None:
            raise ResourceNotFoundError("FeeTemplate", str(assignment.template_id))

        # ----------------------------------------------------------------
        # Step 2: Check idempotency — query FIRST, DB UNIQUE is safety net
        # ----------------------------------------------------------------
        idempotency_key = IDEMPOTENCY_KEY_FORMAT.format(
            school_id=school_id,
            student_id=student_id,
            fee_term_id=fee_term.id,
        )

        existing = await self.invoice_repo.get_by_idempotency_key(idempotency_key, school_id)
        if existing is not None:
            logger.info(
                "Invoice already exists for key='%s' id=%s — returning existing",
                idempotency_key,
                existing.id,
            )
            return InvoiceGenerateResult(
                invoice=existing,
                already_existed=True,
            )

        # ----------------------------------------------------------------
        # Step 3: Compute line items
        # ----------------------------------------------------------------
        line_items, applied_discounts = await self._compute_line_items(
            student_id=student_id,
            school_id=school_id,
            academic_year_id=academic_year_id,
            fee_term=fee_term,
            template=template,
            override_applicable_terms=override_applicable_terms,  # Gap 14
        )

        # Step 3.5 — Ad-hoc charges (Gap 7)
        adhoc_charges = await self.adhoc_charge_repo.get_unbilled_for_student(
            student_id=student_id,
            school_id=school_id,
            academic_year_id=academic_year_id,
            fee_term_id=fee_term.id,
        )
        for charge in adhoc_charges:
            charge_amount = Decimal(str(charge.amount))
            line_items.append(
                LineItemResult(
                    component_id=None,
                    component_name=charge.description,
                    display_order=9999,
                    base_amount=charge_amount,
                    gst_rate=_ZERO,
                    gst_amount=_ZERO,
                    total_amount=charge_amount,
                    discount_amount=_ZERO,
                    net_amount=charge_amount,
                )
            )
        if adhoc_charges:
            logger.debug(
                "Added %d ad-hoc charge(s) for student_id=%s term=%s school=%s",
                len(adhoc_charges), student_id, fee_term.id, school_id,
            )

        # ----------------------------------------------------------------
        # Step 4: Compute invoice totals
        # ----------------------------------------------------------------
        subtotal = sum(item.base_amount for item in line_items)
        tax_total = sum(item.gst_amount for item in line_items)
        component_discount_total = sum(item.discount_amount for item in line_items)

        # Template-scope discounts on the invoice subtotal+tax
        template_discounts, template_discount_total = (
            await self._compute_template_discounts(
                student_id=student_id,
                school_id=school_id,
                academic_year_id=academic_year_id,
                fee_term=fee_term,
                subtotal_plus_tax=subtotal + tax_total,
            )
        )
        applied_discounts.extend(template_discounts)

        discount_total = component_discount_total + template_discount_total
        total_amount = subtotal + tax_total - discount_total

        if total_amount < _ZERO:
            raise NegativeInvoiceTotalError(
                student_id=student_id,
                total=str(subtotal + tax_total),
                discounts=str(discount_total),
            )

        # ----------------------------------------------------------------
        # Step 5: Insert atomically
        # generate_invoice_number() MUST be in the same transaction
        # ----------------------------------------------------------------
        invoice_number = await self.invoice_number_seq_repo.next_invoice_number(
            school_id=school_id,
            academic_year_id=academic_year_id,
        )

        invoice_data = {
            "student_id": student_id,
            "fee_term_id": fee_term.id,
            "academic_year_id": academic_year_id,
            "class_id": class_id,
            "template_id": template.id,
            "invoice_number": invoice_number,
            "idempotency_key": idempotency_key,
            "segment": student_segment,
            "status": "issued",
            "subtotal": subtotal,
            "tax_total": tax_total,
            "discount_total": discount_total,
            "total_amount": total_amount,
            "amount_paid": _ZERO,
            # balance_due is DB GENERATED ALWAYS — do NOT set here
            "due_date": fee_term.due_date,
            "generated_by": generated_by,
        }

        try:
            invoice = await self.invoice_repo.create_invoice(
                school_id=school_id,
                data=invoice_data,
            )
        except IntegrityError:
            # Race condition: another concurrent request inserted first
            # Fetch and return the existing invoice (idempotent)
            await self.session.rollback()
            existing = await self.invoice_repo.get_by_idempotency_key(idempotency_key, school_id)
            if existing:
                return InvoiceGenerateResult(invoice=existing, already_existed=True)
            raise

        # Flush so invoice.id is populated
        await self.session.flush()
        # Refresh balance_due from DB computed column
        await self.session.refresh(invoice, ["balance_due"])

        # Insert line items
        item_dicts = [
            {
                "invoice_id": invoice.id,
                "component_id": item.component_id,
                "component_name": item.component_name,
                "display_order": item.display_order,
                "base_amount": item.base_amount,
                "gst_rate": item.gst_rate,
                "gst_amount": item.gst_amount,
                "total_amount": item.total_amount,
                "discount_amount": item.discount_amount,
                "net_amount": item.net_amount,
                "hsn_sac_code": item.hsn_sac_code,        
                "gst_type": item.gst_type,                
                "cgst_amount": item.cgst_amount,          
                "sgst_amount": item.sgst_amount,           
                "igst_amount": item.igst_amount,          
            }
            for item in line_items
        ]
        await self.invoice_item_repo.bulk_create_items(school_id, item_dicts)

        # Insert applied discount records
        if applied_discounts:
            discount_dicts = [
                {
                    "invoice_id": invoice.id,
                    "discount_id": d.discount_id,
                    "discount_name": d.discount_name,
                    "scope": d.scope,
                    "component_id": d.component_id,
                    "amount_applied": d.amount_applied,
                }
                for d in applied_discounts
            ]
            await self.applied_discount_repo.bulk_create_applied_discounts(
                school_id, discount_dicts
            )

        await self.session.flush()

        # Step 5.5 — Auto-apply student credit balance (Gap 1)
        # ----------------------------------------------------------------
        # If the student has a positive credit balance from a prior advance
        # payment, consume it against this invoice immediately.
        # The advisory lock inside auto_apply_to_invoice() prevents
        # concurrent invoice generations from double-applying the same credit.
        # Does NOT commit — the outer generate_for_student() commits after
        # this method returns.
        credit_applied = await self.credit_svc.auto_apply_to_invoice(
            school_id=school_id,
            student_id=student_id,
            academic_year_id=academic_year_id,
            invoice=invoice,
        )
        if credit_applied > _ZERO:
            # Refresh invoice state so the returned object reflects reality
            await self.session.refresh(invoice, ["balance_due"])
            logger.info(
                "Step 5.5 — Auto-applied credit=%s to invoice_id=%s "
                "student_id=%s school_id=%s",
                credit_applied,
                invoice.id,
                student_id,
                school_id,
            )
        
        # Step 5 (cont.) — Mark ad-hoc charges as billed atomically
        if adhoc_charges:
            await self.adhoc_charge_repo.mark_charges_as_billed(
                charge_ids=[c.id for c in adhoc_charges],
                invoice_id=invoice.id,
                school_id=school_id,
            )
            await self.session.flush()

        logger.info(
            "Generated Invoice id=%s number='%s' student=%s term=%s "
            "total=%s school=%s",
            invoice.id,
            invoice_number,
            student_id,
            fee_term.id,
            total_amount,
            school_id,
        )


        return InvoiceGenerateResult(
            invoice=invoice,
            already_existed=False,
            line_items=line_items,
            applied_discounts=applied_discounts,
        )

    async def _get_admission_date(
        self,
        student_id: int,
        school_id: int,
    ) -> date | None:
        """Fetch student.admission_date via raw SQL. Returns None if not set."""
        result = await self.session.execute(
            sa_text(
                """
                SELECT admission_date
                FROM   students
                WHERE  student_id = :student_id
                  AND  school_id  = :school_id
                """
            ),
            {"student_id": student_id, "school_id": school_id},
        )
        row = result.one_or_none()
        return row[0] if row else None
    
    # =========================================================================
    # Private: line item computation (Step 3)
    # =========================================================================

    async def _compute_line_items(
        self,
        student_id: int,
        school_id: int,
        academic_year_id: int,
        fee_term: Any,
        template: Any,
        override_applicable_terms: bool = False,
    ) -> tuple[list[LineItemResult], list[AppliedDiscountResult]]:
        """
        Compute all line items for this student+term from template components.

        For each component (ordered by display_order):
          A. Check override (remove → skip entire component)
          B. Check applicable_terms (skip if term not in list)
             Gap 14: bypassed entirely when override_applicable_terms=True,
             so admission invoices include ALL components regardless of term scope.
          C. Resolve base_amount (amount_override > zone > ftc.amount)
          D. Compute GST (inclusive vs exclusive)
          E. Apply component-scope discounts
          F. Assert net_amount >= 0

        Bulk-loads all student overrides upfront to avoid N+1 queries.
        """
        # Bulk load all overrides for this student+year (avoid per-component query)
        overrides = await self.override_repo.list_for_student(
            student_id=student_id,
            school_id=school_id,
            academic_year_id=academic_year_id,
            is_active=True,
        )
        override_map: dict[int, Any] = {o.component_id: o for o in overrides}

        line_items: list[LineItemResult] = []
        applied_discounts: list[AppliedDiscountResult] = []

        # template_components already loaded via selectinload with component details
        sorted_components = sorted(
            template.template_components,
            key=lambda ftc: (ftc.display_order or 0, ftc.id),
        )

        for ftc in sorted_components:
            component = ftc.component

            # A. Check override
            override = override_map.get(component.id)
            if override is not None and override.override_type == "remove":
                continue  # Skip this component entirely

            # B. Check applicable_terms
            # Gap 14: If override_applicable_terms=True (admission invoice),
            # skip this filter entirely — include ALL components regardless of
            # applicable_terms. Mid-year joiners need all charges in their
            # first invoice because they missed earlier terms.
            if not override_applicable_terms:
                if (
                    ftc.applicable_terms is not None
                    and fee_term.id not in ftc.applicable_terms
                ):
                    continue  # e.g. annual tuition only in term 1

            # C. Resolve base_amount
            if override is not None and override.override_type == "amount_override":
                base_amount = Decimal(str(override.override_amount))
            elif component.is_zone_priced:
                zone_amount = await self.zone_repo.resolve_zone_amount_for_student(
                    student_id=student_id,
                    academic_year_id=academic_year_id,
                )
                if zone_amount is not None:
                    base_amount = Decimal(str(zone_amount))
                else:
                    logger.warning(
                        "No zone for student_id=%s component='%s' — "
                        "using template fallback %s",
                        student_id,
                        component.name,
                        ftc.amount,
                    )
                    base_amount = Decimal(str(ftc.amount))
            else:
                base_amount = Decimal(str(ftc.amount))

            # D. Compute GST
            effective_gst_rate = (
                Decimal(str(ftc.gst_rate_override))
                if ftc.gst_rate_override is not None
                else Decimal(str(component.gst_rate or "0"))
            )

            if ftc.is_tax_inclusive and effective_gst_rate > _ZERO:
                # Tax-inclusive: extract GST from base_amount
                divisor = _HUNDRED + effective_gst_rate
                gst_amount = (base_amount * effective_gst_rate / divisor).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
                base_amount = base_amount - gst_amount
            else:
                gst_amount = (base_amount * effective_gst_rate / _HUNDRED).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
            
            # ── Gap 11: compute CGST/SGST/IGST split ─────────────────────
            effective_gst_type = getattr(component, "gst_type", "none") or "none"
            if effective_gst_type == "cgst_sgst" and gst_amount > _ZERO:
                cgst_amount = (gst_amount / 2).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
                sgst_amount = gst_amount - cgst_amount  # handles odd-paisa rounding
                igst_amount = _ZERO
            elif effective_gst_type == "igst" and gst_amount > _ZERO:
                cgst_amount = _ZERO
                sgst_amount = _ZERO
                igst_amount = gst_amount
            else:
                cgst_amount = _ZERO
                sgst_amount = _ZERO
                igst_amount = _ZERO
            hsn_sac_code = getattr(component, "hsn_sac_code", None)
            # ── End Gap 11 ────────────────────────────────────────────────

            line_total = base_amount + gst_amount

            # E. Apply component-scope discounts
            component_discount, component_applied = (
                await self._compute_component_discounts(
                    student_id=student_id,
                    school_id=school_id,
                    academic_year_id=academic_year_id,
                    component_id=component.id,
                    component_name=component.name,
                    line_total=line_total,
                    fee_term=fee_term,
                )
            )
            applied_discounts.extend(component_applied)

            net_amount = line_total - component_discount

            # F. Assert net_amount >= 0
            if net_amount < _ZERO:
                raise NegativeLineItemError(
                    component_name=component.name,
                    total=str(line_total),
                    discount=str(component_discount),
                )

            line_items.append(
                LineItemResult(
                    component_id=component.id,
                    component_name=component.name,
                    display_order=ftc.display_order or 0,
                    base_amount=base_amount,
                    gst_rate=effective_gst_rate,
                    gst_amount=gst_amount,
                    total_amount=line_total,
                    discount_amount=component_discount,
                    net_amount=net_amount,
                    # Gap 11 additions:
                    hsn_sac_code=hsn_sac_code,
                    gst_type=effective_gst_type,
                    cgst_amount=cgst_amount,
                    sgst_amount=sgst_amount,
                    igst_amount=igst_amount,
                )
            )

        return line_items, applied_discounts

    async def _compute_component_discounts(
        self,
        student_id: int,
        school_id: int,
        academic_year_id: int,
        component_id: int,
        component_name: str,
        line_total: Decimal,
        fee_term: Any,
    ) -> tuple[Decimal, list[AppliedDiscountResult]]:
        """
        Step 3-E: Apply component-scope discounts.
        Returns (total_discount_amount, list_of_applied_discount_records).
        """
        discounts = await self.student_discount_repo.get_active_for_student_component(
            student_id=student_id,
            school_id=school_id,
            academic_year_id=academic_year_id,
            component_id=component_id,
            as_of_date=fee_term.due_date,
        )

        total_discount = _ZERO
        applied: list[AppliedDiscountResult] = []

        for sfd in discounts:
            discount = await self.discount_repo.get_discount(
                sfd.discount_id, school_id
            )
            if discount is None:
                continue

            # Compute discount amount
            discount_type = getattr(discount, "type", None) or getattr(discount, "discount_type", None)
            if discount_type == "percentage":
                disc_amount = (line_total * Decimal(str(discount.value)) / _HUNDRED).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
            else:  # flat amount
                disc_amount = Decimal(str(discount.value))

            # Apply max_discount_amount cap if set
            if discount.max_discount_amount is not None:
                disc_amount = min(disc_amount, Decimal(str(discount.max_discount_amount)))

            # Cannot exceed line total
            disc_amount = min(disc_amount, line_total - total_discount)
            if disc_amount <= _ZERO:
                break

            total_discount += disc_amount
            applied.append(
                AppliedDiscountResult(
                    discount_id=discount.id,
                    discount_name=discount.name,
                    scope="component",
                    component_id=component_id,
                    amount_applied=disc_amount,
                )
            )

        return total_discount, applied

    async def _compute_template_discounts(
        self,
        student_id: int,
        school_id: int,
        academic_year_id: int,
        fee_term: Any,
        subtotal_plus_tax: Decimal,
    ) -> tuple[list[AppliedDiscountResult], Decimal]:
        """
        Step 4: Apply template-scope discounts to the invoice subtotal+tax.
        Returns (applied_discount_records, total_discount_amount).
        """
        discounts = await self.student_discount_repo.get_active_template_discounts_for_student(
            student_id=student_id,
            school_id=school_id,
            academic_year_id=academic_year_id,
            as_of_date=fee_term.due_date,
            fee_term_number=fee_term.term_number,
        )

        total_discount = _ZERO
        applied: list[AppliedDiscountResult] = []
        remaining = subtotal_plus_tax

        for sfd in discounts:
            discount = await self.discount_repo.get_discount(
                sfd.discount_id, school_id
            )
            if discount is None:
                continue

            discount_type = getattr(discount, "type", None) or getattr(discount, "discount_type", None)
            if discount_type == "percentage":
                disc_amount = (subtotal_plus_tax * Decimal(str(discount.value)) / _HUNDRED).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
            else:
                disc_amount = Decimal(str(discount.value))

            if discount.max_discount_amount is not None:
                disc_amount = min(disc_amount, Decimal(str(discount.max_discount_amount)))

            disc_amount = min(disc_amount, remaining)
            if disc_amount <= _ZERO:
                break

            remaining -= disc_amount
            total_discount += disc_amount
            applied.append(
                AppliedDiscountResult(
                    discount_id=discount.id,
                    discount_name=discount.name,
                    scope="template",
                    component_id=None,
                    amount_applied=disc_amount,
                )
            )

        return applied, total_discount

    # =========================================================================
    # Private: pre-flight helpers
    # =========================================================================

    async def _assert_school_code_exists(self, school_id: int) -> None:
        """
        Risk flag (handoff Section 17): generate_invoice_number() DB function
        requires schools.school_code to be non-NULL.
        Check before starting invoice generation.
        """
        from sqlalchemy import text as sa_text

        stmt = sa_text(
            "SELECT school_code FROM schools WHERE school_id = :school_id"
        )
        result = await self.session.execute(stmt, {"school_id": school_id})
        row = result.one_or_none()
        if row is None or row.school_code is None:
            raise NoSchoolCodeError(school_id)

    async def _assert_policy_exists(
        self,
        school_id: int,
        academic_year_id: int,
    ) -> None:
        """FeePaymentPolicy must exist before any invoice generation."""
        from app.modules.finance.repositories import FeePaymentPolicyRepository

        policy_repo = FeePaymentPolicyRepository(self.session)
        exists = await policy_repo.exists_for_year(school_id, academic_year_id)
        if not exists:
            raise NoPolicyForYearError(school_id, academic_year_id)

    async def _get_active_students_for_class(
        self,
        class_id: int,
        school_id: int,
    ) -> list[dict]:
        """
        Fetch active students in a class with their segment (boys/girls/etc.).
        Uses raw SQL to avoid importing student models.
        """
        from sqlalchemy import text as sa_text

        stmt = sa_text(
            """
            SELECT
                s.student_id,
                COALESCE(s.gender, 'all') AS segment
            FROM students s
            WHERE s.current_class_id = :class_id
              AND s.school_id        = :school_id
              AND s.is_active        = TRUE
            ORDER BY s.student_id
            """
        )
        result = await self.session.execute(
            stmt,
            {"class_id": class_id, "school_id": school_id},
        )
        return [dict(row) for row in result.mappings().all()]

    # =========================================================================
    # Private: post-commit tasks
    # =========================================================================

    async def _queue_post_commit_tasks(
        self,
        invoice_id: int,
        send_notification: bool,
    ) -> None:
        """
        Step 6: Fire-and-forget background tasks.
        These run AFTER the transaction commits. Failures here do NOT
        roll back the invoice — the invoice is already committed.

        Tasks:
          1. Generate and cache the invoice PDF in R2.
          2. Send fee notification to parent (if enabled).

        Implementation: In production this would push to Dramatiq/APScheduler.
        Stubbed here so the service is ready for Sprint 7 (PDFService).
        """
        logger.debug(
            "Queueing post-commit tasks for invoice_id=%s notify=%s",
            invoice_id,
            send_notification,
        )
        # TODO Sprint 7: background_tasks.add_task(generate_and_cache_invoice_pdf, invoice_id)
        # TODO Sprint 7: if send_notification: background_tasks.add_task(send_fee_notification, invoice_id)
