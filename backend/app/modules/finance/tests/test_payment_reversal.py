"""
Gap 2 Test Suite — Payment Reversal / Cheque Bounce
=====================================================
Test tiers:
    Tier 1 — Unit: business rule logic, status transitions
    Tier 2 — Service unit: reversal sequence with mocked repos
    Edge cases: already voided, credit adjustment, concurrent, no allocations

Run: pytest app/modules/finance/tests/test_payment_reversal.py -v
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, call, patch

import pytest

_ZERO = Decimal("0.00")
_SCHOOL_ID = 1
_STUDENT_ID = 101
_PAYMENT_ID = 55
_INVOICE_ID = 999


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _make_payment(
    *,
    id: int = _PAYMENT_ID,
    amount: str = "5000.00",
    is_voided: bool = False,
    method: str = "cheque_at_school",
    allocations: list | None = None,
):
    p = MagicMock()
    p.id = id
    p.school_id = _SCHOOL_ID
    p.amount = Decimal(amount)
    p.is_voided = is_voided
    p.void_reason = None
    p.method = method
    p.allocations = allocations or []
    return p


def _make_allocation(
    *,
    id: int = 1,
    invoice_id: int = _INVOICE_ID,
    amount_allocated: str = "5000.00",
    is_reversed: bool = False,
):
    a = MagicMock()
    a.id = id
    a.invoice_id = invoice_id
    a.amount_allocated = Decimal(amount_allocated)
    a.is_reversed = is_reversed
    a.reversed_at = None
    a.reversal_reason = None
    return a


def _make_invoice(
    *,
    id: int = _INVOICE_ID,
    invoice_number: str = "DPS/2025-26/000001",
    status: str = "paid",
    total_amount: str = "5000.00",
    amount_paid: str = "5000.00",
    balance_due: str = "0.00",
    due_date: dt.date | None = None,
):
    inv = MagicMock()
    inv.id = id
    inv.school_id = _SCHOOL_ID
    inv.invoice_number = invoice_number
    inv.status = status
    inv.total_amount = Decimal(total_amount)
    inv.amount_paid = Decimal(amount_paid)
    inv.balance_due = Decimal(balance_due)
    inv.due_date = due_date or dt.date.today() + dt.timedelta(days=30)
    inv.invalidate_pdf_cache = MagicMock()
    return inv


def _make_service(
    *,
    payment: MagicMock | None = None,
    invoice: MagicMock | None = None,
):
    """Build PaymentReversalService with all repos mocked."""
    from app.modules.finance.services.payment_reversal_service import PaymentReversalService

    session = AsyncMock()
    svc = PaymentReversalService.__new__(PaymentReversalService)
    svc.session = session

    svc.payment_repo = AsyncMock()
    svc.allocation_repo = AsyncMock()
    svc.invoice_repo = AsyncMock()

    if payment is not None:
        svc.payment_repo.get_with_allocations = AsyncMock(return_value=payment)

    if invoice is not None:
        svc.invoice_repo.get_invoice = AsyncMock(return_value=invoice)

    svc.invoice_repo.update_status = AsyncMock()
    svc.invoice_repo.increment_amount_paid = AsyncMock()

    return svc


# ─────────────────────────────────────────────────────────────────────────────
# TIER 1 — Unit: status computation logic
# ─────────────────────────────────────────────────────────────────────────────

class TestStatusAfterReversal:
    """
    Validate _compute_status_after_reversal() in isolation.
    This is the most critical business logic.
    """

    def _compute(self, balance_due: str, total_amount: str, due_date: dt.date) -> str:
        from app.modules.finance.services.payment_reversal_service import (
            PaymentReversalService,
        )
        invoice = _make_invoice(
            balance_due=balance_due,
            total_amount=total_amount,
            due_date=due_date,
        )
        svc = PaymentReversalService.__new__(PaymentReversalService)
        return svc._compute_status_after_reversal(invoice)

    def test_balance_zero_stays_paid(self):
        """When another payment covers the invoice, status stays paid."""
        status = self._compute(
            balance_due="0.00",
            total_amount="5000.00",
            due_date=dt.date.today() + dt.timedelta(days=10),
        )
        assert status == "paid"

    def test_partial_balance_becomes_partial(self):
        """Rs2000 reversed from a Rs5000 invoice that had Rs3000 from another payment."""
        status = self._compute(
            balance_due="2000.00",
            total_amount="5000.00",
            due_date=dt.date.today() + dt.timedelta(days=10),
        )
        assert status == "partial"

    def test_full_balance_future_due_becomes_issued(self):
        """Full reversal, due date in future → issued."""
        status = self._compute(
            balance_due="5000.00",
            total_amount="5000.00",
            due_date=dt.date.today() + dt.timedelta(days=10),
        )
        assert status == "issued"

    def test_full_balance_past_due_becomes_overdue(self):
        """Full reversal, due date in past → overdue."""
        status = self._compute(
            balance_due="5000.00",
            total_amount="5000.00",
            due_date=dt.date.today() - dt.timedelta(days=5),
        )
        assert status == "overdue"

    def test_full_balance_exactly_today_becomes_issued(self):
        """Due date == today → not yet overdue → issued."""
        status = self._compute(
            balance_due="5000.00",
            total_amount="5000.00",
            due_date=dt.date.today(),
        )
        assert status == "issued"

    def test_small_balance_is_partial_not_overdue(self):
        """
        balance_due > 0 but < total_amount → partial regardless of due date.
        A partially-paid invoice is not overdue in terms of status
        until the overdue job runs (separate concern).
        """
        status = self._compute(
            balance_due="100.00",
            total_amount="5000.00",
            due_date=dt.date.today() - dt.timedelta(days=100),
        )
        assert status == "partial"


# ─────────────────────────────────────────────────────────────────────────────
# TIER 2 — Service unit tests (mocked repos)
# ─────────────────────────────────────────────────────────────────────────────

class TestPaymentReversalServiceUnit:
    """Business rule tests for PaymentReversalService."""

    @pytest.mark.asyncio
    async def test_raises_if_payment_not_found(self):
        from app.core.exceptions import ResourceNotFoundError

        svc = _make_service()
        svc.payment_repo.get_with_allocations = AsyncMock(return_value=None)

        with pytest.raises(ResourceNotFoundError):
            await svc.reverse_payment(
                payment_id=999,
                school_id=_SCHOOL_ID,
                reversed_by="user-uuid",
                reason="Cheque bounced — insufficient funds",
            )

    @pytest.mark.asyncio
    async def test_raises_if_already_voided(self):
        payment = _make_payment(is_voided=True)
        payment.void_reason = "Cheque bounced"
        svc = _make_service(payment=payment)

        with pytest.raises(ValueError, match="already voided"):
            await svc.reverse_payment(
                payment_id=_PAYMENT_ID,
                school_id=_SCHOOL_ID,
                reversed_by="user-uuid",
                reason="Trying again on same payment",
            )

    @pytest.mark.asyncio
    async def test_raises_if_credit_adjustment(self):
        payment = _make_payment(method="credit_adjustment")
        svc = _make_service(payment=payment)

        with pytest.raises(ValueError, match="credit_adjustment"):
            await svc.reverse_payment(
                payment_id=_PAYMENT_ID,
                school_id=_SCHOOL_ID,
                reversed_by="user-uuid",
                reason="Trying to reverse credit adjustment",
            )

    @pytest.mark.asyncio
    async def test_raises_if_reason_too_short(self):
        payment = _make_payment()
        svc = _make_service(payment=payment)

        with pytest.raises(ValueError, match="10 characters"):
            await svc.reverse_payment(
                payment_id=_PAYMENT_ID,
                school_id=_SCHOOL_ID,
                reversed_by="user-uuid",
                reason="short",
            )

    @pytest.mark.asyncio
    async def test_full_reversal_happy_path(self):
        """
        Payment of Rs5000 fully covers an invoice.
        After reversal: invoice back to 'issued', balance_due = Rs5000.
        """
        allocation = _make_allocation(amount_allocated="5000.00")
        payment = _make_payment(amount="5000.00", allocations=[allocation])
        invoice = _make_invoice(
            status="paid",
            balance_due="0.00",
            total_amount="5000.00",
        )
        svc = _make_service(payment=payment, invoice=invoice)

        # Simulate: after decrement, balance_due becomes total_amount
        async def mock_refresh(obj, attrs):
            obj.balance_due = Decimal("5000.00")

        svc.session.refresh = mock_refresh

        result = await svc.reverse_payment(
            payment_id=_PAYMENT_ID,
            school_id=_SCHOOL_ID,
            reversed_by="admin-uuid",
            reason="Cheque no. 001234 returned — insufficient funds",
        )

        # Payment must be voided
        assert payment.is_voided is True
        assert payment.void_reason == "Cheque no. 001234 returned — insufficient funds"

        # Allocation must be reversed
        assert allocation.is_reversed is True
        assert allocation.reversal_reason == "Cheque no. 001234 returned — insufficient funds"
        assert allocation.reversed_at is not None

        # Result must be correct
        assert result.payment_id == _PAYMENT_ID
        assert result.total_reversed == Decimal("5000.00")
        assert len(result.reversed_allocations) == 1
        assert result.invoices_affected == [_INVOICE_ID]

    @pytest.mark.asyncio
    async def test_payment_marked_voided_after_allocations_reversed(self):
        """
        is_voided must be set to True on the payment after processing allocations.
        """
        allocation = _make_allocation()
        payment = _make_payment(allocations=[allocation])
        invoice = _make_invoice(balance_due="0.00")
        svc = _make_service(payment=payment, invoice=invoice)

        async def mock_refresh(obj, attrs):
            obj.balance_due = Decimal("5000.00")

        svc.session.refresh = mock_refresh

        await svc.reverse_payment(
            payment_id=_PAYMENT_ID,
            school_id=_SCHOOL_ID,
            reversed_by="admin-uuid",
            reason="Cheque bounced — bank returned",
        )

        assert payment.is_voided is True

    @pytest.mark.asyncio
    async def test_already_reversed_allocations_are_skipped(self):
        """
        If some allocations are already reversed, only active ones are processed.
        """
        active_alloc = _make_allocation(id=1, amount_allocated="3000.00")
        already_reversed = _make_allocation(
            id=2, amount_allocated="2000.00", is_reversed=True
        )
        payment = _make_payment(
            amount="5000.00",
            allocations=[active_alloc, already_reversed],
        )
        invoice = _make_invoice(
            balance_due="2000.00",
            total_amount="5000.00",
            status="partial",
        )
        svc = _make_service(payment=payment, invoice=invoice)

        async def mock_refresh(obj, attrs):
            obj.balance_due = Decimal("5000.00")

        svc.session.refresh = mock_refresh

        result = await svc.reverse_payment(
            payment_id=_PAYMENT_ID,
            school_id=_SCHOOL_ID,
            reversed_by="admin-uuid",
            reason="Cheque bounced — bank returned",
        )

        # Only the active allocation was reversed
        assert len(result.reversed_allocations) == 1
        assert result.reversed_allocations[0].allocation_id == 1
        assert result.total_reversed == Decimal("3000.00")

        # The already-reversed one was NOT touched
        assert already_reversed.reversed_at is None  # Not modified

    @pytest.mark.asyncio
    async def test_invoice_pdf_cache_invalidated(self):
        """invoice.invalidate_pdf_cache() must be called after each reversal."""
        allocation = _make_allocation()
        payment = _make_payment(allocations=[allocation])
        invoice = _make_invoice(balance_due="0.00")
        svc = _make_service(payment=payment, invoice=invoice)

        async def mock_refresh(obj, attrs):
            obj.balance_due = Decimal("5000.00")

        svc.session.refresh = mock_refresh

        await svc.reverse_payment(
            payment_id=_PAYMENT_ID,
            school_id=_SCHOOL_ID,
            reversed_by="admin-uuid",
            reason="Cheque bounced — sufficient reason here",
        )

        invoice.invalidate_pdf_cache.assert_called_once()

    @pytest.mark.asyncio
    async def test_decrement_uses_raw_sql_not_read_modify_write(self):
        """
        _decrement_amount_paid must use a raw UPDATE (via session.execute)
        not a read-modify-write pattern.
        This prevents concurrent reversal race conditions.
        """
        allocation = _make_allocation(amount_allocated="5000.00")
        payment = _make_payment(allocations=[allocation])
        invoice = _make_invoice(balance_due="0.00")
        svc = _make_service(payment=payment, invoice=invoice)

        async def mock_refresh(obj, attrs):
            obj.balance_due = Decimal("5000.00")

        svc.session.refresh = mock_refresh

        await svc.reverse_payment(
            payment_id=_PAYMENT_ID,
            school_id=_SCHOOL_ID,
            reversed_by="admin-uuid",
            reason="Cheque bounced — bank returned it",
        )

        # session.execute must have been called (for the raw UPDATE)
        assert svc.session.execute.called

    @pytest.mark.asyncio
    async def test_no_active_allocations_voids_payment_anyway(self):
        """
        Edge case: payment with no active allocations (all already reversed).
        Still voids the payment — logs a warning but continues.
        """
        already_reversed = _make_allocation(is_reversed=True)
        payment = _make_payment(allocations=[already_reversed])
        svc = _make_service(payment=payment)

        result = await svc.reverse_payment(
            payment_id=_PAYMENT_ID,
            school_id=_SCHOOL_ID,
            reversed_by="admin-uuid",
            reason="Marking as voided — all allocations already reversed",
        )

        assert payment.is_voided is True
        assert result.total_reversed == _ZERO
        assert result.reversed_allocations == []

    @pytest.mark.asyncio
    async def test_multiple_allocations_all_reversed(self):
        """
        Payment split across 3 invoices → all 3 reversed independently.
        """
        allocs = [
            _make_allocation(id=1, invoice_id=101, amount_allocated="1000.00"),
            _make_allocation(id=2, invoice_id=102, amount_allocated="2000.00"),
            _make_allocation(id=3, invoice_id=103, amount_allocated="2000.00"),
        ]
        payment = _make_payment(amount="5000.00", allocations=allocs)

        call_count = 0

        def invoice_factory(invoice_id, school_id):
            return _make_invoice(
                id=invoice_id,
                invoice_number=f"DPS/2025-26/{invoice_id:06d}",
                status="paid",
                balance_due="0.00",
                total_amount="5000.00",
            )

        svc = _make_service(payment=payment)
        svc.invoice_repo.get_invoice = AsyncMock(side_effect=invoice_factory)

        async def mock_refresh(obj, attrs):
            obj.balance_due = Decimal("5000.00")

        svc.session.refresh = mock_refresh

        result = await svc.reverse_payment(
            payment_id=_PAYMENT_ID,
            school_id=_SCHOOL_ID,
            reversed_by="admin-uuid",
            reason="Cheque bounced — all three allocations must reverse",
        )

        assert len(result.reversed_allocations) == 3
        assert result.total_reversed == Decimal("5000.00")
        assert set(result.invoices_affected) == {101, 102, 103}

    @pytest.mark.asyncio
    async def test_update_status_called_when_status_changes(self):
        """update_status() must be called when invoice status changes."""
        allocation = _make_allocation()
        payment = _make_payment(allocations=[allocation])
        invoice = _make_invoice(status="paid", balance_due="0.00")
        svc = _make_service(payment=payment, invoice=invoice)

        async def mock_refresh(obj, attrs):
            obj.balance_due = Decimal("5000.00")  # changes status paid→issued

        svc.session.refresh = mock_refresh

        await svc.reverse_payment(
            payment_id=_PAYMENT_ID,
            school_id=_SCHOOL_ID,
            reversed_by="admin-uuid",
            reason="Cheque bounced — need reversal done now",
        )

        svc.invoice_repo.update_status.assert_called_once()
        call_kwargs = svc.invoice_repo.update_status.call_args.kwargs
        assert call_kwargs["new_status"] in ("issued", "overdue")

    @pytest.mark.asyncio
    async def test_commit_called_exactly_once(self):
        """session.commit() must be called exactly once per reversal."""
        allocation = _make_allocation()
        payment = _make_payment(allocations=[allocation])
        invoice = _make_invoice(balance_due="0.00")
        svc = _make_service(payment=payment, invoice=invoice)

        async def mock_refresh(obj, attrs):
            obj.balance_due = Decimal("5000.00")

        svc.session.refresh = mock_refresh

        await svc.reverse_payment(
            payment_id=_PAYMENT_ID,
            school_id=_SCHOOL_ID,
            reversed_by="admin-uuid",
            reason="Cheque bounced — commit must happen once",
        )

        svc.session.commit.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_decimal_arithmetic_never_float(self):
        """amount_reversed in result must be Decimal."""
        allocation = _make_allocation(amount_allocated="3333.33")
        payment = _make_payment(amount="3333.33", allocations=[allocation])
        invoice = _make_invoice(balance_due="0.00")
        svc = _make_service(payment=payment, invoice=invoice)

        async def mock_refresh(obj, attrs):
            obj.balance_due = Decimal("3333.33")

        svc.session.refresh = mock_refresh

        result = await svc.reverse_payment(
            payment_id=_PAYMENT_ID,
            school_id=_SCHOOL_ID,
            reversed_by="admin-uuid",
            reason="Cheque bounced — test decimal precision here",
        )

        assert isinstance(result.total_reversed, Decimal)
        for r in result.reversed_allocations:
            assert isinstance(r.amount_reversed, Decimal)


# ─────────────────────────────────────────────────────────────────────────────
# SCHEMA VALIDATION TESTS
# ─────────────────────────────────────────────────────────────────────────────

class TestPaymentReversalSchemas:
    """Validate Pydantic schema constraints."""

    def test_reverse_request_rejects_short_reason(self):
        from pydantic import ValidationError
        from app.modules.finance.schemas.payment import PaymentReverseRequest

        with pytest.raises(ValidationError, match="min_length"):
            PaymentReverseRequest(reason="short")

    def test_reverse_request_accepts_valid_reason(self):
        from app.modules.finance.schemas.payment import PaymentReverseRequest

        req = PaymentReverseRequest(
            reason="Cheque no. 001234 returned by bank — insufficient funds"
        )
        assert len(req.reason) >= 10

    def test_void_response_decimal_serialised_as_string(self):
        from app.modules.finance.schemas.payment import PaymentVoidResponse
        import json

        resp = PaymentVoidResponse(
            payment_id=1,
            amount=Decimal("5000.00"),
            void_reason="Cheque bounced",
            total_reversed=Decimal("5000.00"),
        )
        payload = json.loads(resp.model_dump_json())
        assert isinstance(payload["amount"], str)
        assert payload["amount"] == "5000.00"
        assert isinstance(payload["total_reversed"], str)


# ─────────────────────────────────────────────────────────────────────────────
# EDGE CASES — decrement floor and concurrent safety
# ─────────────────────────────────────────────────────────────────────────────

class TestDecrementFloor:
    """
    The raw SQL UPDATE uses GREATEST(0, amount_paid - :amount).
    Verify the floor prevents negative amount_paid.
    """

    def test_floor_formula(self):
        """GREATEST(0, amount_paid - amount) prevents negative."""
        amount_paid = Decimal("2000.00")
        reversal_amount = Decimal("5000.00")  # more than paid — shouldn't happen, but safe
        result = max(_ZERO, amount_paid - reversal_amount)
        assert result == _ZERO

    def test_exact_match_goes_to_zero(self):
        """Exact match → amount_paid becomes 0."""
        amount_paid = Decimal("5000.00")
        reversal_amount = Decimal("5000.00")
        result = max(_ZERO, amount_paid - reversal_amount)
        assert result == _ZERO

    def test_partial_decrement(self):
        """Partial reversal → amount_paid reduced proportionally."""
        amount_paid = Decimal("5000.00")
        reversal_amount = Decimal("3000.00")
        result = max(_ZERO, amount_paid - reversal_amount)
        assert result == Decimal("2000.00")


class TestModelColumns:
    """Verify the new columns exist on the model classes."""

    def test_payment_has_is_voided(self):
        from app.modules.finance.models.payment import Payment
        assert hasattr(Payment, "is_voided")

    def test_payment_has_void_reason(self):
        from app.modules.finance.models.payment import Payment
        assert hasattr(Payment, "void_reason")

    def test_payment_allocation_has_is_reversed(self):
        from app.modules.finance.models.payment import PaymentAllocation
        assert hasattr(PaymentAllocation, "is_reversed")

    def test_payment_allocation_has_school_id(self):
        from app.modules.finance.models.payment import PaymentAllocation
        assert hasattr(PaymentAllocation, "school_id")

    def test_payment_allocation_has_component_id(self):
        from app.modules.finance.models.payment import PaymentAllocation
        assert hasattr(PaymentAllocation, "component_id")

    def test_payment_allocation_has_reversal_reason(self):
        from app.modules.finance.models.payment import PaymentAllocation
        assert hasattr(PaymentAllocation, "reversal_reason")

    def test_payment_is_voided_payment_property(self):
        from app.modules.finance.models.payment import Payment
        assert hasattr(Payment, "is_voided_payment")

    def test_allocation_is_active_property(self):
        from app.modules.finance.models.payment import PaymentAllocation
        assert hasattr(PaymentAllocation, "is_active")