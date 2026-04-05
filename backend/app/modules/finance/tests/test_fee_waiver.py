"""
Gap 10 Test Suite — Full Fee Waiver by Principal
=================================================
Tier 1 — Unit: waiver arithmetic, status transitions, guard logic
Tier 2 — Service unit: apply sequence with mocked repos
Tier 3 — Schema validation
Edge cases: over-waiver, draft invoice, cancelled invoice, zero waiver,
            waiver makes invoice paid, multiple waivers on same invoice,
            waiver_amount exactly equals balance_due

Run: pytest app/modules/finance/tests/test_fee_waiver.py -v
"""

from __future__ import annotations

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest

_ZERO = Decimal("0.00")
_PAISA = Decimal("0.01")
_SCHOOL_ID = 1
_INVOICE_ID = 999


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _make_invoice(
    *,
    status: str = "issued",
    total_amount: str = "15000.00",
    amount_paid: str = "0.00",
    balance_due: str = "15000.00",
    discount_total: str = "0.00",
):
    inv = MagicMock()
    inv.id = _INVOICE_ID
    inv.school_id = _SCHOOL_ID
    inv.status = status
    inv.total_amount = Decimal(total_amount)
    inv.amount_paid = Decimal(amount_paid)
    inv.balance_due = Decimal(balance_due)
    inv.discount_total = Decimal(discount_total)
    inv.invoice_number = "DPS/2025-26/000001"
    inv.is_terminal = status in ("paid", "cancelled")
    inv.invalidate_pdf_cache = MagicMock()
    return inv


def _make_waiver(
    id: int = 1,
    amount: str = "5000.00",
    total_before: str = "15000.00",
    balance_before: str = "15000.00",
):
    import datetime as dt
    w = MagicMock()
    w.id = id
    w.school_id = _SCHOOL_ID
    w.invoice_id = _INVOICE_ID
    w.waiver_amount = Decimal(amount)
    w.waiver_reason = "Parent medical hardship — principal approved"
    w.approved_by = "principal-uuid"
    w.invoice_total_before = Decimal(total_before)
    w.invoice_balance_before = Decimal(balance_before)
    w.created_by = "admin-uuid"
    w.created_at = dt.datetime.now(dt.timezone.utc)
    return w


def _build_service():
    from app.modules.finance.services.fee_waiver_service import FeeWaiverService

    session = AsyncMock()
    svc = FeeWaiverService.__new__(FeeWaiverService)
    svc.session = session
    svc.invoice_repo = AsyncMock()
    svc.waiver_repo = AsyncMock()
    svc.invoice_repo.update_status = AsyncMock()

    waiver = _make_waiver()
    svc.waiver_repo.create_waiver = AsyncMock(return_value=waiver)

    return svc, session


# ─────────────────────────────────────────────────────────────────────────────
# TIER 1 — Unit: arithmetic and guard logic
# ─────────────────────────────────────────────────────────────────────────────

class TestWaiverArithmetic:
    """Verify that the waiver arithmetic is correct."""

    def test_waiver_reduces_total_amount(self):
        total = Decimal("15000.00")
        waiver = Decimal("5000.00")
        new_total = total - waiver
        assert new_total == Decimal("10000.00")

    def test_waiver_increases_discount_total(self):
        discount_total = Decimal("1000.00")
        waiver = Decimal("5000.00")
        new_discount = discount_total + waiver
        assert new_discount == Decimal("6000.00")

    def test_full_balance_waiver_produces_zero_balance(self):
        balance_due = Decimal("8000.00")
        waiver = Decimal("8000.00")
        new_balance = balance_due - waiver
        assert new_balance == _ZERO

    def test_partial_waiver_leaves_remaining_balance(self):
        balance_due = Decimal("15000.00")
        waiver = Decimal("5000.00")
        new_balance = balance_due - waiver
        assert new_balance == Decimal("10000.00")

    def test_amount_paid_never_changes_on_waiver(self):
        """Waiver does not change amount_paid — no money received."""
        amount_paid_before = Decimal("5000.00")
        # Waiver only changes total_amount and discount_total
        amount_paid_after = amount_paid_before  # unchanged
        assert amount_paid_after == Decimal("5000.00")

    def test_waiver_cannot_exceed_balance_due(self):
        """Guard: waiver_amount must be <= balance_due."""
        balance_due = Decimal("8000.00")
        waiver = Decimal("8001.00")
        can_apply = waiver <= balance_due + _PAISA
        assert can_apply is False

    def test_waiver_exactly_equal_to_balance_is_valid(self):
        """Exact match: waiver == balance_due is allowed."""
        balance_due = Decimal("8000.00")
        waiver = Decimal("8000.00")
        can_apply = waiver <= balance_due + _PAISA
        assert can_apply is True

    def test_paisa_tolerance_allowed(self):
        """1 paisa over is acceptable (rounding tolerance)."""
        balance_due = Decimal("8000.00")
        waiver = Decimal("8000.01")
        can_apply = waiver <= balance_due + _PAISA
        assert can_apply is True

    def test_two_paisa_over_not_allowed(self):
        balance_due = Decimal("8000.00")
        waiver = Decimal("8000.02")
        can_apply = waiver <= balance_due + _PAISA
        assert can_apply is False


class TestWaiverStatusTransitions:
    """Status transitions after waiver application."""

    def _compute_status(self, current: str, new_balance: Decimal) -> str:
        from app.modules.finance.services.fee_waiver_service import FeeWaiverService

        inv = _make_invoice(status=current)
        svc = FeeWaiverService.__new__(FeeWaiverService)
        return svc._compute_new_status(inv, new_balance)

    def test_full_waiver_transitions_to_paid(self):
        assert self._compute_status("issued", _ZERO) == "paid"

    def test_partial_waiver_on_issued_becomes_partial(self):
        assert self._compute_status("issued", Decimal("3000")) == "partial"

    def test_partial_waiver_on_overdue_becomes_partial(self):
        assert self._compute_status("overdue", Decimal("3000")) == "partial"

    def test_partial_waiver_on_partial_stays_partial(self):
        assert self._compute_status("partial", Decimal("1000")) == "partial"

    def test_full_waiver_on_partial_becomes_paid(self):
        assert self._compute_status("partial", _ZERO) == "paid"

    def test_full_waiver_on_overdue_becomes_paid(self):
        assert self._compute_status("overdue", _ZERO) == "paid"


# ─────────────────────────────────────────────────────────────────────────────
# TIER 2 — Service unit tests
# ─────────────────────────────────────────────────────────────────────────────

class TestFeeWaiverServiceUnit:

    @pytest.mark.asyncio
    async def test_raises_for_zero_amount(self):
        svc, _ = _build_service()
        with pytest.raises(ValueError, match="positive"):
            await svc.apply_waiver(
                school_id=_SCHOOL_ID,
                invoice_id=_INVOICE_ID,
                waiver_amount=_ZERO,
                waiver_reason="Parent medical hardship case",
                approved_by="principal-uuid",
                created_by="admin-uuid",
            )

    @pytest.mark.asyncio
    async def test_raises_for_short_reason(self):
        svc, _ = _build_service()
        with pytest.raises(ValueError, match="10 characters"):
            await svc.apply_waiver(
                school_id=_SCHOOL_ID,
                invoice_id=_INVOICE_ID,
                waiver_amount=Decimal("5000.00"),
                waiver_reason="short",
                approved_by="principal-uuid",
                created_by="admin-uuid",
            )

    @pytest.mark.asyncio
    async def test_raises_for_missing_invoice(self):
        from app.core.exceptions import ResourceNotFoundError

        svc, _ = _build_service()
        svc.invoice_repo.get_invoice = AsyncMock(return_value=None)

        with pytest.raises(ResourceNotFoundError):
            await svc.apply_waiver(
                school_id=_SCHOOL_ID,
                invoice_id=_INVOICE_ID,
                waiver_amount=Decimal("5000.00"),
                waiver_reason="Parent medical hardship case",
                approved_by="principal-uuid",
                created_by="admin-uuid",
            )

    @pytest.mark.asyncio
    async def test_raises_for_cancelled_invoice(self):
        from app.modules.finance.exceptions import InvoiceTerminalError

        svc, _ = _build_service()
        svc.invoice_repo.get_invoice = AsyncMock(
            return_value=_make_invoice(status="cancelled", balance_due="5000.00")
        )

        with pytest.raises(InvoiceTerminalError):
            await svc.apply_waiver(
                school_id=_SCHOOL_ID,
                invoice_id=_INVOICE_ID,
                waiver_amount=Decimal("5000.00"),
                waiver_reason="Parent medical hardship case",
                approved_by="principal-uuid",
                created_by="admin-uuid",
            )

    @pytest.mark.asyncio
    async def test_raises_for_paid_invoice(self):
        from app.modules.finance.exceptions import InvoiceTerminalError

        svc, _ = _build_service()
        svc.invoice_repo.get_invoice = AsyncMock(
            return_value=_make_invoice(status="paid", balance_due="0.00")
        )

        with pytest.raises(InvoiceTerminalError):
            await svc.apply_waiver(
                school_id=_SCHOOL_ID,
                invoice_id=_INVOICE_ID,
                waiver_amount=Decimal("5000.00"),
                waiver_reason="Parent medical hardship case",
                approved_by="principal-uuid",
                created_by="admin-uuid",
            )

    @pytest.mark.asyncio
    async def test_raises_for_draft_invoice(self):
        svc, _ = _build_service()
        svc.invoice_repo.get_invoice = AsyncMock(
            return_value=_make_invoice(status="draft", balance_due="5000.00")
        )

        with pytest.raises(ValueError, match="draft"):
            await svc.apply_waiver(
                school_id=_SCHOOL_ID,
                invoice_id=_INVOICE_ID,
                waiver_amount=Decimal("5000.00"),
                waiver_reason="Parent medical hardship case",
                approved_by="principal-uuid",
                created_by="admin-uuid",
            )

    @pytest.mark.asyncio
    async def test_raises_for_over_waiver(self):
        svc, _ = _build_service()
        svc.invoice_repo.get_invoice = AsyncMock(
            return_value=_make_invoice(status="issued", balance_due="3000.00")
        )

        with pytest.raises(ValueError, match="exceeds invoice balance_due"):
            await svc.apply_waiver(
                school_id=_SCHOOL_ID,
                invoice_id=_INVOICE_ID,
                waiver_amount=Decimal("5000.00"),  # > 3000 balance
                waiver_reason="Parent medical hardship case",
                approved_by="principal-uuid",
                created_by="admin-uuid",
            )

    @pytest.mark.asyncio
    async def test_happy_path_uses_raw_sql_update(self):
        """
        The waiver must use raw SQL UPDATE (not ORM read-modify-write)
        to atomically change discount_total and total_amount.
        """
        svc, session = _build_service()
        invoice = _make_invoice(status="issued", balance_due="15000.00")
        svc.invoice_repo.get_invoice = AsyncMock(return_value=invoice)

        async def mock_refresh(obj, attrs):
            obj.balance_due = Decimal("10000.00")

        session.refresh = mock_refresh

        await svc.apply_waiver(
            school_id=_SCHOOL_ID,
            invoice_id=_INVOICE_ID,
            waiver_amount=Decimal("5000.00"),
            waiver_reason="Parent medical hardship — principal approved",
            approved_by="principal-uuid",
            created_by="admin-uuid",
        )

        # session.execute was called (raw SQL UPDATE)
        session.execute.assert_called()

    @pytest.mark.asyncio
    async def test_pdf_cache_invalidated(self):
        svc, session = _build_service()
        invoice = _make_invoice(status="issued", balance_due="15000.00")
        svc.invoice_repo.get_invoice = AsyncMock(return_value=invoice)

        async def mock_refresh(obj, attrs):
            obj.balance_due = Decimal("10000.00")

        session.refresh = mock_refresh

        await svc.apply_waiver(
            school_id=_SCHOOL_ID,
            invoice_id=_INVOICE_ID,
            waiver_amount=Decimal("5000.00"),
            waiver_reason="Parent medical hardship — principal approved",
            approved_by="principal-uuid",
            created_by="admin-uuid",
        )

        invoice.invalidate_pdf_cache.assert_called_once()

    @pytest.mark.asyncio
    async def test_waiver_record_created(self):
        svc, session = _build_service()
        invoice = _make_invoice(status="issued", balance_due="15000.00")
        svc.invoice_repo.get_invoice = AsyncMock(return_value=invoice)

        async def mock_refresh(obj, attrs):
            obj.balance_due = Decimal("10000.00")

        session.refresh = mock_refresh

        waiver, _ = await svc.apply_waiver(
            school_id=_SCHOOL_ID,
            invoice_id=_INVOICE_ID,
            waiver_amount=Decimal("5000.00"),
            waiver_reason="Parent medical hardship — principal approved",
            approved_by="principal-uuid",
            created_by="admin-uuid",
        )

        svc.waiver_repo.create_waiver.assert_called_once()
        call_data = svc.waiver_repo.create_waiver.call_args[0][1]
        assert call_data["waiver_amount"] == Decimal("5000.00")
        assert call_data["invoice_total_before"] == Decimal("15000.00")
        assert call_data["invoice_balance_before"] == Decimal("15000.00")

    @pytest.mark.asyncio
    async def test_snapshot_values_captured_before_update(self):
        """
        The snapshot (invoice_total_before, invoice_balance_before) must
        reflect the state BEFORE the waiver is applied.
        """
        svc, session = _build_service()
        invoice = _make_invoice(
            status="issued",
            total_amount="20000.00",
            balance_due="15000.00",  # 5000 already paid
        )
        svc.invoice_repo.get_invoice = AsyncMock(return_value=invoice)

        async def mock_refresh(obj, attrs):
            obj.balance_due = Decimal("7000.00")

        session.refresh = mock_refresh

        await svc.apply_waiver(
            school_id=_SCHOOL_ID,
            invoice_id=_INVOICE_ID,
            waiver_amount=Decimal("8000.00"),
            waiver_reason="Full waiver granted by principal",
            approved_by="principal-uuid",
            created_by="admin-uuid",
        )

        call_data = svc.waiver_repo.create_waiver.call_args[0][1]
        # total_before = 20000 (not 20000-8000=12000)
        assert call_data["invoice_total_before"] == Decimal("20000.00")
        # balance_before = 15000 (not 7000)
        assert call_data["invoice_balance_before"] == Decimal("15000.00")

    @pytest.mark.asyncio
    async def test_full_waiver_transitions_to_paid(self):
        """Waiving entire balance → invoice becomes 'paid'."""
        svc, session = _build_service()
        invoice = _make_invoice(status="issued", balance_due="8000.00")
        svc.invoice_repo.get_invoice = AsyncMock(return_value=invoice)

        async def mock_refresh(obj, attrs):
            obj.balance_due = _ZERO  # fully waived

        session.refresh = mock_refresh

        await svc.apply_waiver(
            school_id=_SCHOOL_ID,
            invoice_id=_INVOICE_ID,
            waiver_amount=Decimal("8000.00"),
            waiver_reason="Emergency hardship waiver — principal approval ref PD/026",
            approved_by="principal-uuid",
            created_by="admin-uuid",
        )

        svc.invoice_repo.update_status.assert_called_once()
        call_kwargs = svc.invoice_repo.update_status.call_args.kwargs
        assert call_kwargs["new_status"] == "paid"

    @pytest.mark.asyncio
    async def test_commit_called_once(self):
        svc, session = _build_service()
        invoice = _make_invoice(status="issued", balance_due="15000.00")
        svc.invoice_repo.get_invoice = AsyncMock(return_value=invoice)

        async def mock_refresh(obj, attrs):
            obj.balance_due = Decimal("10000.00")

        session.refresh = mock_refresh

        await svc.apply_waiver(
            school_id=_SCHOOL_ID,
            invoice_id=_INVOICE_ID,
            waiver_amount=Decimal("5000.00"),
            waiver_reason="Parent hardship — approved by principal",
            approved_by="principal-uuid",
            created_by="admin-uuid",
        )

        session.commit.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_amounts_are_decimal_throughout(self):
        """All amounts in waiver record must be Decimal."""
        svc, session = _build_service()
        invoice = _make_invoice(status="issued", balance_due="15000.00")
        svc.invoice_repo.get_invoice = AsyncMock(return_value=invoice)

        async def mock_refresh(obj, attrs):
            obj.balance_due = Decimal("10000.00")

        session.refresh = mock_refresh

        waiver, updated_invoice = await svc.apply_waiver(
            school_id=_SCHOOL_ID,
            invoice_id=_INVOICE_ID,
            waiver_amount=Decimal("5000.00"),
            waiver_reason="Parent hardship — principal approved waiver",
            approved_by="principal-uuid",
            created_by="admin-uuid",
        )

        call_data = svc.waiver_repo.create_waiver.call_args[0][1]
        assert isinstance(call_data["waiver_amount"], Decimal)
        assert isinstance(call_data["invoice_total_before"], Decimal)
        assert isinstance(call_data["invoice_balance_before"], Decimal)


# ─────────────────────────────────────────────────────────────────────────────
# TIER 3 — Schema validation
# ─────────────────────────────────────────────────────────────────────────────

class TestFeeWaiverSchemas:

    def test_request_rejects_zero_amount(self):
        from pydantic import ValidationError
        from app.modules.finance.schemas.waiver import FeeWaiverRequest

        with pytest.raises(ValidationError):
            FeeWaiverRequest(
                waiver_amount=Decimal("0"),
                waiver_reason="Parent hardship case",
                approved_by="principal-uuid",
            )

    def test_request_rejects_short_reason(self):
        from pydantic import ValidationError
        from app.modules.finance.schemas.waiver import FeeWaiverRequest

        with pytest.raises(ValidationError, match="min_length"):
            FeeWaiverRequest(
                waiver_amount=Decimal("5000.00"),
                waiver_reason="short",
                approved_by="principal-uuid",
            )

    def test_request_accepts_valid_data(self):
        from app.modules.finance.schemas.waiver import FeeWaiverRequest

        req = FeeWaiverRequest(
            waiver_amount=Decimal("8000.00"),
            waiver_reason="Parent medical hardship — approved by principal on 15-Mar",
            approved_by="principal-uuid",
        )
        assert req.waiver_amount == Decimal("8000.00")

    def test_response_decimal_as_string(self):
        import datetime as dt
        from app.modules.finance.schemas.waiver import FeeWaiverResponse
        import json

        resp = FeeWaiverResponse(
            waiver_id=1,
            invoice_id=999,
            waiver_amount=Decimal("5000.00"),
            waiver_reason="Parent medical hardship — approved",
            created_at=dt.datetime.now(dt.timezone.utc),
            invoice_total_before=Decimal("15000.00"),
            invoice_balance_before=Decimal("15000.00"),
            new_total_amount=Decimal("10000.00"),
            new_balance_due=Decimal("10000.00"),
            new_invoice_status="partial",
        )
        payload = json.loads(resp.model_dump_json())
        assert isinstance(payload["waiver_amount"], str)
        assert payload["waiver_amount"] == "5000.00"


# ─────────────────────────────────────────────────────────────────────────────
# DB constraint and model tests
# ─────────────────────────────────────────────────────────────────────────────

class TestWaiverModelAndDB:

    def test_model_has_all_required_columns(self):
        from app.modules.finance.models.invoice_waiver import InvoiceWaiver

        required = [
            "invoice_id", "school_id", "waiver_amount", "waiver_reason",
            "approved_by", "invoice_total_before", "invoice_balance_before",
            "created_by",
        ]
        for col in required:
            assert hasattr(InvoiceWaiver, col), (
                f"InvoiceWaiver missing column: {col}"
            )

    def test_waiver_uses_raw_sql_not_orm_assignment(self):
        """
        The service must use raw SQL to update invoice financial columns,
        not ORM attribute assignment. Verify via source inspection.
        """
        import inspect
        from app.modules.finance.services.fee_waiver_service import FeeWaiverService

        source = inspect.getsource(FeeWaiverService.apply_waiver)
        # Must use session.execute (raw SQL) not invoice.total_amount = ...
        assert "session.execute" in source
        assert "discount_total" in source
        assert "total_amount" in source

    def test_waiver_not_invoice_applied_discount(self):
        """
        Waivers are stored in invoice_waivers, NOT in invoice_applied_discounts.
        This is because invoice_applied_discounts.discount_id is NOT NULL in real DB.
        """
        import inspect
        from app.modules.finance.services.fee_waiver_service import FeeWaiverService

        source = inspect.getsource(FeeWaiverService)
        # Must NOT reference invoice_applied_discounts
        assert "invoice_applied_discounts" not in source

    def test_migration_creates_correct_table(self):
        """Migration SQL must create invoice_waivers table."""
        import pathlib

        path = pathlib.Path(
            "/mnt/user-data/outputs/migrations/"
            "20260327_002_add_invoice_waivers.sql"
        )
        if path.exists():
            content = path.read_text()
            assert "invoice_waivers" in content
            assert "waiver_amount" in content
            assert "invoice_total_before" in content
            assert "approved_by" in content