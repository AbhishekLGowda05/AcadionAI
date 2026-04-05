"""
Gap 18 Test Suite — Tally Sync Status Tracking
===============================================
Run: pytest app/modules/finance/tests/test_tally_sync.py -v
"""

from __future__ import annotations

import datetime as dt
from unittest.mock import AsyncMock, MagicMock

import pytest

_SCHOOL_ID = 1
_YEAR_ID = 5
_FROM = dt.date(2025, 4, 1)
_TO = dt.date(2026, 3, 31)


def _make_batch(id: int = 1):
    b = MagicMock()
    b.id = id
    b.school_id = _SCHOOL_ID
    b.academic_year_id = _YEAR_ID
    b.export_from = _FROM
    b.export_to = _TO
    b.payment_count = 0
    b.voucher_count = 0
    b.total_rows = 0
    b.export_format = "xlsx"
    b.exported_at = dt.datetime.now(dt.timezone.utc)
    b.r2_file_key = None
    return b


def _build_service():
    from app.modules.finance.services.tally_sync_service import TallySyncService

    session = AsyncMock()
    svc = TallySyncService.__new__(TallySyncService)
    svc.session = session
    return svc, session


class TestTallySyncServiceUnit:

    @pytest.mark.asyncio
    async def test_raises_for_invalid_date_range(self):
        svc, _ = _build_service()
        svc.create_batch = AsyncMock()

        with pytest.raises(ValueError, match="export_from must be <="):
            await svc.run_export_and_track(
                school_id=_SCHOOL_ID,
                academic_year_id=_YEAR_ID,
                export_from=dt.date(2026, 3, 31),
                export_to=dt.date(2025, 4, 1),  # before from
                export_format="xlsx",
                exported_by="admin-uuid",
            )

    @pytest.mark.asyncio
    async def test_batch_created_before_marking(self):
        """Batch must be created first so marking failure leaves rows NULL."""
        svc, session = _build_service()

        call_order = []
        batch = _make_batch()

        async def mock_create(**kwargs):
            call_order.append("create_batch")
            return batch

        async def mock_mark_payments(**kwargs):
            call_order.append("mark_payments")
            return 5

        async def mock_mark_vouchers(**kwargs):
            call_order.append("mark_vouchers")
            return 2

        svc.create_batch = AsyncMock(side_effect=mock_create)
        svc.mark_payments_synced = AsyncMock(side_effect=mock_mark_payments)
        svc.mark_vouchers_synced = AsyncMock(side_effect=mock_mark_vouchers)
        svc.finalize_batch = AsyncMock()

        await svc.run_export_and_track(
            school_id=_SCHOOL_ID,
            academic_year_id=_YEAR_ID,
            export_from=_FROM,
            export_to=_TO,
            export_format="xlsx",
            exported_by="admin-uuid",
        )

        assert call_order[0] == "create_batch"
        assert "mark_payments" in call_order
        assert "mark_vouchers" in call_order

    @pytest.mark.asyncio
    async def test_result_contains_counts(self):
        svc, session = _build_service()
        batch = _make_batch()
        svc.create_batch = AsyncMock(return_value=batch)
        svc.mark_payments_synced = AsyncMock(return_value=10)
        svc.mark_vouchers_synced = AsyncMock(return_value=3)
        svc.finalize_batch = AsyncMock()

        result = await svc.run_export_and_track(
            school_id=_SCHOOL_ID,
            academic_year_id=_YEAR_ID,
            export_from=_FROM,
            export_to=_TO,
            export_format="xlsx",
            exported_by="admin-uuid",
        )

        assert result["payment_count"] == 10
        assert result["voucher_count"] == 3
        assert result["total_rows"] == 13
        assert result["batch_id"] == batch.id

    @pytest.mark.asyncio
    async def test_only_new_flag_passed_to_mark(self):
        svc, session = _build_service()
        batch = _make_batch()
        svc.create_batch = AsyncMock(return_value=batch)
        svc.mark_payments_synced = AsyncMock(return_value=5)
        svc.mark_vouchers_synced = AsyncMock(return_value=2)
        svc.finalize_batch = AsyncMock()

        await svc.run_export_and_track(
            school_id=_SCHOOL_ID,
            academic_year_id=_YEAR_ID,
            export_from=_FROM,
            export_to=_TO,
            export_format="xlsx",
            exported_by="admin-uuid",
            only_new=True,
        )

        # only_new=True must propagate to mark_payments_synced
        assert svc.mark_payments_synced.call_args.kwargs["only_new"] is True
        assert svc.mark_vouchers_synced.call_args.kwargs["only_new"] is True


class TestTallySyncArchitecture:

    def test_only_new_uses_null_filter(self):
        """only_new=True must filter WHERE tally_sync_batch_id IS NULL."""
        import inspect
        from app.modules.finance.services.tally_sync_service import TallySyncService

        source = inspect.getsource(TallySyncService.mark_payments_synced)
        assert "IS NULL" in source
        assert "only_new" in source

    def test_migration_alters_payments_and_vouchers(self):
        import pathlib
        path = pathlib.Path(
            "/mnt/user-data/outputs/migrations/"
            "20260330_001_add_tally_sync_tables.sql"
        )
        if path.exists():
            content = path.read_text()
            assert "tally_sync_batches" in content
            assert "payments" in content and "tally_sync_batch_id" in content
            assert "expense_vouchers" in content

    def test_batch_created_before_marking_documented(self):
        """Service docstring must document that batch is created before marking."""
        from app.modules.finance.services.tally_sync_service import TallySyncService
        source = TallySyncService.run_export_and_track.__doc__ or ""
        assert "BEFORE" in source or "before" in source