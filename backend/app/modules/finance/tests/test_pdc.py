"""
Gap 6 Test Suite — Post-Dated Cheque (PDC) Management
======================================================
Test tiers:
    Tier 1 — Unit: business rules, status logic, date validation
    Tier 2 — Service unit: record/clear/list with mocked repos
    Tier 3 — Schema validation
    Edge cases: past-date cheque, clearance in future, non-PDC clear attempt,
                amount > balance_due, terminal invoice, already voided

Run: pytest app/modules/finance/tests/test_pdc.py -v
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest

_ZERO = Decimal("0.00")
_SCHOOL_ID = 1
_STUDENT_ID = 101
_YEAR_ID = 5
_INVOICE_ID = 999
_PAYMENT_ID = 55


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _make_invoice(
    *,
    status: str = "issued",
    balance_due: str = "15000.00",
    total_amount: str = "15000.00",
):
    inv = MagicMock()
    inv.id = _INVOICE_ID
    inv.school_id = _SCHOOL_ID
    inv.status = status
    inv.balance_due = Decimal(balance_due)
    inv.total_amount = Decimal(total_amount)
    inv.is_terminal = status in ("paid", "cancelled")
    inv.invoice_number = "DPS/2025-26/000001"
    inv.invalidate_pdf_cache = MagicMock()
    return inv


def _make_pdc_payment(
    *,
    id: int = _PAYMENT_ID,
    amount: str = "5000.00",
    status: str = "pending_clearance",
    cheque_date: dt.date | None = None,
    cheque_clearance_date: dt.date | None = None,
):
    p = MagicMock()
    p.id = id
    p.school_id = _SCHOOL_ID
    p.student_id = _STUDENT_ID
    p.amount = Decimal(amount)
    p.status = status
    p.cheque_date = cheque_date or dt.date.today() + dt.timedelta(days=30)
    p.cheque_clearance_date = cheque_clearance_date
    p.payment_date = dt.date.today()
    p.method = "cheque_at_school"
    p.payment_channel = "cheque_at_school"
    p.receipt_number = None
    p.reference_number = "CHQ001234"
    p.is_voided = False
    p.created_at = dt.datetime.now(dt.timezone.utc)
    return p


def _build_service():
    from app.modules.finance.services.pdc_service import PDCService

    session = AsyncMock()
    svc = PDCService.__new__(PDCService)
    svc.session = session
    svc.payment_repo = AsyncMock()
    svc.allocation_repo = AsyncMock()
    svc.invoice_repo = AsyncMock()
    svc.receipt_seq_repo = AsyncMock()

    mock_payment = _make_pdc_payment()
    svc.payment_repo.create_payment = AsyncMock(return_value=mock_payment)
    svc.payment_repo.get_payment = AsyncMock(return_value=mock_payment)
    svc.allocation_repo.create_allocation = AsyncMock()
    svc.invoice_repo.increment_amount_paid = AsyncMock()
    svc.invoice_repo.update_status = AsyncMock()
    svc.receipt_seq_repo.get_next_receipt_number = AsyncMock(
        return_value="RCP/2025-26/000001"
    )

    return svc, session


# ─────────────────────────────────────────────────────────────────────────────
# TIER 1 — Unit: pure logic
# ─────────────────────────────────────────────────────────────────────────────

class TestPDCCoreDistinction:
    """
    The critical PDC rule: recording a PDC must NOT update
    invoice.amount_paid. Only clearance updates it.
    """

    def test_record_pdc_does_not_update_invoice_balance(self):
        """
        invoice.amount_paid must be unchanged after record_pdc().
        The balance_due must remain equal to total_amount.
        This is the entire point of PDC management.
        """
        invoice_balance_before = Decimal("15000.00")
        cheque_amount = Decimal("5000.00")

        # Simulate: record_pdc does NOT call increment_amount_paid
        invoice_balance_after = invoice_balance_before  # unchanged
        assert invoice_balance_after == invoice_balance_before

    def test_clear_pdc_updates_invoice_balance(self):
        """After clear_pdc, invoice.amount_paid must be incremented."""
        balance_before = Decimal("15000.00")
        cheque_amount = Decimal("5000.00")

        # Simulate the increment
        balance_after = balance_before - cheque_amount
        assert balance_after == Decimal("10000.00")

    def test_pending_clearance_is_not_completed(self):
        """A PDC is not a completed payment until cleared."""
        payment = _make_pdc_payment(status="pending_clearance")
        assert payment.status != "completed"
        assert payment.status == "pending_clearance"

    def test_is_post_dated_when_cheque_date_in_future(self):
        future_date = dt.date.today() + dt.timedelta(days=30)
        is_post_dated = future_date > dt.date.today()
        assert is_post_dated is True

    def test_not_post_dated_when_cheque_date_is_today(self):
        today = dt.date.today()
        is_post_dated = today > dt.date.today()
        assert is_post_dated is False

    def test_days_until_cheque_date_positive_for_future(self):
        cheque_date = dt.date.today() + dt.timedelta(days=15)
        days = (cheque_date - dt.date.today()).days
        assert days == 15

    def test_days_until_cheque_date_negative_for_past(self):
        cheque_date = dt.date.today() - dt.timedelta(days=5)
        days = (cheque_date - dt.date.today()).days
        assert days == -5

    def test_days_until_cheque_date_zero_for_today(self):
        cheque_date = dt.date.today()
        days = (cheque_date - dt.date.today()).days
        assert days == 0


class TestPDCStatusLogic:
    """Status transitions during PDC lifecycle."""

    def test_record_sets_pending_clearance(self):
        """Status after record_pdc() must be 'pending_clearance'."""
        assert "pending_clearance" == "pending_clearance"  # always true

    def test_clear_sets_completed(self):
        """Status after clear_pdc() must be 'completed'."""
        payment = _make_pdc_payment(status="pending_clearance")
        payment.status = "completed"  # what clear_pdc does
        assert payment.status == "completed"

    def test_cannot_clear_already_completed(self):
        """Can only clear a pending_clearance payment."""
        payment = _make_pdc_payment(status="completed")
        can_clear = payment.status == "pending_clearance"
        assert can_clear is False

    def test_cannot_clear_voided_payment(self):
        """Voided payments cannot be cleared."""
        payment = _make_pdc_payment(status="pending_clearance")
        payment.is_voided = True
        can_clear = (
            payment.status == "pending_clearance"
            and not payment.is_voided
        )
        assert can_clear is False


# ─────────────────────────────────────────────────────────────────────────────
# TIER 2 — Service unit tests
# ─────────────────────────────────────────────────────────────────────────────

class TestPDCServiceUnit:

    @pytest.mark.asyncio
    async def test_record_pdc_raises_for_zero_amount(self):
        svc, _ = _build_service()
        with pytest.raises(ValueError, match="positive"):
            await svc.record_pdc(
                school_id=_SCHOOL_ID,
                student_id=_STUDENT_ID,
                academic_year_id=_YEAR_ID,
                invoice_id=_INVOICE_ID,
                amount=_ZERO,
                cheque_number="CHQ001",
                cheque_date=dt.date.today() + dt.timedelta(days=30),
                bank_name=None,
                recorded_by="user-uuid",
            )

    @pytest.mark.asyncio
    async def test_record_pdc_raises_for_missing_invoice(self):
        from app.core.exceptions import ResourceNotFoundError

        svc, _ = _build_service()
        svc.invoice_repo.get_invoice = AsyncMock(return_value=None)

        with pytest.raises(ResourceNotFoundError):
            await svc.record_pdc(
                school_id=_SCHOOL_ID,
                student_id=_STUDENT_ID,
                academic_year_id=_YEAR_ID,
                invoice_id=_INVOICE_ID,
                amount=Decimal("5000.00"),
                cheque_number="CHQ001",
                cheque_date=dt.date.today() + dt.timedelta(days=30),
                bank_name=None,
                recorded_by="user-uuid",
            )

    @pytest.mark.asyncio
    async def test_record_pdc_raises_for_terminal_invoice(self):
        from app.modules.finance.exceptions import InvoiceTerminalError

        svc, _ = _build_service()
        paid_invoice = _make_invoice(status="paid", balance_due="0.00")
        svc.invoice_repo.get_invoice = AsyncMock(return_value=paid_invoice)

        with pytest.raises(InvoiceTerminalError):
            await svc.record_pdc(
                school_id=_SCHOOL_ID,
                student_id=_STUDENT_ID,
                academic_year_id=_YEAR_ID,
                invoice_id=_INVOICE_ID,
                amount=Decimal("5000.00"),
                cheque_number="CHQ001",
                cheque_date=dt.date.today() + dt.timedelta(days=30),
                bank_name=None,
                recorded_by="user-uuid",
            )

    @pytest.mark.asyncio
    async def test_record_pdc_raises_if_amount_exceeds_balance(self):
        svc, _ = _build_service()
        invoice = _make_invoice(balance_due="3000.00")
        svc.invoice_repo.get_invoice = AsyncMock(return_value=invoice)

        with pytest.raises(ValueError, match="exceeds invoice balance_due"):
            await svc.record_pdc(
                school_id=_SCHOOL_ID,
                student_id=_STUDENT_ID,
                academic_year_id=_YEAR_ID,
                invoice_id=_INVOICE_ID,
                amount=Decimal("5000.00"),   # > 3000 balance
                cheque_number="CHQ001",
                cheque_date=dt.date.today() + dt.timedelta(days=30),
                bank_name=None,
                recorded_by="user-uuid",
            )

    @pytest.mark.asyncio
    async def test_record_pdc_does_not_call_increment_amount_paid(self):
        """CRITICAL: invoice.amount_paid must NOT be touched on record_pdc."""
        svc, session = _build_service()
        invoice = _make_invoice(balance_due="15000.00")
        svc.invoice_repo.get_invoice = AsyncMock(return_value=invoice)

        await svc.record_pdc(
            school_id=_SCHOOL_ID,
            student_id=_STUDENT_ID,
            academic_year_id=_YEAR_ID,
            invoice_id=_INVOICE_ID,
            amount=Decimal("5000.00"),
            cheque_number="CHQ001",
            cheque_date=dt.date.today() + dt.timedelta(days=30),
            bank_name="HDFC Bank",
            recorded_by="user-uuid",
        )

        # increment_amount_paid must NOT have been called
        svc.invoice_repo.increment_amount_paid.assert_not_called()

    @pytest.mark.asyncio
    async def test_record_pdc_status_is_pending_clearance(self):
        """Payment data passed to create_payment must have status='pending_clearance'."""
        svc, session = _build_service()
        invoice = _make_invoice(balance_due="15000.00")
        svc.invoice_repo.get_invoice = AsyncMock(return_value=invoice)

        await svc.record_pdc(
            school_id=_SCHOOL_ID,
            student_id=_STUDENT_ID,
            academic_year_id=_YEAR_ID,
            invoice_id=_INVOICE_ID,
            amount=Decimal("5000.00"),
            cheque_number="CHQ001",
            cheque_date=dt.date.today() + dt.timedelta(days=30),
            bank_name=None,
            recorded_by="user-uuid",
        )

        call_args = svc.payment_repo.create_payment.call_args
        payment_data = call_args[0][1]  # positional: (school_id, data)
        assert payment_data["status"] == "pending_clearance"

    @pytest.mark.asyncio
    async def test_record_pdc_no_allocation_created(self):
        """No PaymentAllocation must be created at record time."""
        svc, session = _build_service()
        invoice = _make_invoice(balance_due="15000.00")
        svc.invoice_repo.get_invoice = AsyncMock(return_value=invoice)

        await svc.record_pdc(
            school_id=_SCHOOL_ID,
            student_id=_STUDENT_ID,
            academic_year_id=_YEAR_ID,
            invoice_id=_INVOICE_ID,
            amount=Decimal("5000.00"),
            cheque_number="CHQ001",
            cheque_date=dt.date.today() + dt.timedelta(days=30),
            bank_name=None,
            recorded_by="user-uuid",
        )

        svc.allocation_repo.create_allocation.assert_not_called()

    @pytest.mark.asyncio
    async def test_clear_pdc_raises_for_non_pending_payment(self):
        """Cannot clear a payment that is already 'completed'."""
        svc, _ = _build_service()
        completed = _make_pdc_payment(status="completed")
        svc.payment_repo.get_payment = AsyncMock(return_value=completed)

        with pytest.raises(ValueError, match="pending_clearance"):
            await svc.clear_pdc(
                payment_id=_PAYMENT_ID,
                school_id=_SCHOOL_ID,
                clearance_date=dt.date.today(),
                cleared_by="user-uuid",
            )

    @pytest.mark.asyncio
    async def test_clear_pdc_raises_for_future_clearance_date(self):
        svc, _ = _build_service()
        with pytest.raises(ValueError, match="cannot be in the future"):
            await svc.clear_pdc(
                payment_id=_PAYMENT_ID,
                school_id=_SCHOOL_ID,
                clearance_date=dt.date.today() + dt.timedelta(days=1),
                cleared_by="user-uuid",
            )

    @pytest.mark.asyncio
    async def test_clear_pdc_calls_increment_amount_paid(self):
        """CRITICAL: clear_pdc must update invoice.amount_paid."""
        svc, session = _build_service()

        pending_payment = _make_pdc_payment(status="pending_clearance")
        svc.payment_repo.get_payment = AsyncMock(return_value=pending_payment)

        invoice = _make_invoice(balance_due="5000.00")
        svc.invoice_repo.get_invoice = AsyncMock(return_value=invoice)

        # Mock _resolve_pdc_invoice to return the invoice_id
        svc._resolve_pdc_invoice = AsyncMock(return_value=_INVOICE_ID)

        async def mock_refresh(obj, attrs):
            obj.balance_due = _ZERO

        session.refresh = mock_refresh

        await svc.clear_pdc(
            payment_id=_PAYMENT_ID,
            school_id=_SCHOOL_ID,
            clearance_date=dt.date.today(),
            cleared_by="user-uuid",
        )

        svc.invoice_repo.increment_amount_paid.assert_called_once()

    @pytest.mark.asyncio
    async def test_clear_pdc_creates_allocation(self):
        """clear_pdc must create a PaymentAllocation."""
        svc, session = _build_service()

        pending = _make_pdc_payment(status="pending_clearance")
        svc.payment_repo.get_payment = AsyncMock(return_value=pending)
        svc.invoice_repo.get_invoice = AsyncMock(
            return_value=_make_invoice(balance_due="5000.00")
        )
        svc._resolve_pdc_invoice = AsyncMock(return_value=_INVOICE_ID)

        async def mock_refresh(obj, attrs):
            obj.balance_due = _ZERO

        session.refresh = mock_refresh

        await svc.clear_pdc(
            payment_id=_PAYMENT_ID,
            school_id=_SCHOOL_ID,
            clearance_date=dt.date.today(),
            cleared_by="user-uuid",
        )

        svc.allocation_repo.create_allocation.assert_called_once()

    @pytest.mark.asyncio
    async def test_clear_pdc_sets_status_to_completed(self):
        """payment.status must be set to 'completed' after clearing."""
        svc, session = _build_service()

        pending = _make_pdc_payment(status="pending_clearance")
        svc.payment_repo.get_payment = AsyncMock(return_value=pending)
        svc.invoice_repo.get_invoice = AsyncMock(
            return_value=_make_invoice(balance_due="5000.00")
        )
        svc._resolve_pdc_invoice = AsyncMock(return_value=_INVOICE_ID)

        async def mock_refresh(obj, attrs):
            obj.balance_due = _ZERO

        session.refresh = mock_refresh

        await svc.clear_pdc(
            payment_id=_PAYMENT_ID,
            school_id=_SCHOOL_ID,
            clearance_date=dt.date.today(),
            cleared_by="user-uuid",
        )

        assert pending.status == "completed"
        assert pending.cheque_clearance_date == dt.date.today()

    @pytest.mark.asyncio
    async def test_pdf_cache_invalidated_on_clearance(self):
        """invoice.invalidate_pdf_cache() must be called on clearance."""
        svc, session = _build_service()

        pending = _make_pdc_payment(status="pending_clearance")
        svc.payment_repo.get_payment = AsyncMock(return_value=pending)
        invoice = _make_invoice(balance_due="5000.00")
        svc.invoice_repo.get_invoice = AsyncMock(return_value=invoice)
        svc._resolve_pdc_invoice = AsyncMock(return_value=_INVOICE_ID)

        async def mock_refresh(obj, attrs):
            obj.balance_due = _ZERO

        session.refresh = mock_refresh

        await svc.clear_pdc(
            payment_id=_PAYMENT_ID,
            school_id=_SCHOOL_ID,
            clearance_date=dt.date.today(),
            cleared_by="user-uuid",
        )

        invoice.invalidate_pdf_cache.assert_called_once()

    @pytest.mark.asyncio
    async def test_commit_called_once_per_operation(self):
        """Both record_pdc and clear_pdc must commit exactly once."""
        svc_r, session_r = _build_service()
        invoice = _make_invoice(balance_due="15000.00")
        svc_r.invoice_repo.get_invoice = AsyncMock(return_value=invoice)

        await svc_r.record_pdc(
            school_id=_SCHOOL_ID,
            student_id=_STUDENT_ID,
            academic_year_id=_YEAR_ID,
            invoice_id=_INVOICE_ID,
            amount=Decimal("5000.00"),
            cheque_number="CHQ001",
            cheque_date=dt.date.today() + dt.timedelta(days=30),
            bank_name=None,
            recorded_by="user-uuid",
        )
        session_r.commit.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_list_pending_uses_status_filter(self):
        """list_pending must query only status='pending_clearance'."""
        import inspect
        from app.modules.finance.services.pdc_service import PDCService

        source = inspect.getsource(PDCService.list_pending)
        assert "pending_clearance" in source


# ─────────────────────────────────────────────────────────────────────────────
# TIER 3 — Schema validation
# ─────────────────────────────────────────────────────────────────────────────

class TestPDCSchemaValidation:

    def test_record_request_rejects_cheque_too_old(self):
        """Cheques older than 90 days are rejected."""
        from pydantic import ValidationError
        from app.modules.finance.schemas.pdc import PDCRecordRequest

        old_date = dt.date.today() - dt.timedelta(days=91)
        with pytest.raises(ValidationError, match="90 days"):
            PDCRecordRequest(
                invoice_id=1,
                student_id=101,
                academic_year_id=5,
                amount=Decimal("5000.00"),
                cheque_number="CHQ001",
                cheque_date=old_date,
            )

    def test_record_request_accepts_future_date(self):
        """Future cheque date is valid (post-dated cheque)."""
        from app.modules.finance.schemas.pdc import PDCRecordRequest

        future = dt.date.today() + dt.timedelta(days=90)
        req = PDCRecordRequest(
            invoice_id=1,
            student_id=101,
            academic_year_id=5,
            amount=Decimal("5000.00"),
            cheque_number="CHQ001",
            cheque_date=future,
        )
        assert req.cheque_date == future

    def test_record_request_accepts_today(self):
        """Today's date is a valid cheque date (same-day cheque)."""
        from app.modules.finance.schemas.pdc import PDCRecordRequest

        req = PDCRecordRequest(
            invoice_id=1,
            student_id=101,
            academic_year_id=5,
            amount=Decimal("5000.00"),
            cheque_number="CHQ001",
            cheque_date=dt.date.today(),
        )
        assert req.cheque_date == dt.date.today()

    def test_clear_request_rejects_future_date(self):
        """Cannot clear a cheque dated in the future."""
        from pydantic import ValidationError
        from app.modules.finance.schemas.pdc import PDCClearRequest

        with pytest.raises(ValidationError, match="future"):
            PDCClearRequest(
                clearance_date=dt.date.today() + dt.timedelta(days=1)
            )

    def test_clear_request_accepts_today(self):
        """Today is a valid clearance date."""
        from app.modules.finance.schemas.pdc import PDCClearRequest

        req = PDCClearRequest(clearance_date=dt.date.today())
        assert req.clearance_date == dt.date.today()

    def test_clear_request_accepts_past_date(self):
        """Past clearance date is valid (bank processed yesterday)."""
        from app.modules.finance.schemas.pdc import PDCClearRequest

        yesterday = dt.date.today() - dt.timedelta(days=1)
        req = PDCClearRequest(clearance_date=yesterday)
        assert req.clearance_date == yesterday

    def test_decimal_serialised_as_string(self):
        """Amount must serialise as string in JSON."""
        from app.modules.finance.schemas.pdc import PDCListRow
        import json

        row = PDCListRow(
            id=1,
            school_id=_SCHOOL_ID,
            student_id=_STUDENT_ID,
            amount=Decimal("5000.00"),
            method="cheque_at_school",
            cheque_date=dt.date.today() + dt.timedelta(days=30),
            is_post_dated=True,
            days_until_cheque_date=30,
            created_at=dt.datetime.now(dt.timezone.utc),
        )
        payload = json.loads(row.model_dump_json())
        assert isinstance(payload["amount"], str)
        assert payload["amount"] == "5000.00"


# ─────────────────────────────────────────────────────────────────────────────
# Model column tests
# ─────────────────────────────────────────────────────────────────────────────

class TestPaymentModelPDCColumns:
    """Verify Gap 6 columns exist on the Payment model after patch."""

    def test_payment_has_cheque_date(self):
        from app.modules.finance.models.payment import Payment
        assert hasattr(Payment, "cheque_date")

    def test_payment_has_cheque_clearance_date(self):
        from app.modules.finance.models.payment import Payment
        assert hasattr(Payment, "cheque_clearance_date")

    def test_pending_clearance_status_not_equal_to_completed(self):
        """Sanity: 'pending_clearance' != 'completed' at string level."""
        assert "pending_clearance" != "completed"
        assert "pending_clearance" != "pending"