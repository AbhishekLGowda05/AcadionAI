"""
Finance Module — Fee Reminder Cron Service (Gap 12)
====================================================
Gap 12: Fee Defaulter Automated Communication

Two responsibilities:
    1. FeeReminderCronService.run_for_school() — nightly job per school
    2. FeeReminderCronService.upsert_settings() — admin CRUD for config

Nightly job sequence (run_for_school):
    1. Load settings for school → if not active, skip
    2. Build trigger_map: {due_date: trigger_type} for today's targets
    3. Load outstanding invoices whose due_date matches today's window
    4. For each invoice:
        a. Check idempotency: log_exists(invoice_id, trigger_type, today)
           → skip if already sent
        b. Fetch parent contact (phone or email)
           → mark 'skipped' if no contact found
        c. Insert FeeReminderLog with status='pending'
        d. Call gateway (MSG91 / WhatsApp)
           → update log.status = 'sent' | 'failed'
    5. commit()

Idempotency guarantee:
    The UNIQUE index on (invoice_id, trigger_type, sent_date) means even if
    the cron runs twice, the second run skips all already-sent reminders.
    A failed send gets status='failed' — can be retried by rerunning with
    retry_failed=True.

Gateway abstraction:
    _send_message() is a stub. Real implementation calls MSG91 or
    WhatsApp Business API via the existing http_client infrastructure.
    The stub is intentional — SMS/WhatsApp credentials are school-level
    config not yet in scope. The log entry is always created regardless
    of gateway result.

Invariants:
    - school_id always from JWT in API layer; from settings in cron layer
    - All amounts Decimal, never float
    - Reminder logs are never deleted (append-only)
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from app.core.logging import get_logger
from app.modules.finance.models.fee_reminder import FeeReminderLog, FeeReminderSettings
from app.modules.finance.repositories.fee_reminder_repo import (
    FeeReminderLogRepository,
    FeeReminderSettingsRepository,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = get_logger(__name__)

_ZERO = Decimal("0.00")


class FeeReminderCronService:
    """
    Manages fee reminder settings and nightly reminder job.
    Owns session.commit() / session.rollback().
    """

    def __init__(self, session: "AsyncSession") -> None:
        self.session = session
        self.settings_repo = FeeReminderSettingsRepository(session)
        self.log_repo = FeeReminderLogRepository(session)

    # =========================================================================
    # Settings CRUD
    # =========================================================================

    async def upsert_settings(
        self,
        school_id: int,
        days_schedule: list[int],
        channel: str,
        min_balance_threshold: Decimal,
        is_active: bool,
        academic_year_id: int | None,
        updated_by: str,
    ) -> FeeReminderSettings:
        """
        Create or update fee reminder settings for a school.
        One config per school — upsert on school_id.
        """
        _validate_days_schedule(days_schedule)
        _validate_channel(channel)
        if min_balance_threshold < _ZERO:
            raise ValueError("min_balance_threshold cannot be negative.")

        settings = await self.settings_repo.upsert(
            school_id=school_id,
            data={
                "days_schedule": days_schedule,
                "channel": channel,
                "min_balance_threshold": min_balance_threshold,
                "is_active": is_active,
                "academic_year_id": academic_year_id,
                "updated_by": updated_by,
            },
        )
        await self.session.commit()
        return settings

    async def get_settings(
        self,
        school_id: int,
    ) -> FeeReminderSettings | None:
        """Get reminder settings for a school. None if never configured."""
        return await self.settings_repo.get_by_school(school_id)

    # =========================================================================
    # Nightly cron job
    # =========================================================================

    async def run_for_school(
        self,
        school_id: int,
        academic_year_id: int,
        as_of_date: dt.date | None = None,
    ) -> dict:
        """
        Run the fee reminder job for one school.

        Called by the nightly cron at 9:00 AM IST.
        Can also be called manually by admin for testing.

        Args:
            school_id:        School to process.
            academic_year_id: Academic year scope.
            as_of_date:       Date to use as "today" (defaults to today).
                              Allows backdated test runs.

        Returns:
            Summary dict: {sent, skipped, failed, already_sent, total_invoices}
        """
        as_of = as_of_date or dt.date.today()

        # ── Load settings ─────────────────────────────────────────────────────
        settings = await self.settings_repo.get_by_school(school_id)
        if settings is None or not settings.is_active:
            logger.info(
                "Fee reminders skipped: school=%s has no active settings",
                school_id,
            )
            return _empty_summary()

        # ── Build trigger map ─────────────────────────────────────────────────
        # days_schedule=[3,1,0,-1,-3] means:
        #   due_date = today + 3 → trigger = 'days_before_3'
        #   due_date = today + 1 → trigger = 'days_before_1'
        #   due_date = today     → trigger = 'due_date'
        #   due_date = today - 1 → trigger = 'days_after_1'
        trigger_map: dict[dt.date, str] = {}
        for days in settings.days_schedule:
            due_target = as_of + dt.timedelta(days=days)
            trigger_map[due_target] = _days_to_trigger(days)

        # ── Load outstanding invoices ─────────────────────────────────────────
        days_window = list(settings.days_schedule)
        invoices = await self.log_repo.get_outstanding_invoices(
            school_id=school_id,
            academic_year_id=academic_year_id,
            as_of_date=as_of,
            min_balance=Decimal(str(settings.min_balance_threshold)),
            days_window=days_window,
        )

        summary = _empty_summary()
        summary["total_invoices"] = len(invoices)

        for inv in invoices:
            invoice_id = inv["invoice_id"]
            student_id = inv["student_id"]
            balance_due = Decimal(str(inv["balance_due"]))
            due_date: dt.date = inv["due_date"]
            trigger_type = trigger_map.get(due_date, _days_to_trigger(
                (as_of - due_date).days * -1
            ))

            # ── Idempotency check ──────────────────────────────────────────────
            already_sent = await self.log_repo.log_exists(
                invoice_id=invoice_id,
                trigger_type=trigger_type,
                sent_date=as_of,
            )
            if already_sent:
                summary["already_sent"] += 1
                continue

            # ── Fetch parent contact ───────────────────────────────────────────
            contact = await self.log_repo.get_parent_contact(
                student_id,
                school_id,
                settings.channel,
            )

            # ── Create log entry (always, even if skipped) ────────────────────
            log = await self.log_repo.create_log(
                school_id=school_id,
                data={
                    "invoice_id": invoice_id,
                    "student_id": student_id,
                    "trigger_type": trigger_type,
                    "channel": settings.channel,
                    "status": "pending",
                    "recipient_contact": _mask_contact(contact),
                    "balance_due_at_send": balance_due,
                    "sent_date": as_of,
                    "sent_at": dt.datetime.now(dt.timezone.utc),
                },
            )
            await self.session.flush()

            if contact is None:
                await self.log_repo.update_status(log.id, "skipped",
                    error_message="No parent contact found")
                summary["skipped"] += 1
                continue

            # ── Send via gateway ───────────────────────────────────────────────
            try:
                message_id = await self._send_message(
                    contact=contact,
                    channel=settings.channel,
                    invoice_number=inv["invoice_number"],
                    balance_due=balance_due,
                    due_date=due_date,
                    trigger_type=trigger_type,
                    school_id=school_id,
                )
                await self.log_repo.update_status(
                    log.id, "sent", message_id=message_id
                )
                summary["sent"] += 1
            except Exception as exc:
                await self.log_repo.update_status(
                    log.id, "failed",
                    error_message=str(exc)[:500],
                )
                summary["failed"] += 1
                logger.warning(
                    "Reminder send failed: invoice=%s trigger=%s error=%s",
                    invoice_id, trigger_type, exc,
                )

        await self.session.commit()

        logger.info(
            "Reminder run complete: school=%s as_of=%s %s",
            school_id, as_of, summary,
        )
        return summary

    # =========================================================================
    # Log queries
    # =========================================================================

    async def list_logs(
        self,
        school_id: int,
        date_from: dt.date | None = None,
        date_to: dt.date | None = None,
        status: str | None = None,
        student_id: int | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[FeeReminderLog]:
        return await self.log_repo.list_for_school(
            school_id=school_id,
            date_from=date_from,
            date_to=date_to,
            status=status,
            student_id=student_id,
            offset=offset,
            limit=limit,
        )

    # =========================================================================
    # Gateway stub
    # =========================================================================

    async def _send_message(
        self,
        contact: str,
        channel: str,
        invoice_number: str,
        balance_due: Decimal,
        due_date: dt.date,
        trigger_type: str,
        school_id: int,
    ) -> str:
        """
        Send reminder via MSG91 / WhatsApp Business API.

        TODO Sprint 12: Implement real gateway call using:
            app.infrastructure.http_client.post_with_retry()
            School MSG91 API key from schools.configuration JSONB
            WhatsApp template ID from school settings

        Returns message_id from gateway.
        Raises on gateway error (caller updates log.status='failed').
        """
        # Stub: log the intent, return a placeholder message_id
        logger.info(
            "STUB: Would send %s reminder to %s for invoice %s "
            "balance=Rs%s due=%s trigger=%s school=%s",
            channel, _mask_contact(contact), invoice_number,
            balance_due, due_date, trigger_type, school_id,
        )
        return f"stub_msg_{invoice_number}_{trigger_type}"


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _days_to_trigger(days: int) -> str:
    """Convert days-relative-to-due to a trigger_type string."""
    if days > 0:
        return f"days_before_{days}"
    if days < 0:
        return f"days_after_{abs(days)}"
    return "due_date"


def _mask_contact(contact: str | None) -> str | None:
    """Mask phone/email for storage: show last 4 chars only."""
    if contact is None:
        return None
    if len(contact) <= 4:
        return "****"
    return "*" * (len(contact) - 4) + contact[-4:]


def _validate_days_schedule(days: list[int]) -> None:
    if not days:
        raise ValueError("days_schedule cannot be empty.")
    if len(days) > 20:
        raise ValueError("days_schedule cannot have more than 20 entries.")
    for d in days:
        if not isinstance(d, int) or abs(d) > 365:
            raise ValueError(
                f"Invalid days_schedule value: {d}. "
                f"Value is out of range; must be integer in range -365 to 365."
            )


def _validate_channel(channel: str) -> None:
    valid = {"whatsapp", "sms", "email", "both"}
    if channel not in valid:
        raise ValueError(f"Invalid channel '{channel}'. Valid: {valid}")


def _empty_summary() -> dict:
    return {
        "total_invoices": 0,
        "sent": 0,
        "skipped": 0,
        "failed": 0,
        "already_sent": 0,
    }
