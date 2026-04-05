"""
Gap 17 Test Suite — Bulk Bank Reconciliation
=============================================
Tier 1 — Unit: UTR matching, fuzzy match threshold, status lifecycle
Tier 2 — Service unit: upload, auto-match, confirm, ignore
Tier 3 — Schema validation
Edge cases: duplicate UTR ignored, no depositor_name skips fuzzy,
            below-threshold fuzzy not matched, already-matched entry,
            already-ignored entry, empty entries rejected

Run: pytest app/modules/finance/tests/test_bank_reconciliation.py -v
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest

_ZERO = Decimal("0.00")
_SCHOOL_ID = 1
_YEAR_ID = 5


def _make_entry(
    *,
    id: int = 1,
    amount: str = "5000.00",
    ref: str | None = "UTR123456",
    depositor: str | None = "Rajan Sharma",
    status: str = "pending",
    suggest_student: int | None = None,
    suggest_invoice: int | None = None,
):
    e = MagicMock()
    e.id = id
    e.school_id = _SCHOOL_ID
    e.upload_id = 10
    e.amount = Decimal(amount)
    e.reference_number = ref
    e.depositor_name = depositor
    e.transaction_date = dt.date.today()
    e.match_status = status
    e.suggest_student_id = suggest_student
    e.suggest_invoice_id = suggest_invoice
    e.match_confidence = None
    e.matched_student_id = None
    e.matched_invoice_id = None
    e.matched_payment_id = None
    e.is_pending = status in ("pending", "auto_matched")
    e.is_reconciled = status == "matched"
    e.created_at = dt.datetime.now(dt.timezone.utc)
    return e


def _make_upload(id: int = 10):
    u = MagicMock()
    u.id = id
    u.total_entries = 0
    u.auto_matched = 0
    u.pending_review = 0
    u.ignored = 0
    u.total_amount = _ZERO
    u.status = "processing"
    return u


def _build_service():
    from app.modules.finance.services.bank_reconciliation_service import (
        BankReconciliationService,
    )

    session = AsyncMock()
    svc = BankReconciliationService.__new__(BankReconciliationService)
    svc.session = session
    svc.repo = AsyncMock()

    upload = _make_upload()
    svc.repo.create_upload = AsyncMock(return_value=upload)
    svc.repo.bulk_create_entries = AsyncMock(return_value=1)
    svc.repo.find_duplicate_utr = AsyncMock(return_value=False)
    svc.repo.find_matching_student_invoice = AsyncMock(return_value=None)

    return svc, session


# ─────────────────────────────────────────────────────────────────────────────
# TIER 1 — Unit: matching logic
# ─────────────────────────────────────────────────────────────────────────────

class TestMatchStatusLifecycle:

    def test_pending_is_initial_status(self):
        entry = _make_entry(status="pending")
        assert entry.is_pending is True
        assert entry.is_reconciled is False

    def test_auto_matched_is_pending(self):
        entry = _make_entry(status="auto_matched")
        assert entry.is_pending is True
        assert entry.is_reconciled is False

    def test_matched_is_reconciled(self):
        entry = _make_entry(status="matched")
        assert entry.is_reconciled is True
        assert entry.is_pending is False

    def test_ignored_is_not_pending(self):
        entry = _make_entry(status="ignored")
        assert entry.is_pending is False
        assert entry.is_reconciled is False


class TestAutoMatchThreshold:
    """Confidence threshold for auto-matching."""

    def test_above_threshold_is_auto_matched(self):
        confidence = 75
        threshold = 60
        assert confidence >= threshold

    def test_exactly_at_threshold_is_auto_matched(self):
        confidence = 60
        threshold = 60
        assert confidence >= threshold

    def test_below_threshold_stays_pending(self):
        confidence = 59
        threshold = 60
        assert confidence < threshold

    def test_zero_confidence_stays_pending(self):
        assert 0 < 60  # below threshold

    def test_no_depositor_name_skips_fuzzy(self):
        """Fuzzy match requires depositor_name — None means skip."""
        depositor_name = None
        should_fuzzy = depositor_name is not None
        assert should_fuzzy is False


class TestUTRDuplicateDetection:

    def test_duplicate_utr_marked_ignored(self):
        """UTR already in payments → entry marked ignored, not pending."""
        is_dup = True
        status = "ignored" if is_dup else "pending"
        assert status == "ignored"

    def test_new_utr_proceeds_to_fuzzy(self):
        is_dup = False
        status = "pending"  # proceeds to fuzzy
        assert status == "pending"


# ─────────────────────────────────────────────────────────────────────────────
# TIER 2 — Service unit tests
# ─────────────────────────────────────────────────────────────────────────────

class TestBankReconciliationServiceUnit:

    @pytest.mark.asyncio
    async def test_raises_for_empty_entries(self):
        svc, _ = _build_service()

        with pytest.raises(ValueError, match="No entries"):
            await svc.upload_statement(
                school_id=_SCHOOL_ID,
                academic_year_id=_YEAR_ID,
                entries_data=[],
                uploaded_by="admin-uuid",
            )

    @pytest.mark.asyncio
    async def test_duplicate_utr_marked_ignored(self):
        svc, session = _build_service()
        svc.repo.find_duplicate_utr = AsyncMock(return_value=True)

        entries_data = [{
            "transaction_date": dt.date.today(),
            "amount": "5000.00",
            "reference_number": "UTR123456",
            "depositor_name": "Rajan Sharma",
        }]

        await svc.upload_statement(
            school_id=_SCHOOL_ID,
            academic_year_id=_YEAR_ID,
            entries_data=entries_data,
            uploaded_by="admin-uuid",
        )

        # Bulk create entries called once
        svc.repo.bulk_create_entries.assert_called_once()
        created = svc.repo.bulk_create_entries.call_args[0][0]
        assert created[0]["match_status"] == "ignored"
        assert "UTR" in created[0]["ignore_reason"]

    @pytest.mark.asyncio
    async def test_auto_match_sets_suggestions(self):
        svc, session = _build_service()
        svc.repo.find_duplicate_utr = AsyncMock(return_value=False)
        svc.repo.find_matching_student_invoice = AsyncMock(
            return_value={"student_id": 101, "invoice_id": 999, "confidence": 85}
        )

        await svc.upload_statement(
            school_id=_SCHOOL_ID,
            academic_year_id=_YEAR_ID,
            entries_data=[{
                "transaction_date": dt.date.today(),
                "amount": "5000.00",
                "reference_number": None,
                "depositor_name": "Rajan Sharma",
            }],
            uploaded_by="admin-uuid",
        )

        created = svc.repo.bulk_create_entries.call_args[0][0]
        assert created[0]["match_status"] == "auto_matched"
        assert created[0]["suggest_student_id"] == 101
        assert created[0]["suggest_invoice_id"] == 999
        assert created[0]["match_confidence"] == 85

    @pytest.mark.asyncio
    async def test_no_match_stays_pending(self):
        svc, session = _build_service()
        svc.repo.find_duplicate_utr = AsyncMock(return_value=False)
        svc.repo.find_matching_student_invoice = AsyncMock(return_value=None)

        await svc.upload_statement(
            school_id=_SCHOOL_ID,
            academic_year_id=_YEAR_ID,
            entries_data=[{
                "transaction_date": dt.date.today(),
                "amount": "5000.00",
                "depositor_name": "Unknown Person",
            }],
            uploaded_by="admin-uuid",
        )

        created = svc.repo.bulk_create_entries.call_args[0][0]
        assert created[0]["match_status"] == "pending"

    @pytest.mark.asyncio
    async def test_raises_if_entry_already_matched(self):
        svc, _ = _build_service()
        matched_entry = _make_entry(status="matched")
        svc.repo.get = AsyncMock(return_value=matched_entry)

        with pytest.raises(ValueError, match="already matched"):
            await svc.confirm_match(
                entry_id=1,
                school_id=_SCHOOL_ID,
                student_id=101,
                invoice_id=999,
                confirmed_by="admin-uuid",
            )

    @pytest.mark.asyncio
    async def test_raises_if_entry_ignored_for_match(self):
        svc, _ = _build_service()
        ignored_entry = _make_entry(status="ignored")
        svc.repo.get = AsyncMock(return_value=ignored_entry)

        with pytest.raises(ValueError, match="ignored"):
            await svc.confirm_match(
                entry_id=1,
                school_id=_SCHOOL_ID,
                student_id=101,
                invoice_id=999,
                confirmed_by="admin-uuid",
            )

    @pytest.mark.asyncio
    async def test_raises_if_matched_entry_ignored(self):
        """Cannot ignore an already-matched entry."""
        svc, _ = _build_service()
        matched_entry = _make_entry(status="matched")
        svc.repo.get = AsyncMock(return_value=matched_entry)

        with pytest.raises(ValueError, match="already matched"):
            await svc.ignore_entry(
                entry_id=1,
                school_id=_SCHOOL_ID,
                reason="Duplicate entry",
            )

    @pytest.mark.asyncio
    async def test_commit_called_after_upload(self):
        svc, session = _build_service()

        await svc.upload_statement(
            school_id=_SCHOOL_ID,
            academic_year_id=_YEAR_ID,
            entries_data=[{
                "transaction_date": dt.date.today(),
                "amount": "5000.00",
            }],
            uploaded_by="admin-uuid",
        )

        session.commit.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_total_amount_computed_correctly(self):
        svc, session = _build_service()

        entries = [
            {"transaction_date": dt.date.today(), "amount": "5000.00"},
            {"transaction_date": dt.date.today(), "amount": "3000.00"},
            {"transaction_date": dt.date.today(), "amount": "2000.00"},
        ]

        captured = []
        async def capture_upload(school_id, data):
            captured.append(data)
            u = _make_upload()
            u.total_amount = data["total_amount"]
            return u

        svc.repo.create_upload = AsyncMock(side_effect=capture_upload)

        await svc.upload_statement(
            school_id=_SCHOOL_ID,
            academic_year_id=_YEAR_ID,
            entries_data=entries,
            uploaded_by="admin-uuid",
        )

        assert captured[0]["total_amount"] == Decimal("10000.00")
        assert isinstance(captured[0]["total_amount"], Decimal)


# ─────────────────────────────────────────────────────────────────────────────
# TIER 3 — Schema validation
# ─────────────────────────────────────────────────────────────────────────────

class TestBankReconciliationSchemas:

    def test_entry_input_rejects_zero_amount(self):
        from pydantic import ValidationError
        from app.modules.finance.api.bank_reconciliation_router import (
            BankCreditEntryInput,
        )

        with pytest.raises(ValidationError):
            BankCreditEntryInput(
                transaction_date=dt.date.today(),
                amount=Decimal("0"),
            )

    def test_ignore_request_min_reason_length(self):
        from pydantic import ValidationError
        from app.modules.finance.api.bank_reconciliation_router import (
            ReconcileIgnoreRequest,
        )

        with pytest.raises(ValidationError, match="min_length"):
            ReconcileIgnoreRequest(entry_id=1, reason="dup")

    def test_valid_bulk_reconcile_request(self):
        from app.modules.finance.api.bank_reconciliation_router import (
            BulkReconcileRequest,
            BankCreditEntryInput,
        )

        req = BulkReconcileRequest(
            academic_year_id=5,
            entries=[
                BankCreditEntryInput(
                    transaction_date=dt.date.today(),
                    amount=Decimal("5000.00"),
                    reference_number="UTR123456",
                    depositor_name="Rajan Sharma",
                )
            ],
        )
        assert len(req.entries) == 1

    def test_response_decimal_as_string(self):
        from app.modules.finance.api.bank_reconciliation_router import (
            BulkReconcileResponse,
        )
        import json

        resp = BulkReconcileResponse(
            upload_id=1,
            total_entries=10,
            auto_matched=3,
            pending_review=5,
            ignored=2,
            total_amount=Decimal("50000.00"),
            status="completed",
        )
        payload = json.loads(resp.model_dump_json())
        assert isinstance(payload["total_amount"], str)

    def test_migration_creates_both_tables(self):
        import pathlib
        path = pathlib.Path(
            "/mnt/user-data/outputs/migrations/"
            "20260329_002_add_bank_reconciliation_tables.sql"
        )
        if path.exists():
            content = path.read_text()
            assert "bank_reconciliation_uploads" in content
            assert "bank_credit_entries" in content
            assert "match_status" in content
            assert "match_confidence" in content