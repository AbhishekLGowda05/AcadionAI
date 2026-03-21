"""
Finance Module — Late Fee Service
=====================================
Business logic for late fee computation and application.

Two modes:
  1. Nightly APScheduler job (compute_late_fees_nightly):
     - Queries all overdue invoices that don't already have a log for today
     - Computes late_fee_amount per policy (flat_per_day or pct_per_month)
     - Inserts FeeLateFeeLog rows with status='pending'
     - Does NOT touch the invoice — accountant applies manually

  2. Accountant-initiated actions (apply_late_fee / waive_late_fee):
     - apply: Adds late_fee_amount to invoice.total_amount atomically
              Refreshes balance_due (computed column)
              Invalidates PDF cache
              Marks log status='applied'
     - waive: Marks log status='waived' — no invoice change

APScheduler registration (handoff Section 9 Sprint 6):
    @scheduler.scheduled_job(
        "cron",
        hour=LATE_FEE_CRON_HOUR,
        minute=LATE_FEE_CRON_MINUTE,
        id=LATE_FEE_CRON_JOB_ID,
    )
    async def nightly_late_fee_job():
        async with AsyncSessionFactory() as session:
            svc = LateFeeService(session)
            await svc.compute_late_fees_nightly(...)

Idempotency:
  The nightly job checks FeeLateFeeLogRepository.exists_log_for_today()
  before inserting. If the scheduler fires twice in one day (restart/retry),
  the second run produces zero new rows.

Late fee computation formula (handoff Section 3.5):
  flat_per_day:
    fee = policy.late_fee_value * days_overdue
    if policy.late_fee_max_cap: fee = min(fee, cap)
  pct_per_month:
    fee = (invoice.balance_due * policy.late_fee_value / 100) * (days_overdue / 30)
    if policy.late_fee_max_cap: fee = min(fee, cap)

All arithmetic uses Decimal. No float.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import TYPE_CHECKING, Any

from sqlalchemy import text as sa_text

from app.core.exceptions import ResourceNotFoundError
from app.core.logging import get_logger
from app.modules.finance.constants import (
    LATE_FEE_CRON_HOUR,
    LATE_FEE_CRON_MINUTE,
    LATE_FEE_CRON_JOB_ID,
)
from app.modules.finance.repositories import (
    FeeLateFeeLogRepository,
    InvoiceRepository,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = get_logger(__name__)

_ZERO = Decimal("0.00")
_HUNDRED = Decimal("100")
_THIRTY = Decimal("30")


class LateFeeService:
    """
    Computes and applies late fees.

    Constructor is called fresh for every APScheduler run with its
    own session. No shared state between runs.
    """

    def __init__(self, session: "AsyncSession") -> None:
        self.session = session
        self.late_fee_repo = FeeLateFeeLogRepository(session)
        self.invoice_repo = InvoiceRepository(session)

    # =========================================================================
    # Nightly Cron Job
    # =========================================================================

    async def compute_late_fees_nightly(
        self,
        school_id: int,
        academic_year_id: int,
        as_of_date: date | None = None,
    ) -> dict[str, int]:
        """
        Main entry point for the nightly APScheduler job.

        Called at 2:00 AM IST every night. Finds all overdue invoices
        and computes their late fee, inserting FeeLateFeeLog rows.

        Args:
            school_id: The school to process.
            academic_year_id: The active academic year.
            as_of_date: Date to use for computation (injected for testability).
                        Defaults to today.

        Returns:
            {"processed": N, "skipped_already_logged": M, "errors": K}
        """
        today = as_of_date or date.today()

        overdue_rows = await self.late_fee_repo.get_overdue_invoices_for_nightly_job(
            school_id=school_id,
            academic_year_id=academic_year_id,
            as_of_date=today,
        )

        processed = 0
        skipped = 0
        errors = 0

        for row in overdue_rows:
            try:
                late_fee = self._compute_late_fee(
                    balance_due=Decimal(str(row["balance_due"])),
                    due_date=row["due_date"],
                    as_of_date=today,
                    late_fee_type=row["late_fee_type"],
                    late_fee_value=Decimal(str(row["late_fee_value"])),
                    late_fee_grace_days=row["late_fee_grace_days"] or 0,
                    late_fee_max_cap=(
                        Decimal(str(row["late_fee_max_cap"]))
                        if row["late_fee_max_cap"]
                        else None
                    ),
                )

                if late_fee <= _ZERO:
                    # Still within grace period or no late fee applies
                    skipped += 1
                    continue

                await self.late_fee_repo.create_log(
                    school_id=school_id,
                    data={
                        "invoice_id": row["invoice_id"],
                        "student_id": row["student_id"],
                        "academic_year_id": academic_year_id,
                        "late_fee_amount": late_fee,
                        "computed_date": today,
                        "days_overdue": (today - row["due_date"]).days,
                        "status": "pending",
                    },
                )
                processed += 1

            except Exception as exc:
                logger.error(
                    "Late fee computation failed for invoice_id=%s: %s",
                    row["invoice_id"],
                    exc,
                )
                errors += 1

        await self.session.commit()

        logger.info(
            "Nightly late fee job complete: school=%s year=%s date=%s "
            "processed=%d skipped=%d errors=%d",
            school_id,
            academic_year_id,
            today,
            processed,
            skipped,
            errors,
        )
        return {"processed": processed, "skipped_already_logged": skipped, "errors": errors}

    # =========================================================================
    # Accountant Actions
    # =========================================================================

    async def apply_late_fee(
        self,
        log_id: int,
        school_id: int,
        applied_by: str,
    ) -> Any:
        """
        Apply a pending late fee to its invoice.

        Steps (must be atomic):
          1. Get log, assert status='pending'
          2. Get invoice, assert not terminal
          3. UPDATE invoices SET total_amount = total_amount + late_fee_amount
             (atomic — prevents race conditions)
          4. flush() + refresh(invoice, ["balance_due"])
          5. invoice.invalidate_pdf_cache()
          6. Mark log status='applied'
          7. commit()

        Raises:
            ResourceNotFoundError: Log or invoice not found.
            ValueError: Log is not in 'pending' status.
        """
        log = await self.late_fee_repo.get_log(log_id, school_id)
        if log is None:
            raise ResourceNotFoundError("FeeLateFeeLog", str(log_id))

        if log.status != "pending":
            raise ValueError(
                f"Late fee log {log_id} is '{log.status}' — "
                f"only 'pending' logs can be applied."
            )

        invoice = await self.invoice_repo.get_invoice(log.invoice_id, school_id)
        if invoice is None:
            raise ResourceNotFoundError("Invoice", str(log.invoice_id))

        if invoice.status in ("paid", "cancelled"):
            raise ValueError(
                f"Cannot apply late fee to invoice {log.invoice_id} "
                f"with status='{invoice.status}'."
            )

        late_fee_amount = Decimal(str(log.late_fee_amount))

        # Atomic increment of total_amount
        stmt = sa_text(
            """
            UPDATE invoices
            SET total_amount = total_amount + :amount,
                late_fee_applied = :amount,
                fine_amount      = COALESCE(fine_amount, 0) + :amount
            WHERE id        = :invoice_id
              AND school_id = :school_id
            """
        )
        await self.session.execute(
            stmt,
            {
                "amount": late_fee_amount,
                "invoice_id": invoice.id,
                "school_id": school_id,
            },
        )
        await self.session.flush()

        # Refresh computed column
        await self.session.refresh(invoice, ["balance_due"])

        # Invalidate PDF cache — financial state changed
        invoice.invalidate_pdf_cache()
        await self.session.flush()

        # Mark log as applied
        await self.late_fee_repo.mark_applied(
            log_id=log_id,
            school_id=school_id,
            applied_by=applied_by,
        )

        await self.session.commit()

        logger.info(
            "Applied late fee log_id=%s invoice_id=%s amount=%s school=%s by=%s",
            log_id,
            invoice.id,
            late_fee_amount,
            school_id,
            applied_by,
        )
        return log

    async def waive_late_fee(
        self,
        log_id: int,
        school_id: int,
        waived_by: str,
        reason: str,
    ) -> Any:
        """
        Waive a pending late fee — recorded for audit trail but not charged.
        Invoice total_amount is NOT changed.

        Raises:
            ResourceNotFoundError: Log not found.
            ValueError: Log is not 'pending'.
        """
        log = await self.late_fee_repo.get_log(log_id, school_id)
        if log is None:
            raise ResourceNotFoundError("FeeLateFeeLog", str(log_id))

        if log.status != "pending":
            raise ValueError(
                f"Late fee log {log_id} is '{log.status}' — "
                f"only 'pending' logs can be waived."
            )

        await self.late_fee_repo.mark_waived(
            log_id=log_id,
            school_id=school_id,
            waived_by=waived_by,
            waive_reason=reason,
        )
        await self.session.commit()

        logger.info(
            "Waived late fee log_id=%s school=%s by=%s reason='%s'",
            log_id, school_id, waived_by, reason,
        )
        return log

    # =========================================================================
    # Queries
    # =========================================================================

    async def get_log(self, log_id: int, school_id: int) -> Any:
        log = await self.late_fee_repo.get_log(log_id, school_id)
        if log is None:
            raise ResourceNotFoundError("FeeLateFeeLog", str(log_id))
        return log

    async def list_pending_for_school(
        self,
        school_id: int,
        academic_year_id: int,
        *,
        class_id: int | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> tuple[list[Any], int]:
        """List pending late fee logs for the accountant approval screen."""
        items = await self.late_fee_repo.list_pending_for_school(
            school_id=school_id,
            academic_year_id=academic_year_id,
            class_id=class_id,
            offset=offset,
            limit=limit,
        )
        total = await self.late_fee_repo.count_pending(school_id, academic_year_id)
        return items, total

    async def list_for_student(
        self,
        student_id: int,
        school_id: int,
        *,
        academic_year_id: int | None = None,
        status: str | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> list[Any]:
        return await self.late_fee_repo.list_by_student(
            student_id=student_id,
            school_id=school_id,
            academic_year_id=academic_year_id,
            status=status,
            offset=offset,
            limit=limit,
        )

    # =========================================================================
    # Private — computation formula
    # =========================================================================

    def _compute_late_fee(
        self,
        balance_due: Decimal,
        due_date: date,
        as_of_date: date,
        late_fee_type: str,
        late_fee_value: Decimal,
        late_fee_grace_days: int,
        late_fee_max_cap: Decimal | None,
    ) -> Decimal:
        """
        Compute the late fee amount for one invoice as of as_of_date.

        Matches exactly the formula from handoff Section 3.5:

          days_overdue = (as_of_date - due_date).days - grace_days
          if days_overdue <= 0: return 0

          flat_per_day:
            fee = late_fee_value * days_overdue

          pct_per_month:
            fee = (balance_due * late_fee_value / 100) * (days_overdue / 30)

          if max_cap: fee = min(fee, max_cap)

        Returns Decimal, always >= 0.
        """
        if late_fee_type == "none":
            return _ZERO

        days_total = (as_of_date - due_date).days
        days_overdue = days_total - late_fee_grace_days

        if days_overdue <= 0:
            return _ZERO

        if late_fee_type == "flat_per_day":
            fee = late_fee_value * Decimal(str(days_overdue))

        elif late_fee_type == "pct_per_month":
            # monthly_rate * (days_overdue / 30)
            fee = (
                balance_due
                * late_fee_value
                / _HUNDRED
                * (Decimal(str(days_overdue)) / _THIRTY)
            ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        else:
            logger.warning("Unknown late_fee_type='%s' — returning 0", late_fee_type)
            return _ZERO

        if late_fee_max_cap is not None:
            fee = min(fee, late_fee_max_cap)

        return max(fee, _ZERO)