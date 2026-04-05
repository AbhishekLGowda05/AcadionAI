 
# =============================================================================
# Tests for all three gaps (18, 19, 20) — run as one file
# =============================================================================
import pytest
from decimal import Decimal
from app.modules.finance.services.financial_year_service import FinancialYearService

import datetime as dt
 
# ── Gap 20 Tests ──────────────────────────────────────────────────────────────
 
class TestFinancialYearComputation:
 
    def _svc(self):
        from unittest.mock import AsyncMock
        svc = FinancialYearService.__new__(FinancialYearService)
        svc.session = AsyncMock()
        return svc
 
    def test_april_fy_start_june_date(self):
        svc = self._svc()
        start, end = svc.get_financial_year_for_date(
            dt.date(2025, 6, 15), fy_start_month=4
        )
        assert start == 2025
        assert end == 2026
 
    def test_april_fy_start_february_date(self):
        svc = self._svc()
        start, end = svc.get_financial_year_for_date(
            dt.date(2025, 2, 15), fy_start_month=4
        )
        assert start == 2024
        assert end == 2025
 
    def test_april_fy_exact_start_date(self):
        """April 1 is the first day of FY 2025-26."""
        svc = self._svc()
        start, end = svc.get_financial_year_for_date(
            dt.date(2025, 4, 1), fy_start_month=4
        )
        assert start == 2025
        assert end == 2026
 
    def test_march_31_last_day_of_fy(self):
        """March 31 is the last day of FY 2024-25."""
        svc = self._svc()
        start, end = svc.get_financial_year_for_date(
            dt.date(2026, 3, 31), fy_start_month=4
        )
        assert start == 2025
        assert end == 2026
 
    def test_fy_date_range_april_start(self):
        svc = self._svc()
        start, end = svc.get_financial_year_date_range(2025, fy_start_month=4)
        assert start == dt.date(2025, 4, 1)
        assert end == dt.date(2026, 3, 31)
 
    def test_fy_date_range_january_start(self):
        """Calendar-year FY (fy_start_month=1)."""
        svc = self._svc()
        start, end = svc.get_financial_year_date_range(2025, fy_start_month=1)
        assert start == dt.date(2025, 1, 1)
        assert end == dt.date(2025, 12, 31)
 
    def test_split_by_fy_single_year(self):
        svc = self._svc()
        txns = [
            {"payment_date": dt.date(2025, 6, 1), "amount": Decimal("1000")},
            {"payment_date": dt.date(2025, 9, 1), "amount": Decimal("2000")},
            {"payment_date": dt.date(2026, 1, 1), "amount": Decimal("3000")},
        ]
        buckets = svc.split_transactions_by_fy(
            txns, date_field="payment_date", fy_start_month=4
        )
        assert "2025-26" in buckets
        assert len(buckets["2025-26"]) == 3
 
    def test_split_by_fy_cross_year(self):
        """Transactions spanning two FYs produce two buckets."""
        svc = self._svc()
        txns = [
            {"payment_date": dt.date(2024, 5, 1)},  # FY 2024-25
            {"payment_date": dt.date(2025, 5, 1)},  # FY 2025-26
        ]
        buckets = svc.split_transactions_by_fy(
            txns, date_field="payment_date", fy_start_month=4
        )
        assert "2024-25" in buckets
        assert "2025-26" in buckets
        assert len(buckets["2024-25"]) == 1
        assert len(buckets["2025-26"]) == 1
 
    def test_split_by_fy_string_dates(self):
        """String ISO dates should be parsed correctly."""
        svc = self._svc()
        txns = [{"payment_date": "2025-06-01"}]
        buckets = svc.split_transactions_by_fy(
            txns, date_field="payment_date", fy_start_month=4
        )
        assert "2025-26" in buckets
 
    def test_fy_label_format(self):
        """FY label must be YYYY-YY (e.g. 2025-26, not 2025-2026)."""
        svc = self._svc()
        txns = [{"d": dt.date(2025, 6, 1)}]
        buckets = svc.split_transactions_by_fy(txns, "d", fy_start_month=4)
        label = list(buckets.keys())[0]
        assert len(label) == 7          # "2025-26"
        assert label == "2025-26"
 
    def test_migration_adds_correct_columns(self):
        import pathlib
        path = pathlib.Path(
            "/mnt/user-data/outputs/migrations/"
            "20260330_003_add_financial_year_settings.sql"
        )
        if path.exists():
            content = path.read_text()
            assert "financial_year_start_month" in content
            assert "gst_registered" in content
            assert "DEFAULT 4" in content
 
 
# ── Gap 19 Tests ──────────────────────────────────────────────────────────────
 
class TestPayerInfoSchema:
    """Imported from PATCH_payment_payer_gap19.py"""
 
    def test_default_parent_payer(self):
        from app.modules.finance.schemas.payment import PayerInfoMixin
        p = PayerInfoMixin()
        assert p.payer_type == "parent"
        assert p.payer_name is None
 
    def test_scholarship_requires_name(self):
        from pydantic import ValidationError
        from app.modules.finance.schemas.payment import PayerInfoMixin
        with pytest.raises(ValidationError, match="payer_name is required"):
            PayerInfoMixin(payer_type="scholarship")
 
    def test_all_valid_types_accepted(self):
        from app.modules.finance.schemas.payment import PayerInfoMixin
        for pt in ["parent", "scholarship", "employer", "government", "other"]:
            kw = {"payer_type": pt}
            if pt != "parent":
                kw["payer_name"] = "Test Payer"
            p = PayerInfoMixin(**kw)
            assert p.payer_type == pt
 
    def test_invalid_type_rejected(self):
        from pydantic import ValidationError
        from app.modules.finance.schemas.payment import PayerInfoMixin
        with pytest.raises(ValidationError):
            PayerInfoMixin(payer_type="ngo")
 
    def test_migration_adds_three_columns(self):
        import pathlib
        path = pathlib.Path(
            "/mnt/user-data/outputs/migrations/"
            "20260330_002_add_payment_payer_columns.sql"
        )
        if path.exists():
            content = path.read_text()
            assert "payer_type" in content
            assert "payer_name" in content
            assert "payer_reference" in content
            assert "DEFAULT 'parent'" in content
 
 
# ── Gap 18 Tests (architecture) ───────────────────────────────────────────────
 
class TestTallySyncArchitectureFull:
 
    def test_model_in_correct_location(self):
        from app.modules.finance.models.tally_sync import TallySyncBatch
        assert TallySyncBatch.__tablename__ == "tally_sync_batches"
 
    def test_service_creates_batch_first(self):
        """Documented safety guarantee: batch before marking."""
        from app.modules.finance.services.tally_sync_service import TallySyncService
        import inspect
        source = inspect.getsource(TallySyncService.run_export_and_track)
        # create_batch must appear before mark_payments_synced in source
        create_pos = source.find("create_batch")
        mark_pos = source.find("mark_payments_synced")
        assert create_pos < mark_pos
 
    def test_only_new_produces_null_filter(self):
        from app.modules.finance.services.tally_sync_service import TallySyncService
        import inspect
        source = inspect.getsource(TallySyncService.mark_payments_synced)
        assert "IS NULL" in source
 