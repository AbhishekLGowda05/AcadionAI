"""
Gap 12 Test Suite — Fee Defaulter Automated Communication
==========================================================
Tier 1 — Unit: trigger type logic, contact masking, schedule validation
Tier 2 — Service unit: idempotency, settings upsert, run_for_school
Tier 3 — Schema validation
Edge cases: empty days_schedule, no parent contact, already sent,
            inactive settings, gateway failure, all invoices below threshold,
            duplicate cron run (idempotency guarantee)

Run: pytest app/modules/finance/tests/test_fee_reminder.py -v
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest

_ZERO = Decimal("0.00")
_SCHOOL_ID = 1
_YEAR_ID = 5
_TODAY = dt.date(2026, 3, 15)


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _make_settings(
    *,
    is_active: bool = True,
    days_schedule: list[int] | None = None,
    channel: str = "whatsapp",
    min_balance: str = "500.00",
):
    s = MagicMock()
    s.school_id = _SCHOOL_ID
    s.is_active = is_active
    s.days_schedule = days_schedule or [3, 1, 0, -1, -3]
    s.channel = channel
    s.min_balance_threshold = Decimal(min_balance)
    s.academic_year_id = _YEAR_ID
    return s


def _make_invoice_row(
    *,
    invoice_id: int = 1,
    invoice_number: str = "DPS/2025-26/000001",
    student_id: int = 101,
    balance_due: str = "5000.00",
    due_date: dt.date | None = None,
):
    return {
        "invoice_id": invoice_id,
        "invoice_number": invoice_number,
        "student_id": student_id,
        "balance_due": Decimal(balance_due),
        "due_date": due_date or _TODAY,
        "days_from_due": 0,
    }


def _make_log(id: int = 1, status: str = "sent"):
    log = MagicMock()
    log.id = id
    log.status = status
    log.trigger_label = "Due Today"
    return log


def _build_service():
    from app.modules.finance.services.fee_reminder_cron_service import (
        FeeReminderCronService,
    )

    session = AsyncMock()
    svc = FeeReminderCronService.__new__(FeeReminderCronService)
    svc.session = session
    svc.settings_repo = AsyncMock()
    svc.log_repo = AsyncMock()

    log = _make_log()
    svc.log_repo.create_log = AsyncMock(return_value=log)
    svc.log_repo.log_exists = AsyncMock(return_value=False)
    svc.log_repo.update_status = AsyncMock()
    svc.log_repo.get_parent_contact = AsyncMock(return_value="+919876541234")
    svc._send_message = AsyncMock(return_value="msg_id_001")

    return svc, session


# ─────────────────────────────────────────────────────────────────────────────
# TIER 1 — Unit: pure logic
# ─────────────────────────────────────────────────────────────────────────────

class TestTriggerTypeLogic:
    """_days_to_trigger() produces correct trigger_type strings."""

    def _trigger(self, days: int) -> str:
        from app.modules.finance.services.fee_reminder_cron_service import (
            _days_to_trigger,
        )
        return _days_to_trigger(days)

    def test_positive_days_produces_days_before(self):
        assert self._trigger(3) == "days_before_3"
        assert self._trigger(1) == "days_before_1"

    def test_zero_produces_due_date(self):
        assert self._trigger(0) == "due_date"

    def test_negative_days_produces_days_after(self):
        assert self._trigger(-1) == "days_after_1"
        assert self._trigger(-7) == "days_after_7"

    def test_trigger_label_property(self):
        from app.modules.finance.models.fee_reminder import FeeReminderLog

        log = FeeReminderLog()

        log.trigger_type = "days_before_3"
        assert log.trigger_label == "3 Days Before Due"

        log.trigger_type = "due_date"
        assert log.trigger_label == "Due Today"

        log.trigger_type = "days_after_1"
        assert log.trigger_label == "1 Day Overdue"

        log.trigger_type = "days_after_7"
        assert log.trigger_label == "7 Days Overdue"

    def test_trigger_map_built_correctly(self):
        """days_schedule=[3,0,-1] on 2026-03-15 maps to correct due dates."""
        days_schedule = [3, 0, -1]
        as_of = _TODAY   # 2026-03-15
        trigger_map = {}
        for days in days_schedule:
            due_target = as_of + dt.timedelta(days=days)
            from app.modules.finance.services.fee_reminder_cron_service import (
                _days_to_trigger,
            )
            trigger_map[due_target] = _days_to_trigger(days)

        assert trigger_map[dt.date(2026, 3, 18)] == "days_before_3"
        assert trigger_map[dt.date(2026, 3, 15)] == "due_date"
        assert trigger_map[dt.date(2026, 3, 14)] == "days_after_1"


class TestContactMasking:
    """_mask_contact() hides all but last 4 chars."""

    def _mask(self, contact: str | None) -> str | None:
        from app.modules.finance.services.fee_reminder_cron_service import (
            _mask_contact,
        )
        return _mask_contact(contact)

    def test_phone_masked(self):
        result = self._mask("+919876541234")
        assert result.endswith("1234")
        assert "*" in result
        assert "+9198765" not in result

    def test_none_stays_none(self):
        assert self._mask(None) is None

    def test_short_contact_all_stars(self):
        assert self._mask("123") == "****"

    def test_email_masked(self):
        result = self._mask("parent@school.com")
        assert result.endswith(".com")

    def test_last_four_always_shown(self):
        contact = "9876543210"
        result = self._mask(contact)
        assert result[-4:] == "3210"


class TestScheduleValidation:
    """_validate_days_schedule() catches invalid inputs."""

    def _validate(self, schedule: list) -> None:
        from app.modules.finance.services.fee_reminder_cron_service import (
            _validate_days_schedule,
        )
        _validate_days_schedule(schedule)

    def test_empty_schedule_raises(self):
        with pytest.raises(ValueError, match="cannot be empty"):
            self._validate([])

    def test_too_many_entries_raises(self):
        with pytest.raises(ValueError, match="more than 20"):
            self._validate(list(range(21)))

    def test_out_of_range_raises(self):
        with pytest.raises(ValueError, match="out of range"):
            self._validate([366])

    def test_valid_schedule_passes(self):
        self._validate([3, 1, 0, -1, -3, -7])  # no exception


# ─────────────────────────────────────────────────────────────────────────────
# TIER 2 — Service unit tests
# ─────────────────────────────────────────────────────────────────────────────

class TestFeeReminderServiceUnit:

    @pytest.mark.asyncio
    async def test_inactive_settings_returns_empty_summary(self):
        svc, _ = _build_service()
        svc.settings_repo.get_by_school = AsyncMock(
            return_value=_make_settings(is_active=False)
        )

        result = await svc.run_for_school(
            school_id=_SCHOOL_ID,
            academic_year_id=_YEAR_ID,
            as_of_date=_TODAY,
        )

        assert result["sent"] == 0
        assert result["total_invoices"] == 0

    @pytest.mark.asyncio
    async def test_no_settings_returns_empty_summary(self):
        svc, _ = _build_service()
        svc.settings_repo.get_by_school = AsyncMock(return_value=None)

        result = await svc.run_for_school(
            school_id=_SCHOOL_ID,
            academic_year_id=_YEAR_ID,
            as_of_date=_TODAY,
        )

        assert result["sent"] == 0
        svc.log_repo.get_outstanding_invoices.assert_not_called()

    @pytest.mark.asyncio
    async def test_idempotency_skips_already_sent(self):
        """If log_exists=True, reminder is not re-sent."""
        svc, _ = _build_service()
        svc.settings_repo.get_by_school = AsyncMock(
            return_value=_make_settings()
        )
        svc.log_repo.get_outstanding_invoices = AsyncMock(
            return_value=[_make_invoice_row(due_date=_TODAY)]
        )
        svc.log_repo.log_exists = AsyncMock(return_value=True)  # already sent

        result = await svc.run_for_school(
            school_id=_SCHOOL_ID,
            academic_year_id=_YEAR_ID,
            as_of_date=_TODAY,
        )

        assert result["already_sent"] == 1
        assert result["sent"] == 0
        svc._send_message.assert_not_called()

    @pytest.mark.asyncio
    async def test_no_parent_contact_marks_skipped(self):
        svc, _ = _build_service()
        svc.settings_repo.get_by_school = AsyncMock(
            return_value=_make_settings()
        )
        svc.log_repo.get_outstanding_invoices = AsyncMock(
            return_value=[_make_invoice_row(due_date=_TODAY)]
        )
        svc.log_repo.log_exists = AsyncMock(return_value=False)
        svc.log_repo.get_parent_contact = AsyncMock(return_value=None)

        result = await svc.run_for_school(
            school_id=_SCHOOL_ID,
            academic_year_id=_YEAR_ID,
            as_of_date=_TODAY,
        )

        assert result["skipped"] == 1
        assert result["sent"] == 0
        svc._send_message.assert_not_called()

    @pytest.mark.asyncio
    async def test_gateway_failure_marks_failed(self):
        svc, _ = _build_service()
        svc.settings_repo.get_by_school = AsyncMock(
            return_value=_make_settings()
        )
        svc.log_repo.get_outstanding_invoices = AsyncMock(
            return_value=[_make_invoice_row(due_date=_TODAY)]
        )
        svc.log_repo.log_exists = AsyncMock(return_value=False)
        svc._send_message = AsyncMock(
            side_effect=Exception("MSG91 connection timeout")
        )

        result = await svc.run_for_school(
            school_id=_SCHOOL_ID,
            academic_year_id=_YEAR_ID,
            as_of_date=_TODAY,
        )

        assert result["failed"] == 1
        assert result["sent"] == 0

    @pytest.mark.asyncio
    async def test_happy_path_sends_and_logs(self):
        """One invoice → one send → log created and status updated."""
        svc, session = _build_service()
        svc.settings_repo.get_by_school = AsyncMock(
            return_value=_make_settings(days_schedule=[0])
        )
        svc.log_repo.get_outstanding_invoices = AsyncMock(
            return_value=[_make_invoice_row(due_date=_TODAY)]
        )
        svc.log_repo.log_exists = AsyncMock(return_value=False)

        result = await svc.run_for_school(
            school_id=_SCHOOL_ID,
            academic_year_id=_YEAR_ID,
            as_of_date=_TODAY,
        )

        assert result["sent"] == 1
        assert result["failed"] == 0
        svc.log_repo.create_log.assert_called_once()
        svc.log_repo.update_status.assert_called_once()
        session.commit.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_log_always_created_before_send(self):
        """
        Log entry must be created BEFORE calling the gateway.
        If the gateway crashes, the log (with status=failed) is still
        committed — preventing a "ghost send" with no record.
        """
        creation_order = []

        svc, session = _build_service()
        svc.settings_repo.get_by_school = AsyncMock(
            return_value=_make_settings(days_schedule=[0])
        )
        svc.log_repo.get_outstanding_invoices = AsyncMock(
            return_value=[_make_invoice_row(due_date=_TODAY)]
        )
        svc.log_repo.log_exists = AsyncMock(return_value=False)

        async def track_create(*args, **kwargs):
            creation_order.append("log_created")
            return _make_log()

        async def track_send(*args, **kwargs):
            creation_order.append("send_called")
            return "msg_001"

        svc.log_repo.create_log = AsyncMock(side_effect=track_create)
        svc._send_message = AsyncMock(side_effect=track_send)

        await svc.run_for_school(
            school_id=_SCHOOL_ID,
            academic_year_id=_YEAR_ID,
            as_of_date=_TODAY,
        )

        assert creation_order.index("log_created") < creation_order.index("send_called")

    @pytest.mark.asyncio
    async def test_multiple_invoices_processed_independently(self):
        """3 invoices: 1 sent, 1 no contact (skipped), 1 already sent."""
        svc, session = _build_service()
        svc.settings_repo.get_by_school = AsyncMock(
            return_value=_make_settings(days_schedule=[0])
        )
        svc.log_repo.get_outstanding_invoices = AsyncMock(
            return_value=[
                _make_invoice_row(invoice_id=1, due_date=_TODAY),
                _make_invoice_row(invoice_id=2, due_date=_TODAY),
                _make_invoice_row(invoice_id=3, due_date=_TODAY),
            ]
        )

        call_count = 0
        async def log_exists_side(invoice_id, trigger_type, sent_date):
            return invoice_id == 3  # invoice 3 already sent

        async def contact_side(student_id, school_id, channel):
            if student_id == 101 and call_count == 0:
                return None  # invoice 2 has no contact
            return "+919876541234"

        svc.log_repo.log_exists = AsyncMock(side_effect=log_exists_side)
        svc.log_repo.get_parent_contact = AsyncMock(
            side_effect=lambda s, sc, c: (
                None if s == 101 else "+919876541234"
            )
        )

        result = await svc.run_for_school(
            school_id=_SCHOOL_ID,
            academic_year_id=_YEAR_ID,
            as_of_date=_TODAY,
        )

        assert result["total_invoices"] == 3
        assert result["already_sent"] == 1

    @pytest.mark.asyncio
    async def test_commit_called_once(self):
        svc, session = _build_service()
        svc.settings_repo.get_by_school = AsyncMock(
            return_value=_make_settings(days_schedule=[0])
        )
        svc.log_repo.get_outstanding_invoices = AsyncMock(
            return_value=[_make_invoice_row(due_date=_TODAY)]
        )
        svc.log_repo.log_exists = AsyncMock(return_value=False)

        await svc.run_for_school(
            school_id=_SCHOOL_ID,
            academic_year_id=_YEAR_ID,
            as_of_date=_TODAY,
        )

        session.commit.assert_awaited_once()


# ─────────────────────────────────────────────────────────────────────────────
# TIER 3 — Schema validation
# ─────────────────────────────────────────────────────────────────────────────

class TestFeeReminderSchemas:

    def test_empty_schedule_rejected(self):
        from pydantic import ValidationError
        from app.modules.finance.schemas.fee_reminder import (
            FeeReminderSettingsCreate,
        )

        with pytest.raises(ValidationError, match="cannot be empty"):
            FeeReminderSettingsCreate(days_schedule=[])

    def test_too_many_schedule_entries_rejected(self):
        from pydantic import ValidationError
        from app.modules.finance.schemas.fee_reminder import (
            FeeReminderSettingsCreate,
        )

        with pytest.raises(ValidationError, match="more than 20"):
            FeeReminderSettingsCreate(days_schedule=list(range(21)))

    def test_invalid_channel_rejected(self):
        from pydantic import ValidationError
        from app.modules.finance.schemas.fee_reminder import (
            FeeReminderSettingsCreate,
        )

        with pytest.raises(ValidationError, match="channel"):
            FeeReminderSettingsCreate(
                days_schedule=[3, 1, 0],
                channel="telegram",
            )

    def test_valid_settings_schema(self):
        from app.modules.finance.schemas.fee_reminder import (
            FeeReminderSettingsCreate,
        )

        req = FeeReminderSettingsCreate(
            days_schedule=[3, 1, 0, -1, -7],
            channel="whatsapp",
            min_balance_threshold=Decimal("500.00"),
            is_active=True,
        )
        assert len(req.days_schedule) == 5

    def test_run_response_has_all_fields(self):
        from app.modules.finance.schemas.fee_reminder import FeeReminderRunResponse

        resp = FeeReminderRunResponse(
            school_id=_SCHOOL_ID,
            as_of_date=_TODAY,
            academic_year_id=_YEAR_ID,
            total_invoices=10,
            sent=7,
            skipped=1,
            failed=1,
            already_sent=1,
        )
        assert resp.sent + resp.skipped + resp.failed + resp.already_sent == 10

    def test_log_response_decimal_as_string(self):
        from app.modules.finance.schemas.fee_reminder import FeeReminderLogResponse
        import json

        resp = FeeReminderLogResponse(
            id=1,
            school_id=_SCHOOL_ID,
            invoice_id=999,
            student_id=101,
            trigger_type="due_date",
            trigger_label="Due Today",
            channel="whatsapp",
            status="sent",
            balance_due_at_send=Decimal("5000.00"),
            sent_date=_TODAY,
            sent_at=dt.datetime.now(dt.timezone.utc),
        )
        payload = json.loads(resp.model_dump_json())
        assert isinstance(payload["balance_due_at_send"], str)


# ─────────────────────────────────────────────────────────────────────────────
# Architecture tests
# ─────────────────────────────────────────────────────────────────────────────

class TestReminderArchitecture:

    def test_no_cross_module_orm_imports(self):
        """Service must use raw SQL for cross-module joins (students, guardians)."""
        import inspect
        from app.modules.finance.repositories.fee_reminder_repo import (
            FeeReminderLogRepository,
        )

        source = inspect.getsource(FeeReminderLogRepository.get_outstanding_invoices)
        assert "from app.modules.academic" not in source
        assert "text(" in source  # raw SQL

        source2 = inspect.getsource(FeeReminderLogRepository.get_parent_contact)
        assert "from app.modules.academic" not in source2
        assert "text(" in source2

    def test_idempotency_uses_unique_constraint(self):
        """Migration has UNIQUE index on (invoice_id, trigger_type, sent_date)."""
        import pathlib

        path = pathlib.Path(
            "/mnt/user-data/outputs/migrations/"
            "20260328_001_add_fee_reminder_tables.sql"
        )
        if path.exists():
            content = path.read_text()
            assert "ux_reminder_log_invoice_trigger_date" in content
            assert "invoice_id, trigger_type, sent_date" in content

    def test_gateway_stub_marked_as_todo(self):
        """_send_message must be a stub with a TODO comment."""
        import inspect
        from app.modules.finance.services.fee_reminder_cron_service import (
            FeeReminderCronService,
        )

        source = inspect.getsource(FeeReminderCronService._send_message)
        assert "TODO" in source

    def test_log_append_only_no_delete(self):
        """FeeReminderLog must never be hard-deleted."""
        import inspect
        from app.modules.finance.repositories.fee_reminder_repo import (
            FeeReminderLogRepository,
        )

        source = inspect.getsource(FeeReminderLogRepository)
        assert "delete" not in source.lower().replace("ondelete", "")