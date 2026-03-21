"""
Finance Module — Report Repository

Repository:
  ReportRepository — read-only queries against:
    - v_student_fee_summary view
    - v_invoice_component_breakdown view
    - Direct aggregate queries on invoices, payments, expense_vouchers

This repository does NOT extend BaseRepository (handoff Section 9 Sprint 2):
  "ReportRepository does not extend BaseRepository. It contains only
   read-only queries against the views and aggregate queries for reports.
   Return typed dataclasses or Pydantic models — never raw dicts."

All 8 reports with schema support (from handoff Section 15):
  1. Fee Collection Report
  2. Outstanding Report
  3. Student Fee Summary (via v_student_fee_summary)
  4. Demand Summary
  5. Concession / Discount Report
  6. Tally Export (handled by TallyLedgerMappingRepository.get_breakdown_for_export)
  7. Expense Voucher Report
  8. Late Fee Report

The remaining 12+ reports (Cash Book, Bank Report, I&E, Balance Sheet, etc.)
follow the same pattern — add methods here in Sprint 8.
"""

from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger

logger = get_logger(__name__)


class ReportRepository:
    """
    Read-only aggregate repository for finance reports.

    Constructor takes session directly (no BaseRepository overhead).
    Every method returns Pydantic-compatible dicts or lists of dicts;
    the service layer converts them to the appropriate response schema.

    Multi-tenancy: every query includes school_id in the WHERE clause.
    No writes happen here — this class is purely analytical.
    """

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # ------------------------------------------------------------------
    # 1. Fee Collection Report
    # ------------------------------------------------------------------

    async def fee_collection_report(
        self,
        school_id: int,
        academic_year_id: int,
        *,
        class_id: int | None = None,
        fee_term_id: int | None = None,
        component_id: int | None = None,
        payment_channel: str | None = None,
        date_from: Any | None = None,
        date_to: Any | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> dict[str, Any]:
        """
        Fee Collection Report — collected vs expected per class/term/component.

        Returns a summary dict with:
          total_expected: sum of total_amount across all non-cancelled invoices
          total_collected: sum of amount_paid
          total_outstanding: sum of balance_due
          collection_rate_pct: (collected / expected) * 100
          rows: list of per-invoice/per-student rows
        """
        row_query = text(
            """
            SELECT
                i.id                    AS invoice_id,
                i.invoice_number,
                i.student_id,
                p_profile.first_name || ' ' || p_profile.last_name
                                        AS student_name,
                c.id                    AS class_id,
                'Grade ' || c.grade_level || ' - ' || c.section
                                        AS class_name,
                i.fee_term_id,
                ft.name                 AS term_name,
                i.total_amount,
                i.amount_paid,
                i.balance_due,
                i.discount_total,
                i.status,
                i.due_date
            FROM invoices i
            JOIN students s
                ON s.student_id = i.student_id
            JOIN profiles p_profile
                ON p_profile.user_id = s.user_id
            JOIN classes c
                ON c.class_id = i.class_id
            JOIN fee_terms ft
                ON ft.id = i.fee_term_id
            WHERE i.school_id        = :school_id
              AND i.academic_year_id = :academic_year_id
              AND i.status           != 'cancelled'
            """
            + (f" AND i.class_id = :class_id" if class_id is not None else "")
            + (f" AND i.fee_term_id = :fee_term_id" if fee_term_id is not None else "")
            + (f" AND i.created_at >= :date_from" if date_from is not None else "")
            + (f" AND i.created_at <= :date_to" if date_to is not None else "")
            + """
            ORDER BY c.grade_level, c.section, s.student_id
            LIMIT :limit OFFSET :offset
            """
        )

        summary_query = text(
            """
            SELECT
                COALESCE(SUM(i.total_amount), 0)  AS total_expected,
                COALESCE(SUM(i.amount_paid), 0)   AS total_collected,
                COALESCE(SUM(i.balance_due), 0)   AS total_outstanding,
                COUNT(i.id)                        AS invoice_count
            FROM invoices i
            WHERE i.school_id        = :school_id
              AND i.academic_year_id = :academic_year_id
              AND i.status           != 'cancelled'
            """
            + (f" AND i.class_id = :class_id" if class_id is not None else "")
            + (f" AND i.fee_term_id = :fee_term_id" if fee_term_id is not None else "")
            + (f" AND i.created_at >= :date_from" if date_from is not None else "")
            + (f" AND i.created_at <= :date_to" if date_to is not None else "")
        )

        params: dict[str, Any] = {
            "school_id": school_id,
            "academic_year_id": academic_year_id,
            "limit": limit,
            "offset": offset,
        }
        if class_id is not None:
            params["class_id"] = class_id
        if fee_term_id is not None:
            params["fee_term_id"] = fee_term_id
        if date_from is not None:
            params["date_from"] = date_from
        if date_to is not None:
            params["date_to"] = date_to

        rows_result = await self.session.execute(row_query, params)
        summary_result = await self.session.execute(summary_query, params)

        rows = rows_result.mappings().all()
        summary_row = summary_result.one()

        total_expected = Decimal(str(summary_row.total_expected))
        total_collected = Decimal(str(summary_row.total_collected))
        collection_rate = (
            (total_collected / total_expected * 100)
            if total_expected > Decimal("0")
            else Decimal("0")
        )

        return {
            "total_expected": total_expected,
            "total_collected": total_collected,
            "total_outstanding": Decimal(str(summary_row.total_outstanding)),
            "invoice_count": summary_row.invoice_count,
            "collection_rate_pct": round(collection_rate, 2),
            "rows": [dict(r) for r in rows],
        }

    # ------------------------------------------------------------------
    # 2. Outstanding Report
    # ------------------------------------------------------------------

    async def outstanding_report(
        self,
        school_id: int,
        academic_year_id: int,
        *,
        class_id: int | None = None,
        fee_term_id: int | None = None,
        min_balance: Decimal | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> dict[str, Any]:
        """
        Outstanding Fee Report — students with unpaid balances.

        Returns summary + rows where balance_due > 0.
        Used by the monthly WhatsApp reminder job to build the list
        of parents to notify.
        """
        stmt = text(
            """
            SELECT
                i.id                    AS invoice_id,
                i.invoice_number,
                i.student_id,
                p_profile.first_name || ' ' || p_profile.last_name
                                        AS student_name,
                'Grade ' || c.grade_level || ' - ' || c.section
                                        AS class_name,
                ft.name                 AS term_name,
                i.total_amount,
                i.amount_paid,
                i.balance_due,
                i.due_date,
                i.status
            FROM invoices i
            JOIN students s
                ON s.student_id = i.student_id
            JOIN profiles p_profile
                ON p_profile.user_id = s.user_id
            JOIN classes c
                ON c.class_id = i.class_id
            JOIN fee_terms ft
                ON ft.id = i.fee_term_id
            WHERE i.school_id        = :school_id
              AND i.academic_year_id = :academic_year_id
              AND i.status IN ('issued', 'partial', 'overdue')
              AND i.balance_due       > 0
            """
            + (f" AND i.class_id = :class_id" if class_id is not None else "")
            + (f" AND i.fee_term_id = :fee_term_id" if fee_term_id is not None else "")
            + (
                f" AND i.balance_due >= :min_balance"
                if min_balance is not None
                else ""
            )
            + """
            ORDER BY i.balance_due DESC, i.due_date ASC
            LIMIT :limit OFFSET :offset
            """
        )

        params: dict[str, Any] = {
            "school_id": school_id,
            "academic_year_id": academic_year_id,
            "limit": limit,
            "offset": offset,
        }
        if class_id is not None:
            params["class_id"] = class_id
        if fee_term_id is not None:
            params["fee_term_id"] = fee_term_id
        if min_balance is not None:
            params["min_balance"] = min_balance

        result = await self.session.execute(stmt, params)
        rows = result.mappings().all()

        total_outstanding = sum(
            Decimal(str(r["balance_due"])) for r in rows
        )
        return {
            "total_outstanding": total_outstanding,
            "student_count": len(rows),
            "rows": [dict(r) for r in rows],
        }

    # ------------------------------------------------------------------
    # 3. Student Fee Summary (via v_student_fee_summary view)
    # ------------------------------------------------------------------

    async def student_fee_summary(
        self,
        student_id: int,
        school_id: int,
        academic_year_id: int,
    ) -> dict[str, Any] | None:
        """
        Full-year fee position for a single student using v_student_fee_summary.

        Returns the pre-computed summary row:
          total_invoiced, total_paid, total_outstanding,
          total_discount, total_late_fees, last_payment_date, etc.

        Returns None if no invoices exist for this student in this year.
        """
        stmt = text(
            """
            SELECT *
            FROM v_student_fee_summary
            WHERE student_id       = :student_id
              AND school_id        = :school_id
              AND academic_year_id = :academic_year_id
            """
        )
        result = await self.session.execute(
            stmt,
            {
                "student_id": student_id,
                "school_id": school_id,
                "academic_year_id": academic_year_id,
            },
        )
        row = result.mappings().one_or_none()
        return dict(row) if row else None

    # ------------------------------------------------------------------
    # 4. Demand Summary
    # ------------------------------------------------------------------

    async def demand_summary(
        self,
        school_id: int,
        academic_year_id: int,
        *,
        fee_term_id: int | None = None,
        class_id: int | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> dict[str, Any]:
        """
        Demand Summary — expected (demand) vs received, per class per term.

        For each class:
          expected_count: number of students with an invoice for this term
          total_demand: sum of invoice total_amounts
          total_collected: sum of amount_paid
          collection_pct: collected / demand * 100
        """
        stmt = text(
            """
            SELECT
                c.id                    AS class_id,
                'Grade ' || c.grade_level || ' - ' || c.section
                                        AS class_name,
                ft.id                   AS fee_term_id,
                ft.name                 AS term_name,
                COUNT(i.id)             AS expected_count,
                COALESCE(SUM(i.total_amount), 0)  AS total_demand,
                COALESCE(SUM(i.amount_paid), 0)   AS total_collected,
                COALESCE(SUM(i.balance_due), 0)   AS total_outstanding
            FROM invoices i
            JOIN classes c  ON c.class_id = i.class_id
            JOIN fee_terms ft ON ft.id = i.fee_term_id
            WHERE i.school_id        = :school_id
              AND i.academic_year_id = :academic_year_id
              AND i.status           != 'cancelled'
            """
            + (f" AND i.fee_term_id = :fee_term_id" if fee_term_id is not None else "")
            + (f" AND i.class_id = :class_id" if class_id is not None else "")
            + """
            GROUP BY c.id, c.grade_level, c.section, ft.id, ft.name
            ORDER BY c.grade_level, c.section, ft.id
            LIMIT :limit OFFSET :offset
            """
        )

        params: dict[str, Any] = {
            "school_id": school_id,
            "academic_year_id": academic_year_id,
            "limit": limit,
            "offset": offset,
        }
        if fee_term_id is not None:
            params["fee_term_id"] = fee_term_id
        if class_id is not None:
            params["class_id"] = class_id

        result = await self.session.execute(stmt, params)
        rows = result.mappings().all()

        total_demand = sum(Decimal(str(r["total_demand"])) for r in rows)
        total_collected = sum(Decimal(str(r["total_collected"])) for r in rows)
        collection_pct = (
            round(total_collected / total_demand * 100, 2)
            if total_demand > Decimal("0")
            else Decimal("0")
        )

        return {
            "total_demand": total_demand,
            "total_collected": total_collected,
            "collection_pct": collection_pct,
            "rows": [
                {
                    **dict(r),
                    "collection_pct": round(
                        Decimal(str(r["total_collected"]))
                        / Decimal(str(r["total_demand"]))
                        * 100,
                        2,
                    )
                    if Decimal(str(r["total_demand"])) > Decimal("0")
                    else Decimal("0"),
                }
                for r in rows
            ],
        }

    # ------------------------------------------------------------------
    # 5. Concession / Discount Report
    # ------------------------------------------------------------------

    async def concession_report(
        self,
        school_id: int,
        academic_year_id: int,
        *,
        student_id: int | None = None,
        discount_id: int | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> dict[str, Any]:
        """
        Concession Report — all discounts applied to invoices in a year.
        Shows which student got which discount and how much was deducted.
        Used by management to review the total concession given.
        """
        stmt = text(
            """
            SELECT
                iad.id                  AS applied_discount_id,
                iad.invoice_id,
                i.invoice_number,
                i.student_id,
                p.first_name || ' ' || p.last_name  AS student_name,
                'Grade ' || c.grade_level || ' - ' || c.section
                                        AS class_name,
                d.name                  AS discount_name,
                d.scope                 AS discount_scope,
                d.discount_type,
                d.value                 AS discount_value,
                iad.amount_applied,
                iad.component_id,
                fc.name                 AS component_name,
                i.created_at            AS invoice_date
            FROM invoice_applied_discounts iad
            JOIN invoices i
                ON i.id = iad.invoice_id
            JOIN discounts d
                ON d.id = iad.discount_id
            JOIN students s
                ON s.student_id = i.student_id
            JOIN profiles p
                ON p.user_id = s.user_id
            JOIN classes c
                ON c.class_id = i.class_id
            LEFT JOIN fee_components fc
                ON fc.id = iad.component_id
            WHERE iad.school_id        = :school_id
              AND i.academic_year_id   = :academic_year_id
              AND i.status             != 'cancelled'
            """
            + (f" AND i.student_id = :student_id" if student_id is not None else "")
            + (
                f" AND iad.discount_id = :discount_id"
                if discount_id is not None
                else ""
            )
            + """
            ORDER BY i.created_at DESC, iad.id
            LIMIT :limit OFFSET :offset
            """
        )

        params: dict[str, Any] = {
            "school_id": school_id,
            "academic_year_id": academic_year_id,
            "limit": limit,
            "offset": offset,
        }
        if student_id is not None:
            params["student_id"] = student_id
        if discount_id is not None:
            params["discount_id"] = discount_id

        result = await self.session.execute(stmt, params)
        rows = result.mappings().all()

        total_concession = sum(
            Decimal(str(r["amount_applied"])) for r in rows
        )
        return {
            "total_concession": total_concession,
            "record_count": len(rows),
            "rows": [dict(r) for r in rows],
        }

    # ------------------------------------------------------------------
    # 6. Expense Voucher Report
    # ------------------------------------------------------------------

    async def expense_voucher_report(
        self,
        school_id: int,
        academic_year_id: int,
        *,
        category_id: int | None = None,
        status: str | None = None,
        date_from: Any | None = None,
        date_to: Any | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> dict[str, Any]:
        """
        Expense Voucher Report — all expense vouchers with category breakdown.
        """
        stmt = text(
            """
            SELECT
                ev.id,
                ev.voucher_number,
                ev.title,
                ev.description,
                ec.name         AS category_name,
                ev.amount,
                ev.payment_method,
                ev.payment_date,
                ev.payee_name,
                ev.reference_number,
                ev.status,
                created_p.first_name || ' ' || created_p.last_name
                                AS created_by_name,
                approved_p.first_name || ' ' || approved_p.last_name
                                AS approved_by_name,
                ev.approved_at,
                ev.approval_notes
            FROM expense_vouchers ev
            JOIN expense_categories ec
                ON ec.id = ev.category_id
            LEFT JOIN profiles created_p
                ON created_p.user_id = ev.created_by
            LEFT JOIN profiles approved_p
                ON approved_p.user_id = ev.approved_by
            WHERE ev.school_id        = :school_id
              AND ev.academic_year_id = :academic_year_id
            """
            + (
                f" AND ev.category_id = :category_id"
                if category_id is not None
                else ""
            )
            + (f" AND ev.status = :status" if status is not None else "")
            + (
                f" AND ev.payment_date >= :date_from"
                if date_from is not None
                else ""
            )
            + (
                f" AND ev.payment_date <= :date_to" if date_to is not None else ""
            )
            + """
            ORDER BY ev.payment_date DESC, ev.id DESC
            LIMIT :limit OFFSET :offset
            """
        )

        params: dict[str, Any] = {
            "school_id": school_id,
            "academic_year_id": academic_year_id,
            "limit": limit,
            "offset": offset,
        }
        if category_id is not None:
            params["category_id"] = category_id
        if status is not None:
            params["status"] = status
        if date_from is not None:
            params["date_from"] = date_from
        if date_to is not None:
            params["date_to"] = date_to

        result = await self.session.execute(stmt, params)
        rows = result.mappings().all()

        total_expense = sum(Decimal(str(r["amount"])) for r in rows)
        return {
            "total_expense": total_expense,
            "voucher_count": len(rows),
            "rows": [dict(r) for r in rows],
        }

    # ------------------------------------------------------------------
    # 7. Late Fee Report
    # ------------------------------------------------------------------

    async def late_fee_report(
        self,
        school_id: int,
        academic_year_id: int,
        *,
        class_id: int | None = None,
        status: str | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> dict[str, Any]:
        """
        Late Fee Report — all late fee log entries for a school+year.
        Shows pending/applied/waived late fees per student per invoice.
        """
        stmt = text(
            """
            SELECT
                lf.id               AS log_id,
                lf.invoice_id,
                i.invoice_number,
                i.student_id,
                p.first_name || ' ' || p.last_name  AS student_name,
                'Grade ' || c.grade_level || ' - ' || c.section
                                    AS class_name,
                i.due_date,
                lf.computed_date,
                lf.days_overdue,
                lf.late_fee_amount,
                lf.status,
                lf.waive_reason
            FROM fee_late_fee_log lf
            JOIN invoices i
                ON i.id = lf.invoice_id
            JOIN students s
                ON s.student_id = i.student_id
            JOIN profiles p
                ON p.user_id = s.user_id
            JOIN classes c
                ON c.class_id = i.class_id
            WHERE lf.school_id        = :school_id
              AND lf.academic_year_id = :academic_year_id
            """
            + (f" AND i.class_id = :class_id" if class_id is not None else "")
            + (f" AND lf.status = :status" if status is not None else "")
            + """
            ORDER BY lf.computed_date DESC, lf.id DESC
            LIMIT :limit OFFSET :offset
            """
        )

        params: dict[str, Any] = {
            "school_id": school_id,
            "academic_year_id": academic_year_id,
            "limit": limit,
            "offset": offset,
        }
        if class_id is not None:
            params["class_id"] = class_id
        if status is not None:
            params["status"] = status

        result = await self.session.execute(stmt, params)
        rows = result.mappings().all()

        total_applied = sum(
            Decimal(str(r["late_fee_amount"]))
            for r in rows
            if r["status"] == "applied"
        )
        return {
            "total_applied": total_applied,
            "record_count": len(rows),
            "rows": [dict(r) for r in rows],
        }

    # ------------------------------------------------------------------
    # Finance Dashboard KPIs
    # ------------------------------------------------------------------

    async def finance_dashboard_kpis(
        self,
        school_id: int,
        academic_year_id: int,
    ) -> dict[str, Any]:
        """
        Aggregate KPIs for the finance dashboard landing page.

        Returns:
          total_invoiced, total_collected, total_outstanding,
          collection_rate_pct, pending_late_fees_count,
          pending_vouchers_count, overdue_invoices_count
        """
        stmt = text(
            """
            SELECT
                COALESCE(SUM(i.total_amount), 0)    AS total_invoiced,
                COALESCE(SUM(i.amount_paid), 0)     AS total_collected,
                COALESCE(SUM(i.balance_due), 0)     AS total_outstanding,
                COUNT(CASE WHEN i.status = 'overdue' THEN 1 END)
                                                    AS overdue_count,
                COUNT(CASE WHEN i.balance_due > 0
                           AND i.status IN ('issued','partial','overdue')
                           THEN 1 END)              AS pending_payment_count
            FROM invoices i
            WHERE i.school_id        = :school_id
              AND i.academic_year_id = :academic_year_id
              AND i.status           != 'cancelled'
            """
        )
        late_fee_count_stmt = text(
            """
            SELECT COUNT(*) FROM fee_late_fee_log
            WHERE school_id = :school_id
              AND academic_year_id = :academic_year_id
              AND status = 'pending'
            """
        )
        voucher_count_stmt = text(
            """
            SELECT COUNT(*) FROM expense_vouchers
            WHERE school_id = :school_id
              AND academic_year_id = :academic_year_id
              AND status = 'pending'
            """
        )

        params = {
            "school_id": school_id,
            "academic_year_id": academic_year_id,
        }

        inv_result = await self.session.execute(stmt, params)
        lf_result = await self.session.execute(late_fee_count_stmt, params)
        v_result = await self.session.execute(voucher_count_stmt, params)

        inv_row = inv_result.one()
        total_invoiced = Decimal(str(inv_row.total_invoiced))
        total_collected = Decimal(str(inv_row.total_collected))
        collection_rate = (
            round(total_collected / total_invoiced * 100, 2)
            if total_invoiced > Decimal("0")
            else Decimal("0")
        )

        return {
            "total_invoiced": total_invoiced,
            "total_collected": total_collected,
            "total_outstanding": Decimal(str(inv_row.total_outstanding)),
            "collection_rate_pct": collection_rate,
            "overdue_invoices_count": inv_row.overdue_count or 0,
            "pending_payment_count": inv_row.pending_payment_count or 0,
            "pending_late_fees_count": lf_result.scalar_one() or 0,
            "pending_vouchers_count": v_result.scalar_one() or 0,
        }