"""
Finance Module — Late Fee Repository

Repository:
  FeeLateFeeLogRepository — fee_late_fee_log

Late fee logs are created by the nightly APScheduler job
(compute_late_fees_nightly) and manually applied by accountants.

Key design rules (handoff Section 9 Sprint 6, Section 13-14):

  1. The nightly cron NEVER auto-applies late fees to invoices.
     It creates FeeLateFeeLog rows with status='pending'.
     The accountant reviews and applies them via the UI.

  2. Idempotency: the nightly job checks if a log already exists
     for today before creating a new one — prevents duplicate entries
     if the scheduler fires twice.

  3. Late fee computation logic lives in LateFeeService, not here.
     This repository only reads and writes log rows.

  4. This table does NOT use TimestampMixin — it has created_at only.
"""

from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import and_, func, select

from app.core.logging import get_logger
from app.db.base_repository import BaseRepository
from app.modules.finance.models import FeeLateFeeLog

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = get_logger(__name__)


class FeeLateFeeLogRepository(BaseRepository[FeeLateFeeLog]):
    """
    Data-access layer for :class:`FeeLateFeeLog`.

    Records the computed late fee for each overdue invoice.
    Status lifecycle:
      pending   → created by nightly cron, awaiting accountant review
      applied   → accountant clicked 'Apply' — invoice.total_amount updated
      waived    → accountant clicked 'Waive' — logged but not charged
    """

    model = FeeLateFeeLog
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "created_at"
    default_order_desc = True

    async def get_log(
        self,
        log_id: int,
        school_id: int,
    ) -> FeeLateFeeLog | None:
        """Get a late fee log entry by ID within a school."""
        return await self.get(log_id, school_id=school_id)

    async def get_pending_for_invoice(
        self,
        invoice_id: int,
        school_id: int,
    ) -> list[FeeLateFeeLog]:
        """
        Return all pending (unapplied) late fee log entries for an invoice.
        Used by the accountant's manual late fee application screen.
        """
        stmt = (
            self._base_query()
            .where(
                FeeLateFeeLog.invoice_id == invoice_id,
                FeeLateFeeLog.school_id == school_id,
                FeeLateFeeLog.status == "pending",
            )
            .order_by(FeeLateFeeLog.created_at.asc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def exists_log_for_today(
        self,
        invoice_id: int,
        school_id: int,
        today: Any,  # datetime.date
    ) -> bool:
        """
        Check if a late fee log already exists for this invoice on today's date.

        Used by the nightly cron job to ensure idempotency — if the scheduler
        fires twice in one day, the second run must not create duplicate log rows.

        Args:
            today: datetime.date of the current run (injected by the service
                so the cron job can be tested with a fixed date).
        """
        stmt = (
            select(func.count())
            .select_from(FeeLateFeeLog)
            .where(
                FeeLateFeeLog.invoice_id == invoice_id,
                FeeLateFeeLog.school_id == school_id,
                FeeLateFeeLog.computation_date == today,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one() > 0

    async def get_overdue_invoices_for_nightly_job(
        self,
        school_id: int,
        academic_year_id: int,
        as_of_date: Any,  # datetime.date
    ) -> list[Any]:
        """
        Fetch all invoices that are past due, have balance_due > 0, and
        do NOT already have a pending or applied late fee log for today.

        This is the primary query for the nightly APScheduler job. It returns
        raw invoice rows (not ORM objects) for performance — the job only needs
        invoice_id, student_id, due_date, balance_due, and the school's policy.

        The join with fee_payment_policies resolves the late fee config inline
        so the service does not need to make a second DB round trip per invoice.

        Returns rows as named tuples: (invoice_id, student_id, due_date,
            balance_due, total_amount, late_fee_type, late_fee_value,
            late_fee_grace_days, late_fee_max_cap)
        """
        from sqlalchemy import text

        stmt = text(
            """
            SELECT
                i.id                       AS invoice_id,
                i.student_id,
                i.due_date,
                i.balance_due,
                i.total_amount,
                p.late_fee_type,
                p.late_fee_value,
                p.late_fee_grace_days,
                p.late_fee_max_cap
            FROM invoices i
            JOIN fee_payment_policies p
                ON p.school_id = i.school_id
                AND p.academic_year_id = i.academic_year_id
                AND p.is_active = TRUE
            WHERE i.school_id        = :school_id
              AND i.academic_year_id = :academic_year_id
              AND i.status IN ('issued', 'partial', 'overdue')
              AND i.balance_due       > 0
              AND i.due_date          < :as_of_date
              AND p.late_fee_type     != 'none'
              -- Exclude invoices that already have a log for today
              AND NOT EXISTS (
                  SELECT 1
                  FROM fee_late_fee_log lf
                  WHERE lf.invoice_id    = i.id
                    AND lf.school_id     = i.school_id
                    AND lf.computation_date = :as_of_date
              )
            ORDER BY i.student_id, i.due_date
            """
        )
        result = await self.session.execute(
            stmt,
            {
                "school_id": school_id,
                "academic_year_id": academic_year_id,
                "as_of_date": as_of_date,
            },
        )
        return result.mappings().all()

    async def list_by_student(
        self,
        student_id: int,
        school_id: int,
        *,
        academic_year_id: int | None = None,
        status: str | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> list[FeeLateFeeLog]:
        """
        List late fee log entries for a student.
        Used by the late fee report and parent app fine history.
        """
        from app.modules.finance.models import Invoice

        stmt = (
            select(FeeLateFeeLog)
            .join(Invoice, FeeLateFeeLog.invoice_id == Invoice.id)
            .where(
                Invoice.student_id == student_id,
                FeeLateFeeLog.school_id == school_id,
            )
            .order_by(FeeLateFeeLog.created_at.desc())
        )
        if academic_year_id is not None:
            stmt = stmt.where(Invoice.academic_year_id == academic_year_id)
        if status is not None:
            stmt = stmt.where(FeeLateFeeLog.status == status)

        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_pending_for_school(
        self,
        school_id: int,
        academic_year_id: int,
        *,
        class_id: int | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[FeeLateFeeLog]:
        """
        Return all pending late fee logs for a school+year.
        Displayed in the accountant's late fee management screen for bulk
        apply/waive actions.
        """
        from app.modules.finance.models import Invoice

        stmt = (
            select(FeeLateFeeLog)
            .join(Invoice, FeeLateFeeLog.invoice_id == Invoice.id)
            .where(
                FeeLateFeeLog.school_id == school_id,
                Invoice.academic_year_id == academic_year_id,
                FeeLateFeeLog.status == "pending",
            )
            .order_by(FeeLateFeeLog.created_at.desc())
        )
        if class_id is not None:
            stmt = stmt.where(Invoice.class_id == class_id)

        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create_log(
        self,
        school_id: int,
        data: dict[str, Any],
    ) -> FeeLateFeeLog:
        """
        Create a late fee log entry with status='pending'.
        Called by the nightly cron job for each overdue invoice.
        """
        payload = {**data, "school_id": school_id}
        if "computed_date" in payload and "computation_date" not in payload:
            payload["computation_date"] = payload.pop("computed_date")
        if "late_fee_amount" in payload and "computed_amount" not in payload:
            payload["computed_amount"] = payload.pop("late_fee_amount")
        payload.pop("student_id", None)
        payload.pop("academic_year_id", None)
        return await self.create(
            payload,
            resource_type="FeeLateFeeLog",
        )

    async def bulk_create_logs(
        self,
        school_id: int,
        logs: list[dict[str, Any]],
    ) -> list[FeeLateFeeLog]:
        """
        Create multiple late fee log entries in a single flush.
        Used by the nightly job to insert all computed logs at once
        instead of one-by-one.
        """
        for log in logs:
            log["school_id"] = school_id
            if "computed_date" in log and "computation_date" not in log:
                log["computation_date"] = log.pop("computed_date")
            if "late_fee_amount" in log and "computed_amount" not in log:
                log["computed_amount"] = log.pop("late_fee_amount")
            log.pop("student_id", None)
            log.pop("academic_year_id", None)
        return await self.bulk_create(logs, resource_type="FeeLateFeeLog")

    async def mark_applied(
        self,
        log_id: int,
        school_id: int,
        applied_by: str,
    ) -> FeeLateFeeLog | None:
        """
        Mark a late fee log as applied after the accountant applies it
        to the invoice (LateFeeService calls this after updating
        invoice.total_amount and invalidating the PDF cache).
        """
        instance = await self.get(log_id, school_id=school_id)
        if instance is None:
            return None
        instance.status = "applied"
        instance.applied_by = applied_by
        await self.session.flush()
        return instance

    async def mark_waived(
        self,
        log_id: int,
        school_id: int,
        waived_by: str,
        waive_reason: str,
    ) -> FeeLateFeeLog | None:
        """
        Mark a late fee log as waived.
        The fee is recorded (audit trail) but not charged to the invoice.
        """
        instance = await self.get(log_id, school_id=school_id)
        if instance is None:
            return None
        instance.status = "waived"
        instance.waived_by = waived_by
        instance.waiver_reason = waive_reason
        instance.waive_reason = waive_reason
        await self.session.flush()
        return instance

    async def sum_applied_late_fees(
        self,
        school_id: int,
        academic_year_id: int,
        *,
        class_id: int | None = None,
    ) -> Decimal:
        """
        Sum of all applied late fees for a school+year.
        Used by the late fee report summary.
        """
        from app.modules.finance.models import Invoice

        stmt = (
            select(func.coalesce(func.sum(FeeLateFeeLog.applied_amount), 0))
            .select_from(FeeLateFeeLog)
            .join(Invoice, FeeLateFeeLog.invoice_id == Invoice.id)
            .where(
                FeeLateFeeLog.school_id == school_id,
                Invoice.academic_year_id == academic_year_id,
                FeeLateFeeLog.status == "applied",
            )
        )
        if class_id is not None:
            stmt = stmt.where(Invoice.class_id == class_id)

        result = await self.session.execute(stmt)
        return Decimal(str(result.scalar_one()))

    async def count_pending(
        self,
        school_id: int,
        academic_year_id: int,
    ) -> int:
        """
        Count pending late fee entries awaiting accountant action.
        Used by dashboard KPI badge.
        """
        from app.modules.finance.models import Invoice

        stmt = (
            select(func.count())
            .select_from(FeeLateFeeLog)
            .join(Invoice, FeeLateFeeLog.invoice_id == Invoice.id)
            .where(
                FeeLateFeeLog.school_id == school_id,
                Invoice.academic_year_id == academic_year_id,
                FeeLateFeeLog.status == "pending",
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one()
