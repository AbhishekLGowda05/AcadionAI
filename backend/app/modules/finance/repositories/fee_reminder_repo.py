"""
Finance Module — Fee Reminder Repository (Gap 12)
==================================================
Two repositories:
    FeeReminderSettingsRepository  — CRUD for per-school settings
    FeeReminderLogRepository       — append-only log + idempotency check

Critical methods:
    log_exists()                   — idempotency check before sending
    get_outstanding_invoices()     — raw SQL (cross-module: joins students)
    get_parent_contact()           — raw SQL (cross-module: joins profiles/guardians)
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.core.logging import get_logger
from app.db.base_repository import BaseRepository
from app.modules.finance.models.fee_reminder import FeeReminderLog, FeeReminderSettings

logger = get_logger(__name__)


class FeeReminderSettingsRepository(BaseRepository[FeeReminderSettings]):

    model = FeeReminderSettings
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "created_at"
    default_order_desc = False

    async def get_by_school(
        self,
        school_id: int,
    ) -> FeeReminderSettings | None:
        """Get reminder settings for a school. Returns None if not configured."""
        stmt = select(FeeReminderSettings).where(
            FeeReminderSettings.school_id == school_id
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def upsert(
        self,
        school_id: int,
        data: dict[str, Any],
    ) -> FeeReminderSettings:
        """
        Create or update reminder settings for a school.
        Uses PostgreSQL ON CONFLICT DO UPDATE (upsert).
        """
        values = {**data, "school_id": school_id}
        stmt = (
            pg_insert(FeeReminderSettings)
            .values(**values)
            .on_conflict_do_update(
                index_elements=["school_id"],
                set_={k: v for k, v in values.items() if k != "school_id"},
            )
            .returning(FeeReminderSettings)
        )
        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.scalar_one()

    async def get_all_active(self) -> list[FeeReminderSettings]:
        """Return all schools with active reminder settings. Used by nightly cron."""
        stmt = select(FeeReminderSettings).where(
            FeeReminderSettings.is_active.is_(True)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())


class FeeReminderLogRepository(BaseRepository[FeeReminderLog]):

    model = FeeReminderLog
    pk_field = "id"
    school_id_field = "school_id"
    default_order_field = "sent_at"
    default_order_desc = True

    async def log_exists(
        self,
        invoice_id: int,
        trigger_type: str,
        sent_date: dt.date,
    ) -> bool:
        """
        Idempotency check: returns True if a reminder was already sent
        for this invoice+trigger on this date.

        The UNIQUE index (invoice_id, trigger_type, sent_date) enforces
        this at the DB level too — but we check first to avoid IntegrityError.
        """
        stmt = select(FeeReminderLog.id).where(
            FeeReminderLog.invoice_id == invoice_id,
            FeeReminderLog.trigger_type == trigger_type,
            FeeReminderLog.sent_date == sent_date,
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none() is not None

    async def create_log(
        self,
        school_id: int,
        data: dict[str, Any],
    ) -> FeeReminderLog:
        """Insert a new reminder log entry."""
        return await self.create(
            {**data, "school_id": school_id},
            resource_type="FeeReminderLog",
        )

    async def update_status(
        self,
        log_id: int,
        status: str,
        message_id: str | None = None,
        error_message: str | None = None,
    ) -> None:
        """Update log status after gateway response (sent/failed/skipped)."""
        log = await self.session.get(FeeReminderLog, log_id)
        if log is None:
            return
        log.status = status
        if message_id:
            log.message_id = message_id
        if error_message:
            log.error_message = error_message
        await self.session.flush()

    async def get_outstanding_invoices(
        self,
        school_id: int,
        academic_year_id: int,
        as_of_date: dt.date,
        min_balance: Decimal,
        days_window: list[int],
    ) -> list[dict]:
        """
        Return invoices that:
          - are outstanding (balance_due >= min_balance)
          - have status in (issued, partial, overdue)
          - whose due_date falls within the days_window relative to as_of_date

        Cross-module: joins students for student_id.
        Raw SQL only — no ORM imports from academic module.

        Returns list of dicts with:
            invoice_id, invoice_number, student_id, balance_due,
            due_date, days_from_due (negative = overdue)
        """
        if not days_window:
            return []

        # Build due_date targets from days_window
        # days_window=[3,1,0,-1] → due_dates = [today+3, today+1, today, today-1]
        due_dates = [as_of_date - dt.timedelta(days=d) for d in days_window]

        result = await self.session.execute(
            text(
                """
                SELECT
                    i.id            AS invoice_id,
                    i.invoice_number,
                    i.student_id,
                    i.balance_due,
                    i.due_date,
                    (:as_of_date::date - i.due_date::date) AS days_from_due
                FROM   invoices i
                WHERE  i.school_id        = :school_id
                  AND  i.academic_year_id = :academic_year_id
                  AND  i.balance_due      >= :min_balance
                  AND  i.status           IN ('issued', 'partial', 'overdue')
                  AND  i.due_date::date   = ANY(:due_dates)
                ORDER BY i.due_date ASC, i.student_id ASC
                """
            ),
            {
                "school_id": school_id,
                "academic_year_id": academic_year_id,
                "as_of_date": as_of_date,
                "min_balance": min_balance,
                "due_dates": due_dates,
            },
        )
        return [dict(row) for row in result.mappings().all()]

    async def get_parent_contact(
        self,
        student_id: int,
        school_id: int,
        channel: str,
    ) -> str | None:
        """
        Fetch parent/guardian contact for a student.
        Cross-module: reads from profiles or student_guardians.
        Raw SQL only.

        Returns phone (for whatsapp/sms) or email (for email).
        Returns None if no contact found — reminder will be 'skipped'.
        """
        if channel in ("whatsapp", "sms", "both"):
            result = await self.session.execute(
                text(
                    """
                    SELECT p.phone
                    FROM   profiles p
                    JOIN   student_guardians sg
                           ON sg.guardian_profile_id = p.user_id
                    WHERE  sg.student_id = :student_id
                      AND  p.school_id   = :school_id
                      AND  p.phone IS NOT NULL
                    ORDER  BY sg.is_primary DESC
                    LIMIT  1
                    """
                ),
                {"student_id": student_id, "school_id": school_id},
            )
        else:
            result = await self.session.execute(
                text(
                    """
                    SELECT p.email
                    FROM   profiles p
                    JOIN   student_guardians sg
                           ON sg.guardian_profile_id = p.user_id
                    WHERE  sg.student_id = :student_id
                      AND  p.school_id   = :school_id
                      AND  p.email IS NOT NULL
                    ORDER  BY sg.is_primary DESC
                    LIMIT  1
                    """
                ),
                {"student_id": student_id, "school_id": school_id},
            )
        row = result.one_or_none()
        return row[0] if row else None

    async def list_for_school(
        self,
        school_id: int,
        *,
        date_from: dt.date | None = None,
        date_to: dt.date | None = None,
        status: str | None = None,
        student_id: int | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[FeeReminderLog]:
        """List reminder logs for report endpoint."""
        stmt = (
            select(FeeReminderLog)
            .where(FeeReminderLog.school_id == school_id)
            .order_by(FeeReminderLog.sent_at.desc())
        )
        if date_from:
            stmt = stmt.where(FeeReminderLog.sent_date >= date_from)
        if date_to:
            stmt = stmt.where(FeeReminderLog.sent_date <= date_to)
        if status:
            stmt = stmt.where(FeeReminderLog.status == status)
        if student_id:
            stmt = stmt.where(FeeReminderLog.student_id == student_id)
        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
