"""
Finance Module — Admission Invoice Service (Gap 14)
====================================================
Gap 14: Mid-Year Admission & Pro-Rated Fee Generation

Use case:
    A student joins in November (Term 2). The school has already generated
    Term 1 invoices for the class. For this new student:
        - They should NOT receive Term 1 invoice (missed term)
        - For Term 2 onwards → normal bulk generation (handled by gap 14 patch)
        - Special case: annual/one-time components with applicable_terms=[1]
          may need to be charged in the JOINING term instead of Term 1

This service handles the special "generate-admission" endpoint that:
    1. Generates ONE invoice for the student's joining term
    2. Ignores applicable_terms restrictions (all components included)
       because the student is a new joiner — all charges are due now
    3. Respects overrides and discounts normally
    4. The generated invoice is identical in structure to a regular invoice

Difference from normal generate:
    Normal generate: respects applicable_terms (annual components only in Term 1)
    Admission generate: all active template components are included regardless
                        of applicable_terms, since the student missed earlier terms

The "pro-rating" in the gap name refers to this: instead of getting a blank
invoice for a missed term, the student gets a consolidated charge for all
applicable fees in their joining term.

Technical implementation:
    Calls InvoiceGenerationService._generate_for_student_inner() with
    a flag that disables applicable_terms filtering for this invocation.
    This is the cleanest approach — reuse the battle-tested engine.

Invariants:
    - school_id always from JWT
    - All amounts Decimal, never float
    - Idempotent: if invoice already exists for this student+term, return it
    - balance_due never assigned directly
    - invoice.invalidate_pdf_cache() after any financial change
"""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING, Any

from sqlalchemy import text

from app.core.exceptions import ResourceNotFoundError
from app.core.logging import get_logger
from app.modules.finance.repositories.invoice_repo import InvoiceRepository
from app.modules.finance.services.invoice_generation_service import (
    InvoiceGenerationService,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = get_logger(__name__)


class AdmissionInvoiceService:
    """
    Generates invoices for mid-year admission students.

    For a mid-year joiner, ALL template components are included regardless
    of applicable_terms — because the student is being billed for the first
    time and needs to pay all one-time/annual charges in their joining term.

    Owns session.commit() / session.rollback() (via InvoiceGenerationService).
    """

    def __init__(self, session: "AsyncSession") -> None:
        self.session = session
        self.invoice_repo = InvoiceRepository(session)
        self.gen_service = InvoiceGenerationService(session)

    async def generate_admission_invoice(
        self,
        school_id: int,
        student_id: int,
        fee_term_id: int,
        requested_by: str,
    ) -> dict:
        """
        Generate an invoice for a mid-year admission student.

        This endpoint ignores applicable_terms restrictions — ALL active
        template components are included because this is the student's
        first invoice and they are being charged for joining-term fees
        regardless of which "term" annual components normally appear in.

        Args:
            school_id:    Tenant key (from JWT).
            student_id:   New student to invoice.
            fee_term_id:  The term they are joining in.
            requested_by: Admin UUID.

        Returns:
            dict with:
                invoice_id, invoice_number, total_amount, balance_due,
                already_existed, student_id, fee_term_id,
                admission_date, term_start_date

        Raises:
            ResourceNotFoundError: Student or fee term not found.
            ValueError: Student has no fee template for their class.
        """
        # ── Verify student exists and get admission info ───────────────────
        student_info = await self._get_student_info(student_id, school_id)
        if student_info is None:
            raise ResourceNotFoundError("Student", str(student_id))

        # ── Verify fee term exists ────────────────────────────────────────
        term_info = await self._get_term_info(fee_term_id, school_id)
        if term_info is None:
            raise ResourceNotFoundError("FeeTerm", str(fee_term_id))

        # ── Check idempotency: does invoice already exist? ─────────────────
        idempotency_key = f"{school_id}:{student_id}:{fee_term_id}"
        existing = await self.invoice_repo.get_by_idempotency_key(
            idempotency_key, school_id
        )
        if existing is not None:
            logger.info(
                "Admission invoice already exists: student=%s term=%s school=%s",
                student_id, fee_term_id, school_id,
            )
            return {
                "invoice_id": existing.id,
                "invoice_number": existing.invoice_number,
                "total_amount": existing.total_amount,
                "balance_due": existing.balance_due,
                "already_existed": True,
                "student_id": student_id,
                "fee_term_id": fee_term_id,
                "admission_date": student_info.get("admission_date"),
                "term_start_date": term_info.get("start_date"),
            }

        # ── Generate invoice with applicable_terms bypass ──────────────────
        # Pass override_applicable_terms=True so the engine skips the
        # applicable_terms filter for this invocation.
        result = await self.gen_service.generate_for_student(
            school_id=school_id,
            student_id=student_id,
            fee_term_id=fee_term_id,
            requested_by=requested_by,
            override_applicable_terms=True,   # ← Gap 14 flag
        )

        logger.info(
            "Admission invoice generated: student=%s term=%s invoice=%s school=%s",
            student_id, fee_term_id, result.invoice_id, school_id,
        )
        return {
            "invoice_id": result.invoice_id,
            "invoice_number": result.invoice_number,
            "total_amount": result.total_amount,
            "balance_due": result.balance_due,
            "already_existed": result.already_existed,
            "student_id": student_id,
            "fee_term_id": fee_term_id,
            "admission_date": student_info.get("admission_date"),
            "term_start_date": term_info.get("start_date"),
        }

    async def validate_mid_year_student(
        self,
        school_id: int,
        student_id: int,
        fee_term_id: int,
    ) -> dict:
        """
        Validate that a student is genuinely a mid-year admission
        and should use the generate-admission endpoint.

        Returns:
            {
                is_mid_year: bool,
                admission_date: date | None,
                term_start_date: date | None,
                days_after_term_start: int | None,
                recommendation: str
            }
        """
        student = await self._get_student_info(student_id, school_id)
        term = await self._get_term_info(fee_term_id, school_id)

        if student is None or term is None:
            return {"is_mid_year": False, "recommendation": "Student or term not found."}

        admission_date = student.get("admission_date")
        term_start = term.get("start_date")

        if admission_date is None:
            return {
                "is_mid_year": False,
                "admission_date": None,
                "term_start_date": term_start,
                "days_after_term_start": None,
                "recommendation": (
                    "Student has no admission_date set. "
                    "Use normal bulk generation."
                ),
            }

        if term_start is None:
            return {
                "is_mid_year": False,
                "admission_date": admission_date,
                "term_start_date": None,
                "days_after_term_start": None,
                "recommendation": "Fee term has no start_date. Use normal generation.",
            }

        days_after = (admission_date - term_start).days

        if days_after <= 0:
            # Admitted on or before term start → normal generation
            return {
                "is_mid_year": False,
                "admission_date": admission_date,
                "term_start_date": term_start,
                "days_after_term_start": days_after,
                "recommendation": (
                    "Student was admitted before or on term start. "
                    "Use normal POST /invoices/generate or bulk generation."
                ),
            }

        return {
            "is_mid_year": True,
            "admission_date": admission_date,
            "term_start_date": term_start,
            "days_after_term_start": days_after,
            "recommendation": (
                f"Student admitted {days_after} days after term start. "
                f"Use POST /invoices/generate-admission to create their "
                f"first invoice with all applicable components."
            ),
        }

    # ── Private helpers ────────────────────────────────────────────────────

    async def _get_student_info(
        self,
        student_id: int,
        school_id: int,
    ) -> dict | None:
        """Fetch student's admission_date. Raw SQL (cross-module)."""
        result = await self.session.execute(
            text(
                """
                SELECT student_id, admission_date
                FROM   students
                WHERE  student_id = :student_id
                  AND  school_id  = :school_id
                """
            ),
            {"student_id": student_id, "school_id": school_id},
        )
        row = result.mappings().one_or_none()
        return dict(row) if row else None

    async def _get_term_info(
        self,
        fee_term_id: int,
        school_id: int,
    ) -> dict | None:
        """Fetch fee term start_date. Raw SQL."""
        result = await self.session.execute(
            text(
                """
                SELECT id, name, start_date, end_date, due_date
                FROM   fee_terms
                WHERE  id        = :term_id
                  AND  school_id = :school_id
                """
            ),
            {"term_id": fee_term_id, "school_id": school_id},
        )
        row = result.mappings().one_or_none()
        return dict(row) if row else None