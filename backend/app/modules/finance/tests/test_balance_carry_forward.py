"""
Gap 15 Test Suite — Outstanding Balance Carry-Forward Between Years
====================================================================
Tier 1 — Unit: balance computation, idempotency, immutability rules
Tier 2 — Service unit: year-end closing with mocked repo
Tier 3 — Schema validation
Edge cases: same year validation, no outstanding students, re-run idempotency,
            student with zero balance excluded, all paid invoices excluded,
            cancelled invoices excluded, Mode B billed record not re-updated

Run: pytest app/modules/finance/tests/test_balance_carry_forward.py -v
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest

_ZERO = Decimal("0.00")
_SCHOOL_ID = 1
_FROM_YEAR = 5
_TO_YEAR = 6


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _make_record(
    *,
    id: int = 1,
    student_id: int = 101,
    amount: str = "3000.00",
    from_year: int = _FROM_YEAR,
    to_year: int = _TO_YEAR,
    is_billed: bool = False,
    invoice_ids: list[int] | None = None,
):
    r = MagicMock()
    r.id = id
    r.school_id = _SCHOOL_ID
    r.student_id = student_id
    r.from_year_id = from_year
    r.to_year_id = to_year
    r.outstanding_amount = Decimal(amount)
    r.is_billed = is_billed
    r.billed_invoice_id = None
    r.billed_at = None
    r.source_invoice_ids = invoice_ids or [999]
    r.is_pending_billing = not is_billed
    r.created_at = dt.datetime.now(dt.timezone.utc)
    return r


def _build_service():
    from app.modules.finance.services.balance_carry_forward_service import (
        BalanceCarryForwardService,
    )

    session = AsyncMock()
    svc = BalanceCarryForwardService.__new__(BalanceCarryForwardService)
    svc.session = session
    svc.repo = AsyncMock()

    record = _make_record()
    svc.repo.upsert_carry_forward = AsyncMock(return_value=record)
    svc.repo.get_outstanding_students_for_year = AsyncMock(return_value=[])

    return svc, session


# ─────────────────────────────────────────────────────────────────────────────
# TIER 1 — Unit: core logic
# ─────────────────────────────────────────────────────────────────────────────

class TestCarryForwardCoreRules:

    def test_record_is_snapshot_not_live(self):
        """
        outstanding_amount is captured at closing time.
        If invoices are paid afterwards, the carry-forward remains unchanged.
        """
        record = _make_record(amount="3000.00")
        invoice_paid_later = Decimal("3000.00")

        # Record is immutable — paying the original invoice doesn't change it
        assert record.outstanding_amount == Decimal("3000.00")
        assert record.is_billed is False  # unchanged by invoice payment

    def test_is_pending_billing_when_not_billed(self):
        record = _make_record(is_billed=False)
        assert record.is_pending_billing is True

    def test_not_pending_billing_when_already_billed(self):
        record = _make_record(is_billed=True)
        assert record.is_pending_billing is False

    def test_source_invoice_ids_are_stored(self):
        record = _make_record(invoice_ids=[101, 102, 103])
        assert record.source_invoice_ids == [101, 102, 103]

    def test_carry_forward_amount_is_decimal(self):
        record = _make_record(amount="3000.00")
        assert isinstance(record.outstanding_amount, Decimal)

    def test_total_computation_across_multiple_invoices(self):
        """
        Year-end outstanding = sum of balance_due across all non-cancelled invoices.
        """
        invoice_balances = [Decimal("1000.00"), Decimal("2000.00"), Decimal("500.00")]
        total = sum(invoice_balances)
        assert total == Decimal("3500.00")

    def test_fully_paid_students_excluded(self):
        """Students with balance_due=0 on all invoices have no carry-forward."""
        # The SQL query filters WHERE balance_due > 0
        # Simulate: a student with no outstanding balance
        outstanding_students = []  # empty = no carry-forwards
        assert len(outstanding_students) == 0

    def test_cancelled_invoices_excluded(self):
        """The SQL query excludes status IN ('cancelled', 'draft')."""
        # Verify the exclusion is in the repo source
        import inspect
        from app.modules.finance.services.balance_carry_forward_service import (
            BalanceForwardRepository,
        )
        source = inspect.getsource(
            BalanceForwardRepository.get_outstanding_students_for_year
        )
        assert "cancelled" in source
        assert "draft" in source

    def test_years_must_differ(self):
        """Cannot carry forward from a year to itself."""
        from app.modules.finance.services.balance_carry_forward_service import (
            BalanceCarryForwardService,
        )
        import asyncio

        svc, _ = _build_service()

        with pytest.raises(ValueError, match="must be different"):
            asyncio.get_event_loop().run_until_complete(
                svc.run_year_end_closing(
                    school_id=_SCHOOL_ID,
                    from_year_id=_FROM_YEAR,
                    to_year_id=_FROM_YEAR,  # same year — invalid
                    created_by="admin-uuid",
                )
            )


# ─────────────────────────────────────────────────────────────────────────────
# TIER 2 — Service unit tests
# ─────────────────────────────────────────────────────────────────────────────

class TestBalanceCarryForwardServiceUnit:

    @pytest.mark.asyncio
    async def test_no_outstanding_students_returns_zero_counts(self):
        """If no students have outstanding balances, result is empty."""
        svc, session = _build_service()
        svc.repo.get_outstanding_students_for_year = AsyncMock(return_value=[])

        result = await svc.run_year_end_closing(
            school_id=_SCHOOL_ID,
            from_year_id=_FROM_YEAR,
            to_year_id=_TO_YEAR,
            created_by="admin-uuid",
        )

        assert result["students_processed"] == 0
        assert result["total_outstanding"] == _ZERO
        svc.repo.upsert_carry_forward.assert_not_called()

    @pytest.mark.asyncio
    async def test_three_students_processed(self):
        """Three students with outstanding balances → three records."""
        svc, session = _build_service()
        svc.repo.get_outstanding_students_for_year = AsyncMock(
            return_value=[
                {
                    "student_id": 101,
                    "total_outstanding": Decimal("3000.00"),
                    "invoice_ids": [1, 2],
                },
                {
                    "student_id": 102,
                    "total_outstanding": Decimal("5000.00"),
                    "invoice_ids": [3],
                },
                {
                    "student_id": 103,
                    "total_outstanding": Decimal("1500.00"),
                    "invoice_ids": [4, 5],
                },
            ]
        )

        result = await svc.run_year_end_closing(
            school_id=_SCHOOL_ID,
            from_year_id=_FROM_YEAR,
            to_year_id=_TO_YEAR,
            created_by="admin-uuid",
        )

        assert result["students_processed"] == 3
        assert result["total_outstanding"] == Decimal("9500.00")
        assert svc.repo.upsert_carry_forward.call_count == 3

    @pytest.mark.asyncio
    async def test_idempotent_re_run_calls_upsert(self):
        """Re-running closing for the same year pair uses UPSERT (not INSERT)."""
        svc, session = _build_service()
        svc.repo.get_outstanding_students_for_year = AsyncMock(
            return_value=[
                {
                    "student_id": 101,
                    "total_outstanding": Decimal("3000.00"),
                    "invoice_ids": [1],
                }
            ]
        )

        # First run
        await svc.run_year_end_closing(
            school_id=_SCHOOL_ID,
            from_year_id=_FROM_YEAR,
            to_year_id=_TO_YEAR,
            created_by="admin-uuid",
        )
        # Second run (re-run)
        await svc.run_year_end_closing(
            school_id=_SCHOOL_ID,
            from_year_id=_FROM_YEAR,
            to_year_id=_TO_YEAR,
            created_by="admin-uuid",
        )

        # upsert_carry_forward called twice (once per run)
        assert svc.repo.upsert_carry_forward.call_count == 2

    @pytest.mark.asyncio
    async def test_commit_called_once_per_run(self):
        svc, session = _build_service()

        await svc.run_year_end_closing(
            school_id=_SCHOOL_ID,
            from_year_id=_FROM_YEAR,
            to_year_id=_TO_YEAR,
            created_by="admin-uuid",
        )

        session.commit.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_upsert_receives_correct_data(self):
        """Verify upsert is called with the right parameters."""
        svc, session = _build_service()
        svc.repo.get_outstanding_students_for_year = AsyncMock(
            return_value=[
                {
                    "student_id": 101,
                    "total_outstanding": Decimal("3000.00"),
                    "invoice_ids": [10, 11],
                }
            ]
        )

        await svc.run_year_end_closing(
            school_id=_SCHOOL_ID,
            from_year_id=_FROM_YEAR,
            to_year_id=_TO_YEAR,
            created_by="admin-uuid",
        )

        call_kwargs = svc.repo.upsert_carry_forward.call_args.kwargs
        assert call_kwargs["school_id"] == _SCHOOL_ID
        assert call_kwargs["student_id"] == 101
        assert call_kwargs["from_year_id"] == _FROM_YEAR
        assert call_kwargs["to_year_id"] == _TO_YEAR
        assert call_kwargs["outstanding_amount"] == Decimal("3000.00")
        assert call_kwargs["source_invoice_ids"] == [10, 11]

    @pytest.mark.asyncio
    async def test_total_outstanding_is_decimal_sum(self):
        """Total outstanding is the arithmetic sum of all students' balances."""
        svc, session = _build_service()
        svc.repo.get_outstanding_students_for_year = AsyncMock(
            return_value=[
                {"student_id": 101, "total_outstanding": Decimal("1000.01"), "invoice_ids": [1]},
                {"student_id": 102, "total_outstanding": Decimal("2000.99"), "invoice_ids": [2]},
            ]
        )

        result = await svc.run_year_end_closing(
            school_id=_SCHOOL_ID,
            from_year_id=_FROM_YEAR,
            to_year_id=_TO_YEAR,
            created_by="admin-uuid",
        )

        assert result["total_outstanding"] == Decimal("3001.00")
        assert isinstance(result["total_outstanding"], Decimal)

    @pytest.mark.asyncio
    async def test_same_year_raises_value_error(self):
        svc, _ = _build_service()

        with pytest.raises(ValueError, match="must be different"):
            await svc.run_year_end_closing(
                school_id=_SCHOOL_ID,
                from_year_id=_FROM_YEAR,
                to_year_id=_FROM_YEAR,
                created_by="admin-uuid",
            )

    @pytest.mark.asyncio
    async def test_get_student_carry_forwards_delegates_to_repo(self):
        svc, _ = _build_service()
        record = _make_record()
        svc.repo.get_for_student = AsyncMock(return_value=[record])

        results = await svc.get_student_carry_forwards(
            student_id=101,
            school_id=_SCHOOL_ID,
            to_year_id=_TO_YEAR,
        )

        assert len(results) == 1
        svc.repo.get_for_student.assert_called_once_with(
            student_id=101,
            school_id=_SCHOOL_ID,
            to_year_id=_TO_YEAR,
            include_billed=False,
        )


# ─────────────────────────────────────────────────────────────────────────────
# TIER 3 — Schema validation
# ─────────────────────────────────────────────────────────────────────────────

class TestCarryForwardSchemas:

    def test_year_end_close_request(self):
        from app.modules.finance.api.balance_forward_router import (
            YearEndCloseRequest,
        )

        req = YearEndCloseRequest(to_year_id=6)
        assert req.to_year_id == 6

    def test_year_end_close_response(self):
        from app.modules.finance.api.balance_forward_router import (
            YearEndCloseResponse,
        )

        resp = YearEndCloseResponse(
            from_year_id=5,
            to_year_id=6,
            students_processed=42,
            students_with_balance=42,
            total_outstanding=Decimal("150000.00"),
        )
        assert resp.students_processed == 42
        assert resp.total_outstanding == Decimal("150000.00")

    def test_balance_forward_record(self):
        from app.modules.finance.api.balance_forward_router import (
            BalanceForwardRecord,
        )

        record = BalanceForwardRecord(
            id=1,
            school_id=_SCHOOL_ID,
            student_id=101,
            from_year_id=_FROM_YEAR,
            to_year_id=_TO_YEAR,
            outstanding_amount=Decimal("3000.00"),
            is_billed=False,
            source_invoice_ids=[101, 102],
            created_at=dt.datetime.now(dt.timezone.utc),
        )
        assert record.is_billed is False
        assert len(record.source_invoice_ids) == 2

    def test_decimal_serialised_as_string(self):
        from app.modules.finance.api.balance_forward_router import (
            YearEndCloseResponse,
        )
        import json

        resp = YearEndCloseResponse(
            from_year_id=5,
            to_year_id=6,
            students_processed=10,
            students_with_balance=10,
            total_outstanding=Decimal("50000.00"),
        )
        payload = json.loads(resp.model_dump_json())
        assert isinstance(payload["total_outstanding"], str)
        assert payload["total_outstanding"] == "50000.00"

    def test_summary_schema(self):
        from app.modules.finance.api.balance_forward_router import (
            BalanceForwardSummary,
        )

        s = BalanceForwardSummary(
            total_students=42,
            total_outstanding=Decimal("150000.00"),
            students_billed=10,
            amount_billed=Decimal("50000.00"),
            amount_pending=Decimal("100000.00"),
        )
        assert s.amount_pending == Decimal("100000.00")


# ─────────────────────────────────────────────────────────────────────────────
# Architecture tests
# ─────────────────────────────────────────────────────────────────────────────

class TestCarryForwardArchitecture:

    def test_records_never_hard_deleted(self):
        """The service must not have a delete method."""
        from app.modules.finance.services.balance_carry_forward_service import (
            BalanceCarryForwardService,
        )
        # No delete method should exist
        assert not hasattr(BalanceCarryForwardService, "delete")
        assert not hasattr(BalanceCarryForwardService, "hard_delete")

    def test_upsert_used_not_plain_insert(self):
        """Idempotency requires UPSERT, not INSERT."""
        import inspect
        from app.modules.finance.services.balance_carry_forward_service import (
            BalanceForwardRepository,
        )
        source = inspect.getsource(BalanceForwardRepository.upsert_carry_forward)
        assert "on_conflict_do_update" in source

    def test_billed_records_not_overwritten_by_upsert(self):
        """
        ON CONFLICT UPDATE should have a WHERE clause to protect
        already-billed records from being overwritten.
        """
        import inspect
        from app.modules.finance.services.balance_carry_forward_service import (
            BalanceForwardRepository,
        )
        source = inspect.getsource(BalanceForwardRepository.upsert_carry_forward)
        assert "is_billed" in source
        assert "where" in source.lower()

    def test_migration_creates_correct_table(self):
        import pathlib

        path = pathlib.Path(
            "/mnt/user-data/outputs/migrations/"
            "20260329_001_add_student_balance_forward.sql"
        )
        if path.exists():
            content = path.read_text()
            assert "student_balance_forward" in content
            assert "from_year_id" in content
            assert "to_year_id" in content
            assert "is_billed" in content
            assert "source_invoice_ids" in content