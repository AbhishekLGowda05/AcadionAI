"""
Finance Module — Report Service
===================================
Generates all 20+ financial reports defined in handoff Section 5.

Report categories:
  Fee Reports:
    - Fee Collection Report        (payments collected in a period)
    - Outstanding Fees Report      (unpaid/partial invoices)
    - Student Fee Summary          (full year summary per student)
    - Fee Receipt Book             (sequential receipt log)
    - Demand Report                (expected vs received per term)
    - Demand Summary               (grade-level rollup)
    - Fee Details Report           (per-student all components breakdown)

  Ledger Reports:
    - Ledger-wise Student Report   (one component, all students)
    - Ledger-wise Balance Report   (outstanding per component)
    - Ledger Summary All Years     (multi-year component trends)

  Books Reports:
    - Cash Book                    (all cash transactions, opening/closing)
    - Bank Report                  (NEFT/RTGS/cheque transactions)
    - UPI Transactions             (UPI gateway detail)
    - Account Day Book             (all voucher types by date)

  Financial Statements:
    - Income & Expenditure         (fee income vs expense vouchers)
    - Balance Sheet (simplified)   (receivables, cash, liabilities)

  Accounts Reports:
    - Concession / Discount Report
    - Refund Report
    - Fine / Late Fee Report

  Expense Reports:
    - Expense Voucher Report

All reports follow the same contract:
  - Receive a typed filter dict (from Pydantic schema)
  - Return a dict with {summary: {...}, rows: [...]}
  - The router wraps this in PaginatedResponse or StreamingResponse for Excel

Implementation:
  All queries live in ReportRepository (read-only, no BaseRepository inheritance).
  This service is a thin orchestrator — it calls the repo, applies any
  post-processing (totals, grouping), and shapes the response.
  No SQL in this file.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from app.core.logging import get_logger
from app.modules.finance.repositories.report_repo import ReportRepository

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = get_logger(__name__)

_ZERO = Decimal("0.00")


class ReportService:
    """
    Thin orchestrator over ReportRepository.
    No SQL here — all queries are in report_repo.py.
    """

    def __init__(self, session: "AsyncSession") -> None:
        self.session = session
        self.repo = ReportRepository(session)

    # =========================================================================
    # Fee Collection Report
    # =========================================================================

    async def fee_collection_report(
        self,
        school_id: int,
        academic_year_id: int,
        *,
        date_from: date | None = None,
        date_to: date | None = None,
        payment_method: str | None = None,
        component_id: int | None = None,
        class_id: int | None = None,
        offset: int = 0,
        limit: int = 200,
    ) -> dict[str, Any]:
        """
        Payments collected in a period, with optional filters.
        Returns rows + summary totals.
        """
        rows = await self.repo.fee_collection_rows(
            school_id=school_id,
            academic_year_id=academic_year_id,
            date_from=date_from,
            date_to=date_to,
            payment_method=payment_method,
            component_id=component_id,
            class_id=class_id,
            offset=offset,
            limit=limit,
        )
        total_collected = sum(
            Decimal(str(r["amount"])) for r in rows
        )
        return {
            "summary": {
                "total_collected": str(total_collected),
                "transaction_count": len(rows),
            },
            "rows": rows,
        }

    # =========================================================================
    # Outstanding Fees Report
    # =========================================================================

    async def outstanding_report(
        self,
        school_id: int,
        academic_year_id: int,
        *,
        fee_term_id: int | None = None,
        class_id: int | None = None,
        min_balance: Decimal | None = None,
        offset: int = 0,
        limit: int = 200,
    ) -> dict[str, Any]:
        """Invoices with balance_due > 0."""
        rows = await self.repo.outstanding_rows(
            school_id=school_id,
            academic_year_id=academic_year_id,
            fee_term_id=fee_term_id,
            class_id=class_id,
            min_balance=min_balance,
            offset=offset,
            limit=limit,
        )
        total_outstanding = sum(
            Decimal(str(r["balance_due"])) for r in rows
        )
        return {
            "summary": {
                "total_outstanding": str(total_outstanding),
                "student_count": len(rows),
            },
            "rows": rows,
        }

    # =========================================================================
    # Student Fee Summary
    # =========================================================================

    async def student_fee_summary(
        self,
        school_id: int,
        academic_year_id: int,
        student_id: int,
    ) -> dict[str, Any]:
        """
        Full-year fee summary for one student.
        All terms, all components, paid/outstanding breakdown.
        Uses the v_student_fee_summary view.
        """
        rows = await self.repo.student_fee_summary_rows(
            school_id=school_id,
            academic_year_id=academic_year_id,
            student_id=student_id,
        )
        total_billed = sum(Decimal(str(r.get("total_amount", 0))) for r in rows)
        total_paid = sum(Decimal(str(r.get("amount_paid", 0))) for r in rows)
        total_due = sum(Decimal(str(r.get("balance_due", 0))) for r in rows)
        return {
            "summary": {
                "total_billed": str(total_billed),
                "total_paid": str(total_paid),
                "total_outstanding": str(total_due),
            },
            "rows": rows,
        }

    # =========================================================================
    # Fee Receipt Book
    # =========================================================================

    async def fee_receipt_book(
        self,
        school_id: int,
        academic_year_id: int,
        *,
        date_from: date | None = None,
        date_to: date | None = None,
        receipt_from: str | None = None,
        receipt_to: str | None = None,
        payment_method: str | None = None,
        offset: int = 0,
        limit: int = 200,
    ) -> dict[str, Any]:
        """Sequential receipt log for cash payments."""
        rows = await self.repo.receipt_book_rows(
            school_id=school_id,
            academic_year_id=academic_year_id,
            date_from=date_from,
            date_to=date_to,
            receipt_from=receipt_from,
            receipt_to=receipt_to,
            payment_method=payment_method,
            offset=offset,
            limit=limit,
        )
        total_amount = sum(Decimal(str(r.get("amount", 0))) for r in rows)
        return {
            "summary": {
                "total_amount": str(total_amount),
                "receipt_count": len(rows),
            },
            "rows": rows,
        }

    # =========================================================================
    # Demand Report (Expected vs Received)
    # =========================================================================

    async def demand_report(
        self,
        school_id: int,
        academic_year_id: int,
        fee_term_id: int,
        *,
        class_id: int | None = None,
        component_id: int | None = None,
        offset: int = 0,
        limit: int = 200,
    ) -> dict[str, Any]:
        """
        Demand vs collection for a specific term.
        Shows every student: billed amount and what has been paid.
        """
        rows = await self.repo.demand_rows(
            school_id=school_id,
            academic_year_id=academic_year_id,
            fee_term_id=fee_term_id,
            class_id=class_id,
            component_id=component_id,
            offset=offset,
            limit=limit,
        )
        total_demand = sum(Decimal(str(r.get("total_amount", 0))) for r in rows)
        total_collected = sum(Decimal(str(r.get("amount_paid", 0))) for r in rows)
        total_pending = total_demand - total_collected
        return {
            "summary": {
                "total_demand": str(total_demand),
                "total_collected": str(total_collected),
                "total_pending": str(total_pending),
                "collection_pct": (
                    str(
                        (total_collected / total_demand * 100).quantize(
                            Decimal("0.1")
                        )
                    )
                    if total_demand > _ZERO
                    else "0.0"
                ),
            },
            "rows": rows,
        }

    # =========================================================================
    # Demand Summary (Grade-level rollup)
    # =========================================================================

    async def demand_summary(
        self,
        school_id: int,
        academic_year_id: int,
        *,
        fee_term_id: int | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> dict[str, Any]:
        """Grade-level demand vs collection summary."""
        rows = await self.repo.demand_summary_rows(
            school_id=school_id,
            academic_year_id=academic_year_id,
            fee_term_id=fee_term_id,
            offset=offset,
            limit=limit,
        )
        return {"summary": {}, "rows": rows}

    # =========================================================================
    # Concession / Discount Report
    # =========================================================================

    async def concession_report(
        self,
        school_id: int,
        academic_year_id: int,
        *,
        student_id: int | None = None,
        discount_type: str | None = None,
        component_id: int | None = None,
        approved_by: str | None = None,
        offset: int = 0,
        limit: int = 200,
    ) -> dict[str, Any]:
        """All discounts/concessions given in a year."""
        rows = await self.repo.concession_rows(
            school_id=school_id,
            academic_year_id=academic_year_id,
            student_id=student_id,
            discount_type=discount_type,
            component_id=component_id,
            approved_by=approved_by,
            offset=offset,
            limit=limit,
        )
        total_concession = sum(Decimal(str(r.get("amount_applied", 0))) for r in rows)
        return {
            "summary": {"total_concession": str(total_concession)},
            "rows": rows,
        }

    # =========================================================================
    # Refund Report
    # =========================================================================

    async def refund_report(
        self,
        school_id: int,
        academic_year_id: int,
        *,
        date_from: date | None = None,
        date_to: date | None = None,
        status: str | None = None,
        payment_method: str | None = None,
        offset: int = 0,
        limit: int = 200,
    ) -> dict[str, Any]:
        rows = await self.repo.refund_rows(
            school_id=school_id,
            academic_year_id=academic_year_id,
            date_from=date_from,
            date_to=date_to,
            status=status,
            payment_method=payment_method,
            offset=offset,
            limit=limit,
        )
        total_refunded = sum(Decimal(str(r.get("amount", 0))) for r in rows)
        return {
            "summary": {"total_refunded": str(total_refunded)},
            "rows": rows,
        }

    # =========================================================================
    # Ledger-wise Student Report
    # =========================================================================

    async def ledger_student_report(
        self,
        school_id: int,
        academic_year_id: int,
        component_id: int,
        *,
        student_id: int | None = None,
        fee_term_id: int | None = None,
        offset: int = 0,
        limit: int = 200,
    ) -> dict[str, Any]:
        """One component/ledger, all students — collected and outstanding."""
        rows = await self.repo.ledger_student_rows(
            school_id=school_id,
            academic_year_id=academic_year_id,
            component_id=component_id,
            student_id=student_id,
            fee_term_id=fee_term_id,
            offset=offset,
            limit=limit,
        )
        return {"summary": {}, "rows": rows}

    # =========================================================================
    # Ledger-wise Balance Report
    # =========================================================================

    async def ledger_balance_report(
        self,
        school_id: int,
        academic_year_id: int,
        component_id: int,
        *,
        class_id: int | None = None,
        offset: int = 0,
        limit: int = 200,
    ) -> dict[str, Any]:
        """Students with outstanding balance for a specific component/ledger."""
        rows = await self.repo.ledger_balance_rows(
            school_id=school_id,
            academic_year_id=academic_year_id,
            component_id=component_id,
            class_id=class_id,
            offset=offset,
            limit=limit,
        )
        total_outstanding = sum(Decimal(str(r.get("balance_due", 0))) for r in rows)
        return {
            "summary": {"total_outstanding": str(total_outstanding)},
            "rows": rows,
        }

    # =========================================================================
    # Cash Book Report
    # =========================================================================

    async def cash_book_report(
        self,
        school_id: int,
        academic_year_id: int,
        *,
        date_from: date | None = None,
        date_to: date | None = None,
        offset: int = 0,
        limit: int = 500,
    ) -> dict[str, Any]:
        """
        Cash book: all cash_at_school receipts + cash expense vouchers.
        Opening balance computed from transactions before date_from.
        """
        rows, opening_balance = await self.repo.cash_book_rows(
            school_id=school_id,
            academic_year_id=academic_year_id,
            date_from=date_from,
            date_to=date_to,
            offset=offset,
            limit=limit,
        )

        total_receipts = sum(
            Decimal(str(r.get("credit", 0))) for r in rows
        )
        total_payments = sum(
            Decimal(str(r.get("debit", 0))) for r in rows
        )
        closing_balance = (
            Decimal(str(opening_balance))
            + total_receipts
            - total_payments
        )

        return {
            "summary": {
                "opening_balance": str(opening_balance),
                "total_receipts": str(total_receipts),
                "total_payments": str(total_payments),
                "closing_balance": str(closing_balance),
            },
            "rows": rows,
        }

    # =========================================================================
    # Bank Report
    # =========================================================================

    async def bank_report(
        self,
        school_id: int,
        academic_year_id: int,
        *,
        date_from: date | None = None,
        date_to: date | None = None,
        offset: int = 0,
        limit: int = 200,
    ) -> dict[str, Any]:
        """All NEFT/RTGS/cheque/DD/card transactions."""
        rows = await self.repo.bank_report_rows(
            school_id=school_id,
            academic_year_id=academic_year_id,
            date_from=date_from,
            date_to=date_to,
            offset=offset,
            limit=limit,
        )
        total = sum(Decimal(str(r.get("amount", 0))) for r in rows)
        return {
            "summary": {"total_bank_receipts": str(total)},
            "rows": rows,
        }

    # =========================================================================
    # UPI Transactions Report
    # =========================================================================

    async def upi_report(
        self,
        school_id: int,
        academic_year_id: int,
        *,
        date_from: date | None = None,
        date_to: date | None = None,
        offset: int = 0,
        limit: int = 200,
    ) -> dict[str, Any]:
        rows = await self.repo.upi_report_rows(
            school_id=school_id,
            academic_year_id=academic_year_id,
            date_from=date_from,
            date_to=date_to,
            offset=offset,
            limit=limit,
        )
        total = sum(Decimal(str(r.get("amount", 0))) for r in rows)
        return {
            "summary": {"total_upi_receipts": str(total)},
            "rows": rows,
        }

    # =========================================================================
    # Account Day Book
    # =========================================================================

    async def day_book_report(
        self,
        school_id: int,
        academic_year_id: int,
        *,
        date_from: date | None = None,
        date_to: date | None = None,
        voucher_type: str | None = None,
        offset: int = 0,
        limit: int = 500,
    ) -> dict[str, Any]:
        """All financial transactions in date order (receipts + payments + vouchers)."""
        rows = await self.repo.day_book_rows(
            school_id=school_id,
            academic_year_id=academic_year_id,
            date_from=date_from,
            date_to=date_to,
            voucher_type=voucher_type,
            offset=offset,
            limit=limit,
        )
        total_credit = sum(Decimal(str(r.get("credit_amount", 0))) for r in rows)
        total_debit = sum(Decimal(str(r.get("debit_amount", 0))) for r in rows)
        return {
            "summary": {
                "total_credit": str(total_credit),
                "total_debit": str(total_debit),
            },
            "rows": rows,
        }

    # =========================================================================
    # Income & Expenditure Statement
    # =========================================================================

    async def income_expenditure_report(
        self,
        school_id: int,
        academic_year_id: int,
        *,
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> dict[str, Any]:
        """
        Income (fee collections) vs Expenditure (expense vouchers).
        Returns component-wise income + category-wise expense breakdown.
        """
        income_rows = await self.repo.income_by_component(
            school_id=school_id,
            academic_year_id=academic_year_id,
            date_from=date_from,
            date_to=date_to,
        )
        expense_rows = await self.repo.expense_by_category(
            school_id=school_id,
            academic_year_id=academic_year_id,
            date_from=date_from,
            date_to=date_to,
        )

        total_income = sum(
            Decimal(str(r.get("total_collected", 0))) for r in income_rows
        )
        total_expense = sum(
            Decimal(str(r.get("total_amount", 0))) for r in expense_rows
        )
        surplus_deficit = total_income - total_expense

        return {
            "summary": {
                "total_income": str(total_income),
                "total_expenditure": str(total_expense),
                "surplus_deficit": str(surplus_deficit),
            },
            "income_rows": income_rows,
            "expense_rows": expense_rows,
        }

    # =========================================================================
    # Expense Voucher Report
    # =========================================================================

    async def expense_voucher_report(
        self,
        school_id: int,
        academic_year_id: int,
        *,
        date_from: date | None = None,
        date_to: date | None = None,
        category_id: int | None = None,
        payment_method: str | None = None,
        status: str | None = None,
        offset: int = 0,
        limit: int = 200,
    ) -> dict[str, Any]:
        rows = await self.repo.expense_voucher_rows(
            school_id=school_id,
            academic_year_id=academic_year_id,
            date_from=date_from,
            date_to=date_to,
            category_id=category_id,
            payment_method=payment_method,
            status=status,
            offset=offset,
            limit=limit,
        )
        total_amount = sum(Decimal(str(r.get("amount", 0))) for r in rows)
        return {
            "summary": {"total_expense": str(total_amount)},
            "rows": rows,
        }

    # =========================================================================
    # Fine / Late Fee Report
    # =========================================================================

    async def late_fee_report(
        self,
        school_id: int,
        academic_year_id: int,
        *,
        date_from: date | None = None,
        date_to: date | None = None,
        class_id: int | None = None,
        status: str | None = None,
        offset: int = 0,
        limit: int = 200,
    ) -> dict[str, Any]:
        rows = await self.repo.late_fee_rows(
            school_id=school_id,
            academic_year_id=academic_year_id,
            date_from=date_from,
            date_to=date_to,
            class_id=class_id,
            status=status,
            offset=offset,
            limit=limit,
        )
        total_applied = sum(
            Decimal(str(r.get("late_fee_amount", 0)))
            for r in rows
            if r.get("status") == "applied"
        )
        return {
            "summary": {"total_late_fee_applied": str(total_applied)},
            "rows": rows,
        }

    # =========================================================================
    # Fee Details Report (per-student all components)
    # =========================================================================

    async def fee_details_report(
        self,
        school_id: int,
        academic_year_id: int,
        student_id: int,
    ) -> dict[str, Any]:
        """
        Full breakdown: all terms × all components × paid/outstanding.
        Uses the v_invoice_component_breakdown view.
        """
        rows = await self.repo.fee_details_rows(
            school_id=school_id,
            academic_year_id=academic_year_id,
            student_id=student_id,
        )
        return {"summary": {}, "rows": rows}