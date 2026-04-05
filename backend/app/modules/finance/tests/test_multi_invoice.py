"""
Gap 5 Test Suite — Multi-Invoice Payment
=========================================
Test tiers:
    Tier 1 — Unit: sum validation, duplicate invoice detection, status transitions
    Tier 2 — Service unit: multi-invoice flow with mocked repos
    Tier 3 — Schema validation
    Edge cases: exact sum, paisa tolerance, partial allocations,
                terminal invoice in list, over-allocation, all invoices paid

Run: pytest app/modules/finance/tests/test_multi_invoice_payment.py -v
"""

from __future__ import annotations

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest

_ZERO = Decimal("0.00")
_SCHOOL_ID = 1
_STUDENT_ID = 101
_YEAR_ID = 5
_PAISA = Decimal("0.01")


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _make_invoice(
    id: int,
    invoice_number: str,
    status: str = "issued",
    balance_due: str = "5000.00",
    total_amount: str = "5000.00",
    amount_paid: str = "0.00",
):
    inv = MagicMock()
    inv.id = id
    inv.invoice_number = invoice_number
    inv.status = status
    inv.balance_due = Decimal(balance_due)
    inv.total_amount = Decimal(total_amount)
    inv.amount_paid = Decimal(amount_paid)
    inv.invalidate_pdf_cache = MagicMock()
    return inv


def _make_payment(id: int = 1, amount: str = "15000.00"):
    p = MagicMock()
    p.id = id
    p.amount = Decimal(amount)
    p.receipt_number = None
    p.payment_channel = "neft_rtgs"
    p.is_voided = False
    return p


def _make_service():
    """Build PaymentService with mocked repos."""
    # We import PaymentService but patch its internals
    session = AsyncMock()

    # Build a minimal mock that exposes the two new methods we need to test
    svc = MagicMock()
    svc.session = session
    svc.payment_repo = AsyncMock()
    svc.allocation_repo = AsyncMock()
    svc.invoice_repo = AsyncMock()
    svc.receipt_seq_repo = AsyncMock()
    svc.receipt_seq_repo.get_next_receipt_number = AsyncMock(
        return_value="RCP/2025-26/000001"
    )

    mock_payment = _make_payment()
    svc.payment_repo.create_payment = AsyncMock(return_value=mock_payment)
    svc.payment_repo.get_payment = AsyncMock(return_value=mock_payment)
    svc.payment_repo.get_unallocated_amount = AsyncMock(
        return_value=Decimal("15000.00")
    )
    svc.allocation_repo.create_allocation = AsyncMock()
    svc.invoice_repo.increment_amount_paid = AsyncMock()
    svc.invoice_repo.update_status = AsyncMock()

    return svc, session


# ─────────────────────────────────────────────────────────────────────────────
# TIER 1 — Unit: pure logic
# ─────────────────────────────────────────────────────────────────────────────

class TestAllocationSumValidation:
    """Sum of allocations must equal total_amount within 1 paisa."""

    def _check_sum(self, total: Decimal, amounts: list[Decimal]) -> bool:
        """Replicate the service's sum check."""
        alloc_sum = sum(amounts)
        return abs(alloc_sum - total) <= _PAISA

    def test_exact_sum_is_valid(self):
        assert self._check_sum(
            Decimal("15000.00"),
            [Decimal("5000.00"), Decimal("5000.00"), Decimal("5000.00")],
        )

    def test_one_paisa_difference_is_valid(self):
        """1 paisa tolerance for rounding."""
        assert self._check_sum(
            Decimal("15000.00"),
            [Decimal("5000.00"), Decimal("5000.00"), Decimal("5000.01")],
        )

    def test_two_paisa_difference_is_invalid(self):
        assert not self._check_sum(
            Decimal("15000.00"),
            [Decimal("5000.00"), Decimal("5000.00"), Decimal("5000.02")],
        )

    def test_underpayment_is_invalid(self):
        assert not self._check_sum(
            Decimal("15000.00"),
            [Decimal("5000.00"), Decimal("5000.00"), Decimal("4000.00")],
        )

    def test_two_invoices_exact(self):
        assert self._check_sum(
            Decimal("8000.00"),
            [Decimal("3000.00"), Decimal("5000.00")],
        )


class TestDuplicateInvoiceDetection:
    """Duplicate invoice_id in allocations must be rejected."""

    def test_duplicate_detected(self):
        ids = [101, 102, 101]  # 101 appears twice
        assert len(ids) != len(set(ids))

    def test_no_duplicate_passes(self):
        ids = [101, 102, 103]
        assert len(ids) == len(set(ids))


class TestStatusTransitionAfterMultiAllocation:
    """Status transitions follow the same rules as single-invoice."""

    def _compute_status(self, balance_due: Decimal, current: str) -> str:
        """Replicate _compute_new_status from PaymentService."""
        if balance_due <= _ZERO:
            return "paid"
        if current in ("issued", "overdue"):
            return "partial"
        return current

    def test_full_payment_becomes_paid(self):
        assert self._compute_status(_ZERO, "issued") == "paid"

    def test_partial_payment_becomes_partial(self):
        assert self._compute_status(Decimal("2000"), "issued") == "partial"

    def test_already_partial_stays_partial(self):
        assert self._compute_status(Decimal("500"), "partial") == "partial"

    def test_overdue_with_remaining_becomes_partial(self):
        assert self._compute_status(Decimal("1000"), "overdue") == "partial"

    def test_overdue_fully_paid_becomes_paid(self):
        assert self._compute_status(_ZERO, "overdue") == "paid"


# ─────────────────────────────────────────────────────────────────────────────
# TIER 2 — Service unit tests (mocked repos)
# ─────────────────────────────────────────────────────────────────────────────

class TestMultiInvoicePaymentServiceUnit:
    """Tests using the actual service methods with mocked dependencies."""

    def _build_real_svc(self):
        """Build a real PaymentService with mocked repos for method testing."""
        from app.modules.finance.services.payment_service import PaymentService

        session = AsyncMock()
        svc = PaymentService.__new__(PaymentService)
        svc.session = session

        svc.payment_repo = AsyncMock()
        svc.allocation_repo = AsyncMock()
        svc.invoice_repo = AsyncMock()
        svc.receipt_seq_repo = AsyncMock()

        mock_payment = _make_payment()
        svc.payment_repo.create_payment = AsyncMock(return_value=mock_payment)
        svc.payment_repo.get_payment = AsyncMock(return_value=mock_payment)
        svc.payment_repo.get_unallocated_amount = AsyncMock(
            return_value=Decimal("15000.00")
        )
        svc.allocation_repo.create_allocation = AsyncMock()
        svc.invoice_repo.increment_amount_paid = AsyncMock()
        svc.invoice_repo.update_status = AsyncMock()
        svc.receipt_seq_repo.get_next_receipt_number = AsyncMock(
            return_value="RCP/2025-26/000001"
        )

        return svc, session

    @pytest.mark.asyncio
    async def test_raises_on_sum_mismatch(self):
        svc, _ = self._build_real_svc()

        # 5000 + 5000 + 5000 = 15000, but we pass total = 14999
        with pytest.raises(ValueError, match="Sum of allocations"):
            await svc.record_multi_invoice_offline_payment(
                school_id=_SCHOOL_ID,
                student_id=_STUDENT_ID,
                academic_year_id=_YEAR_ID,
                total_amount=Decimal("14999.00"),
                channel="neft_rtgs",
                method="neft",
                payment_date=__import__("datetime").date.today(),
                allocations=[
                    {"invoice_id": 1, "amount": Decimal("5000.00")},
                    {"invoice_id": 2, "amount": Decimal("5000.00")},
                    {"invoice_id": 3, "amount": Decimal("5000.00")},
                ],
                recorded_by="user-uuid",
            )

    @pytest.mark.asyncio
    async def test_raises_on_zero_amount(self):
        svc, _ = self._build_real_svc()

        with pytest.raises(ValueError, match="positive"):
            await svc.record_multi_invoice_offline_payment(
                school_id=_SCHOOL_ID,
                student_id=_STUDENT_ID,
                academic_year_id=_YEAR_ID,
                total_amount=_ZERO,
                channel="neft_rtgs",
                method="neft",
                payment_date=__import__("datetime").date.today(),
                allocations=[{"invoice_id": 1, "amount": _ZERO}],
                recorded_by="user-uuid",
            )

    @pytest.mark.asyncio
    async def test_raises_if_invoice_not_found(self):
        from app.core.exceptions import ResourceNotFoundError

        svc, _ = self._build_real_svc()
        svc.invoice_repo.get_invoice = AsyncMock(return_value=None)

        with pytest.raises(ResourceNotFoundError):
            await svc.record_multi_invoice_offline_payment(
                school_id=_SCHOOL_ID,
                student_id=_STUDENT_ID,
                academic_year_id=_YEAR_ID,
                total_amount=Decimal("5000.00"),
                channel="neft_rtgs",
                method="neft",
                payment_date=__import__("datetime").date.today(),
                allocations=[{"invoice_id": 999, "amount": Decimal("5000.00")}],
                recorded_by="user-uuid",
            )

    @pytest.mark.asyncio
    async def test_raises_if_invoice_is_paid(self):
        from app.modules.finance.exceptions import InvoiceTerminalError

        svc, _ = self._build_real_svc()
        paid_invoice = _make_invoice(1, "INV/001", status="paid", balance_due="0.00")
        svc.invoice_repo.get_invoice = AsyncMock(return_value=paid_invoice)

        with pytest.raises(InvoiceTerminalError):
            await svc.record_multi_invoice_offline_payment(
                school_id=_SCHOOL_ID,
                student_id=_STUDENT_ID,
                academic_year_id=_YEAR_ID,
                total_amount=Decimal("5000.00"),
                channel="neft_rtgs",
                method="neft",
                payment_date=__import__("datetime").date.today(),
                allocations=[{"invoice_id": 1, "amount": Decimal("5000.00")}],
                recorded_by="user-uuid",
            )

    @pytest.mark.asyncio
    async def test_raises_if_allocation_exceeds_balance(self):
        from app.modules.finance.exceptions import PaymentAmountMismatchError

        svc, _ = self._build_real_svc()
        # Invoice balance = Rs3000, trying to allocate Rs5000
        invoice = _make_invoice(1, "INV/001", balance_due="3000.00")
        svc.invoice_repo.get_invoice = AsyncMock(return_value=invoice)

        with pytest.raises(PaymentAmountMismatchError):
            await svc.record_multi_invoice_offline_payment(
                school_id=_SCHOOL_ID,
                student_id=_STUDENT_ID,
                academic_year_id=_YEAR_ID,
                total_amount=Decimal("5000.00"),
                channel="neft_rtgs",
                method="neft",
                payment_date=__import__("datetime").date.today(),
                allocations=[{"invoice_id": 1, "amount": Decimal("5000.00")}],
                recorded_by="user-uuid",
            )

    @pytest.mark.asyncio
    async def test_happy_path_three_invoices(self):
        """Rs15,000 split across 3 invoices of Rs5,000 each."""
        import datetime as dt

        svc, session = self._build_real_svc()

        inv1 = _make_invoice(1, "INV/001", balance_due="5000.00")
        inv2 = _make_invoice(2, "INV/002", balance_due="5000.00")
        inv3 = _make_invoice(3, "INV/003", balance_due="5000.00")

        call_count = 0
        invoices = [inv1, inv2, inv3]

        def get_invoice_side_effect(invoice_id, school_id):
            # Map invoice_id to invoice object
            mapping = {1: inv1, 2: inv2, 3: inv3}
            return mapping.get(invoice_id)

        svc.invoice_repo.get_invoice = AsyncMock(
            side_effect=get_invoice_side_effect
        )

        async def mock_refresh(obj, attrs):
            obj.balance_due = _ZERO  # fully paid after allocation

        session.refresh = mock_refresh

        payment, results = await svc.record_multi_invoice_offline_payment(
            school_id=_SCHOOL_ID,
            student_id=_STUDENT_ID,
            academic_year_id=_YEAR_ID,
            total_amount=Decimal("15000.00"),
            channel="neft_rtgs",
            method="neft",
            payment_date=dt.date.today(),
            allocations=[
                {"invoice_id": 1, "amount": Decimal("5000.00")},
                {"invoice_id": 2, "amount": Decimal("5000.00")},
                {"invoice_id": 3, "amount": Decimal("5000.00")},
            ],
            recorded_by="user-uuid",
        )

        # One payment created
        svc.payment_repo.create_payment.assert_called_once()

        # Three allocations created
        assert svc.allocation_repo.create_allocation.call_count == 3

        # Three atomic increments
        assert svc.invoice_repo.increment_amount_paid.call_count == 3

        # Three PDF cache invalidations
        inv1.invalidate_pdf_cache.assert_called_once()
        inv2.invalidate_pdf_cache.assert_called_once()
        inv3.invalidate_pdf_cache.assert_called_once()

        # Three results returned
        assert len(results) == 3

        # One commit
        session.commit.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_receipt_number_generated_for_cash(self):
        """Receipt number must be generated for cash_at_school channel."""
        import datetime as dt

        svc, session = self._build_real_svc()

        inv = _make_invoice(1, "INV/001", balance_due="5000.00")
        svc.invoice_repo.get_invoice = AsyncMock(return_value=inv)

        async def mock_refresh(obj, attrs):
            obj.balance_due = _ZERO

        session.refresh = mock_refresh

        await svc.record_multi_invoice_offline_payment(
            school_id=_SCHOOL_ID,
            student_id=_STUDENT_ID,
            academic_year_id=_YEAR_ID,
            total_amount=Decimal("5000.00"),
            channel="cash_at_school",
            method="cash",
            payment_date=dt.date.today(),
            allocations=[{"invoice_id": 1, "amount": Decimal("5000.00")}],
            recorded_by="user-uuid",
        )

        svc.receipt_seq_repo.get_next_receipt_number.assert_called_once_with(
            school_id=_SCHOOL_ID,
            academic_year_id=_YEAR_ID,
        )

    @pytest.mark.asyncio
    async def test_receipt_number_not_generated_for_neft(self):
        """No receipt number for NEFT payments."""
        import datetime as dt

        svc, session = self._build_real_svc()
        inv = _make_invoice(1, "INV/001", balance_due="5000.00")
        svc.invoice_repo.get_invoice = AsyncMock(return_value=inv)

        async def mock_refresh(obj, attrs):
            obj.balance_due = _ZERO

        session.refresh = mock_refresh

        await svc.record_multi_invoice_offline_payment(
            school_id=_SCHOOL_ID,
            student_id=_STUDENT_ID,
            academic_year_id=_YEAR_ID,
            total_amount=Decimal("5000.00"),
            channel="neft_rtgs",
            method="neft",
            payment_date=dt.date.today(),
            allocations=[{"invoice_id": 1, "amount": Decimal("5000.00")}],
            recorded_by="user-uuid",
        )

        svc.receipt_seq_repo.get_next_receipt_number.assert_not_called()

    @pytest.mark.asyncio
    async def test_over_allocation_rejected_in_multi_allocate(self):
        """allocate_payment_to_multiple_invoices raises if sum > unallocated."""
        from app.modules.finance.exceptions import PaymentOverAllocationError

        svc, _ = self._build_real_svc()
        svc.payment_repo.get_unallocated_amount = AsyncMock(
            return_value=Decimal("3000.00")
        )

        with pytest.raises(PaymentOverAllocationError):
            await svc.allocate_payment_to_multiple_invoices(
                school_id=_SCHOOL_ID,
                payment_id=1,
                allocations=[
                    {"invoice_id": 1, "amount": Decimal("2000.00")},
                    {"invoice_id": 2, "amount": Decimal("2000.00")},  # total 4000 > 3000
                ],
            )

    @pytest.mark.asyncio
    async def test_all_amounts_are_decimal_in_results(self):
        """All amounts in allocation results must be Decimal."""
        import datetime as dt

        svc, session = self._build_real_svc()
        inv = _make_invoice(1, "INV/001", balance_due="5000.00")
        svc.invoice_repo.get_invoice = AsyncMock(return_value=inv)

        async def mock_refresh(obj, attrs):
            obj.balance_due = _ZERO

        session.refresh = mock_refresh

        _, results = await svc.record_multi_invoice_offline_payment(
            school_id=_SCHOOL_ID,
            student_id=_STUDENT_ID,
            academic_year_id=_YEAR_ID,
            total_amount=Decimal("5000.00"),
            channel="neft_rtgs",
            method="neft",
            payment_date=dt.date.today(),
            allocations=[{"invoice_id": 1, "amount": Decimal("5000.00")}],
            recorded_by="user-uuid",
        )

        for r in results:
            assert isinstance(r["amount_allocated"], Decimal)
            assert isinstance(r["new_balance_due"], Decimal)

    @pytest.mark.asyncio
    async def test_commit_called_once_regardless_of_invoice_count(self):
        """Exactly one commit per multi-invoice payment."""
        import datetime as dt

        svc, session = self._build_real_svc()

        invoices = {
            i: _make_invoice(i, f"INV/{i:03d}", balance_due="2500.00")
            for i in range(1, 5)
        }
        svc.invoice_repo.get_invoice = AsyncMock(
            side_effect=lambda iid, sid: invoices.get(iid)
        )

        async def mock_refresh(obj, attrs):
            obj.balance_due = _ZERO

        session.refresh = mock_refresh

        await svc.record_multi_invoice_offline_payment(
            school_id=_SCHOOL_ID,
            student_id=_STUDENT_ID,
            academic_year_id=_YEAR_ID,
            total_amount=Decimal("10000.00"),
            channel="neft_rtgs",
            method="neft",
            payment_date=dt.date.today(),
            allocations=[
                {"invoice_id": i, "amount": Decimal("2500.00")}
                for i in range(1, 5)
            ],
            recorded_by="user-uuid",
        )

        session.commit.assert_awaited_once()


# ─────────────────────────────────────────────────────────────────────────────
# TIER 3 — Schema validation
# ─────────────────────────────────────────────────────────────────────────────

class TestMultiInvoiceSchemas:
    """Pydantic schema constraints."""

    def test_sum_mismatch_raises_validation_error(self):
        from pydantic import ValidationError
        from app.modules.finance.schemas.payment_multi import (
            MultiInvoiceOfflinePaymentCreate,
            InvoiceAllocation,
        )
        import datetime as dt
        from app.modules.finance.enums import PaymentChannel

        with pytest.raises(ValidationError, match="Sum of allocations"):
            MultiInvoiceOfflinePaymentCreate(
                student_id=101,
                academic_year_id=5,
                total_amount=Decimal("10000.00"),
                payment_channel=PaymentChannel.NEFT_RTGS,
                method="neft",
                payment_date=dt.date.today(),
                allocations=[
                    InvoiceAllocation(invoice_id=1, amount=Decimal("3000.00")),
                    InvoiceAllocation(invoice_id=2, amount=Decimal("3000.00")),
                    # Sum = 6000 ≠ 10000
                ],
            )

    def test_duplicate_invoice_ids_rejected(self):
        from pydantic import ValidationError
        from app.modules.finance.schemas.payment_multi import (
            MultiInvoiceOfflinePaymentCreate,
            InvoiceAllocation,
        )
        import datetime as dt
        from app.modules.finance.enums import PaymentChannel

        with pytest.raises(ValidationError, match="Duplicate"):
            MultiInvoiceOfflinePaymentCreate(
                student_id=101,
                academic_year_id=5,
                total_amount=Decimal("10000.00"),
                payment_channel=PaymentChannel.NEFT_RTGS,
                method="neft",
                payment_date=dt.date.today(),
                allocations=[
                    InvoiceAllocation(invoice_id=1, amount=Decimal("5000.00")),
                    InvoiceAllocation(invoice_id=1, amount=Decimal("5000.00")),
                ],
            )

    def test_online_razorpay_rejected(self):
        from pydantic import ValidationError
        from app.modules.finance.schemas.payment_multi import (
            MultiInvoiceOfflinePaymentCreate,
            InvoiceAllocation,
        )
        import datetime as dt
        from app.modules.finance.enums import PaymentChannel

        with pytest.raises(ValidationError, match="online_razorpay"):
            MultiInvoiceOfflinePaymentCreate(
                student_id=101,
                academic_year_id=5,
                total_amount=Decimal("10000.00"),
                payment_channel=PaymentChannel.ONLINE_RAZORPAY,
                method="razorpay",
                payment_date=dt.date.today(),
                allocations=[
                    InvoiceAllocation(invoice_id=1, amount=Decimal("5000.00")),
                    InvoiceAllocation(invoice_id=2, amount=Decimal("5000.00")),
                ],
            )

    def test_minimum_two_allocations_required(self):
        from pydantic import ValidationError
        from app.modules.finance.schemas.payment_multi import (
            MultiInvoiceOfflinePaymentCreate,
            InvoiceAllocation,
        )
        import datetime as dt
        from app.modules.finance.enums import PaymentChannel

        with pytest.raises(ValidationError):
            MultiInvoiceOfflinePaymentCreate(
                student_id=101,
                academic_year_id=5,
                total_amount=Decimal("5000.00"),
                payment_channel=PaymentChannel.NEFT_RTGS,
                method="neft",
                payment_date=dt.date.today(),
                allocations=[
                    InvoiceAllocation(invoice_id=1, amount=Decimal("5000.00")),
                    # Only one entry — min is 2
                ],
            )

    def test_valid_multi_invoice_schema(self):
        from app.modules.finance.schemas.payment_multi import (
            MultiInvoiceOfflinePaymentCreate,
            InvoiceAllocation,
        )
        import datetime as dt
        from app.modules.finance.enums import PaymentChannel

        req = MultiInvoiceOfflinePaymentCreate(
            student_id=101,
            academic_year_id=5,
            total_amount=Decimal("15000.00"),
            payment_channel=PaymentChannel.NEFT_RTGS,
            method="neft",
            payment_date=dt.date.today(),
            reference_number="UTR123456789",
            allocations=[
                InvoiceAllocation(invoice_id=1, amount=Decimal("5000.00")),
                InvoiceAllocation(invoice_id=2, amount=Decimal("5000.00")),
                InvoiceAllocation(invoice_id=3, amount=Decimal("5000.00")),
            ],
        )
        assert req.total_amount == Decimal("15000.00")
        assert len(req.allocations) == 3

    def test_decimal_serialised_as_string(self):
        from app.modules.finance.schemas.payment_multi import (
            MultiInvoicePaymentResponse,
            AllocationResultRow,
        )
        import json

        resp = MultiInvoicePaymentResponse(
            payment_id=1,
            total_amount=Decimal("15000.00"),
            payment_channel="neft_rtgs",
            allocations=[
                AllocationResultRow(
                    invoice_id=1,
                    invoice_number="INV/001",
                    amount_allocated=Decimal("5000.00"),
                    new_invoice_status="paid",
                    new_balance_due=Decimal("0.00"),
                )
            ],
        )
        payload = json.loads(resp.model_dump_json())
        assert isinstance(payload["total_amount"], str)
        assert payload["total_amount"] == "15000.00"

    def test_paisa_tolerance_accepted(self):
        """1 paisa difference between sum and total is accepted."""
        from app.modules.finance.schemas.payment_multi import (
            MultiInvoiceOfflinePaymentCreate,
            InvoiceAllocation,
        )
        import datetime as dt
        from app.modules.finance.enums import PaymentChannel

        # sum = 10000.01, total = 10000.00 — diff = 0.01 = exactly 1 paisa
        req = MultiInvoiceOfflinePaymentCreate(
            student_id=101,
            academic_year_id=5,
            total_amount=Decimal("10000.00"),
            payment_channel=PaymentChannel.NEFT_RTGS,
            method="neft",
            payment_date=dt.date.today(),
            allocations=[
                InvoiceAllocation(invoice_id=1, amount=Decimal("5000.00")),
                InvoiceAllocation(invoice_id=2, amount=Decimal("5000.01")),
            ],
        )
        assert req is not None  # no ValidationError raised