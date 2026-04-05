"""
Finance Module — PaymentService Unit Tests
===========================================
Tests PaymentService business logic in complete isolation.

Covers:
  - record_offline_payment: validation, receipt number, allocation, status
  - record_online_payment: Razorpay webhook path
  - _compute_new_status: paid/partial/overdue transitions
  - _allocate_and_update_invoice: allocation sequence, PDF cache, status update
  - allocate_payment_to_invoice: explicit allocation for school_choice mode

SKIPPED (gaps from AcadionAI_Gaps_And_Razorpay_Guide.docx):
  - Payment reversal (Gap 2): reverse_payment() not yet built
  - PDC management (Gap 4): pending_clearance status / clear_pdc() not built
  - Bulk NEFT reconciliation (Gap 5): bulk_reconcile endpoint not built
  - Single payment across multiple invoices (Gap 18): multi-invoice allocation not built
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from app.core.exceptions import ResourceNotFoundError
from app.modules.finance.exceptions import (
    InvoiceTerminalError,
    PaymentAmountMismatchError,
    PaymentOverAllocationError,
)

from .conftest import (
    make_invoice,
    make_payment,
    make_payment_allocation,
    make_receipt_book_sequence,
    mock_execute_result,
)

pytestmark = [pytest.mark.unit, pytest.mark.asyncio]

_SCHOOL_ID = 42
_STUDENT_ID = 100
_INVOICE_ID = 1
_PAYMENT_ID = 1


class TestPaymentServiceOfflinePayment:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.finance.services.payment_service import PaymentService

        self.session = mock_session
        self.svc = PaymentService(mock_session)
        self.svc.receipt_seq_repo.get_next_receipt_number = AsyncMock()

    # ------------------------------------------------------------------
    # Input validation
    # ------------------------------------------------------------------

    async def test_raises_value_error_for_zero_amount(self):
        with pytest.raises(ValueError, match="positive"):
            await self.svc.record_offline_payment(
                school_id=_SCHOOL_ID,
                invoice_id=_INVOICE_ID,
                amount=Decimal("0.00"),
                channel="cash_at_school",
                academic_year_id=1,
                student_id=_STUDENT_ID,
                payment_date=dt.date.today(),
                recorded_by="user-1",
            )

    async def test_raises_value_error_for_negative_amount(self):
        with pytest.raises(ValueError, match="positive"):
            await self.svc.record_offline_payment(
                school_id=_SCHOOL_ID,
                invoice_id=_INVOICE_ID,
                amount=Decimal("-100.00"),
                channel="cash_at_school",
                academic_year_id=1,
                student_id=_STUDENT_ID,
                payment_date=dt.date.today(),
                recorded_by="user-1",
            )

    async def test_raises_not_found_when_invoice_missing(self):
        self.svc.invoice_repo.get_invoice = AsyncMock(return_value=None)
        with pytest.raises(ResourceNotFoundError):
            await self.svc.record_offline_payment(
                school_id=_SCHOOL_ID, invoice_id=999,
                amount=Decimal("5000.00"), channel="cash_at_school",
                academic_year_id=1, student_id=_STUDENT_ID,
                payment_date=dt.date.today(), recorded_by="user-1",
            )

    async def test_raises_invoice_terminal_error_for_paid_invoice(self):
        invoice = make_invoice(status="paid", balance_due=Decimal("0.00"))
        self.svc.invoice_repo.get_invoice = AsyncMock(return_value=invoice)
        with pytest.raises(InvoiceTerminalError):
            await self.svc.record_offline_payment(
                school_id=_SCHOOL_ID, invoice_id=_INVOICE_ID,
                amount=Decimal("5000.00"), channel="cash_at_school",
                academic_year_id=1, student_id=_STUDENT_ID,
                payment_date=dt.date.today(), recorded_by="user-1",
            )

    async def test_raises_invoice_terminal_error_for_cancelled_invoice(self):
        invoice = make_invoice(status="cancelled")
        self.svc.invoice_repo.get_invoice = AsyncMock(return_value=invoice)
        with pytest.raises(InvoiceTerminalError):
            await self.svc.record_offline_payment(
                school_id=_SCHOOL_ID, invoice_id=_INVOICE_ID,
                amount=Decimal("5000.00"), channel="cash_at_school",
                academic_year_id=1, student_id=_STUDENT_ID,
                payment_date=dt.date.today(), recorded_by="user-1",
            )

    async def test_raises_payment_amount_mismatch_when_exceeds_balance(self):
        """Amount > balance_due → PaymentAmountMismatchError."""
        invoice = make_invoice(status="issued", balance_due=Decimal("3000.00"))
        self.svc.invoice_repo.get_invoice = AsyncMock(return_value=invoice)
        with pytest.raises(PaymentAmountMismatchError):
            await self.svc.record_offline_payment(
                school_id=_SCHOOL_ID, invoice_id=_INVOICE_ID,
                amount=Decimal("5000.00"), channel="cash_at_school",
                academic_year_id=1, student_id=_STUDENT_ID,
                payment_date=dt.date.today(), recorded_by="user-1",
            )

    # ------------------------------------------------------------------
    # Receipt number generation
    # ------------------------------------------------------------------

    async def test_receipt_number_generated_for_cash_channel(self):
        """Cash payment → receipt number from SELECT FOR UPDATE sequence."""
        invoice = make_invoice(status="issued", balance_due=Decimal("5000.00"))
        payment = make_payment(receipt_number="RCP/2025-26/000047")

        self.svc.invoice_repo.get_invoice = AsyncMock(return_value=invoice)
        self.svc.receipt_seq_repo.get_next_receipt_number = AsyncMock(
            return_value="RCP/2025-26/000047"
        )
        self.svc.payment_repo.create_payment = AsyncMock(return_value=payment)
        self.svc._allocate_and_update_invoice = AsyncMock()

        await self.svc.record_offline_payment(
            school_id=_SCHOOL_ID, invoice_id=_INVOICE_ID,
            amount=Decimal("5000.00"), channel="cash_at_school",
            academic_year_id=1, student_id=_STUDENT_ID,
            payment_date=dt.date.today(), recorded_by="user-1",
        )
        self.svc.receipt_seq_repo.get_next_receipt_number.assert_awaited_once_with(
            school_id=_SCHOOL_ID, academic_year_id=1
        )

    async def test_no_receipt_number_for_neft_channel(self):
        """NEFT payment → no receipt number generated."""
        invoice = make_invoice(status="issued", balance_due=Decimal("5000.00"))
        payment = make_payment(receipt_number=None)

        self.svc.invoice_repo.get_invoice = AsyncMock(return_value=invoice)
        self.svc.receipt_seq_repo.get_next_receipt_number = AsyncMock()
        self.svc.payment_repo.create_payment = AsyncMock(return_value=payment)
        self.svc._allocate_and_update_invoice = AsyncMock()

        await self.svc.record_offline_payment(
            school_id=_SCHOOL_ID, invoice_id=_INVOICE_ID,
            amount=Decimal("5000.00"), channel="neft_rtgs",
            academic_year_id=1, student_id=_STUDENT_ID,
            payment_date=dt.date.today(), recorded_by="user-1",
        )
        self.svc.receipt_seq_repo.get_next_receipt_number.assert_not_awaited()

    # ------------------------------------------------------------------
    # Full flow
    # ------------------------------------------------------------------

    async def test_record_offline_payment_commits_on_success(self):
        invoice = make_invoice(status="issued", balance_due=Decimal("5000.00"))
        payment = make_payment()

        self.svc.invoice_repo.get_invoice = AsyncMock(return_value=invoice)
        self.svc.payment_repo.create_payment = AsyncMock(return_value=payment)
        self.svc._allocate_and_update_invoice = AsyncMock()

        result = await self.svc.record_offline_payment(
            school_id=_SCHOOL_ID, invoice_id=_INVOICE_ID,
            amount=Decimal("5000.00"), channel="upi_at_school",
            academic_year_id=1, student_id=_STUDENT_ID,
            payment_date=dt.date.today(), recorded_by="user-1",
        )
        assert result is payment
        self.session.commit.assert_awaited()
        self.svc._allocate_and_update_invoice.assert_awaited_once()

    async def test_record_offline_payment_partial_amount_allowed(self):
        """Paying ₹3000 on ₹5000 invoice is valid partial payment."""
        invoice = make_invoice(
            status="issued",
            total_amount=Decimal("5000.00"),
            balance_due=Decimal("5000.00"),
        )
        payment = make_payment(amount=Decimal("3000.00"))

        self.svc.invoice_repo.get_invoice = AsyncMock(return_value=invoice)
        self.svc.receipt_seq_repo.get_next_receipt_number = AsyncMock(
            return_value="RCP/2025-26/000001"
        )
        self.svc.payment_repo.create_payment = AsyncMock(return_value=payment)
        self.svc._allocate_and_update_invoice = AsyncMock()

        result = await self.svc.record_offline_payment(
            school_id=_SCHOOL_ID, invoice_id=_INVOICE_ID,
            amount=Decimal("3000.00"), channel="cash_at_school",
            academic_year_id=1, student_id=_STUDENT_ID,
            payment_date=dt.date.today(), recorded_by="user-1",
        )
        assert result is payment


class TestPaymentServiceOnlinePayment:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.finance.services.payment_service import PaymentService

        self.session = mock_session
        self.svc = PaymentService(mock_session)
        self.svc.receipt_seq_repo.get_next_receipt_number = AsyncMock()

    async def test_record_online_payment_raises_not_found_when_invoice_missing(self):
        self.svc.invoice_repo.get_invoice = AsyncMock(return_value=None)
        with pytest.raises(ResourceNotFoundError):
            await self.svc.record_online_payment(
                school_id=_SCHOOL_ID, invoice_id=999,
                amount=Decimal("5000.00"),
                gateway_payment_id="pay_xyz",
                gateway_order_id="order_abc",
                academic_year_id=1, student_id=_STUDENT_ID,
                payment_date=dt.date.today(),
            )

    async def test_record_online_payment_raises_terminal_for_paid_invoice(self):
        invoice = make_invoice(status="paid")
        self.svc.invoice_repo.get_invoice = AsyncMock(return_value=invoice)
        with pytest.raises(InvoiceTerminalError):
            await self.svc.record_online_payment(
                school_id=_SCHOOL_ID, invoice_id=_INVOICE_ID,
                amount=Decimal("5000.00"),
                gateway_payment_id="pay_xyz",
                gateway_order_id="order_abc",
                academic_year_id=1, student_id=_STUDENT_ID,
                payment_date=dt.date.today(),
            )

    async def test_record_online_payment_does_not_generate_receipt_number(self):
        """Razorpay payments never have receipt_number."""
        invoice = make_invoice(status="issued", balance_due=Decimal("5000.00"))
        payment = make_payment(is_offline=False, receipt_number=None)

        self.svc.invoice_repo.get_invoice = AsyncMock(return_value=invoice)
        self.svc.payment_repo.get_by_gateway_payment_id = AsyncMock(return_value=None)
        self.svc.receipt_seq_repo.get_next_receipt_number = AsyncMock()
        self.svc.payment_repo.create_payment = AsyncMock(return_value=payment)
        self.svc._allocate_and_update_invoice = AsyncMock()

        result = await self.svc.record_online_payment(
            school_id=_SCHOOL_ID, invoice_id=_INVOICE_ID,
            amount=Decimal("5000.00"),
            gateway_payment_id="pay_xyz",
            gateway_order_id="order_abc",
            academic_year_id=1, student_id=_STUDENT_ID,
            payment_date=dt.date.today(),
        )
        assert result is payment
        self.svc.receipt_seq_repo.get_next_receipt_number.assert_not_awaited()
        self.session.commit.assert_awaited()

    async def test_record_online_payment_sets_is_offline_false(self):
        """Online payment must have is_offline=False in the insert data."""
        invoice = make_invoice(status="issued", balance_due=Decimal("5000.00"))
        captured_data: dict = {}

        async def capture_create(school_id, data):
            captured_data.update(data)
            return make_payment()

        self.svc.invoice_repo.get_invoice = AsyncMock(return_value=invoice)
        self.svc.payment_repo.get_by_gateway_payment_id = AsyncMock(return_value=None)
        self.svc.payment_repo.create_payment = capture_create
        self.svc._allocate_and_update_invoice = AsyncMock()

        await self.svc.record_online_payment(
            school_id=_SCHOOL_ID, invoice_id=_INVOICE_ID,
            amount=Decimal("5000.00"),
            gateway_payment_id="pay_xyz",
            gateway_order_id="order_abc",
            academic_year_id=1, student_id=_STUDENT_ID,
            payment_date=dt.date.today(),
        )
        assert captured_data["is_offline"] is False
        assert captured_data["gateway_transaction_id"] == "pay_xyz"

    async def test_record_online_payment_returns_existing_when_gateway_id_known(self):
        invoice = make_invoice(status="issued", balance_due=Decimal("5000.00"))
        existing = make_payment()
        self.svc.invoice_repo.get_invoice = AsyncMock(return_value=invoice)
        self.svc.payment_repo.get_by_gateway_payment_id = AsyncMock(return_value=existing)
        self.svc.payment_repo.create_payment = AsyncMock()
        self.svc._allocate_and_update_invoice = AsyncMock()

        result = await self.svc.record_online_payment(
            school_id=_SCHOOL_ID, invoice_id=_INVOICE_ID,
            amount=Decimal("5000.00"),
            gateway_payment_id="pay_xyz",
            gateway_order_id="order_abc",
            academic_year_id=1, student_id=_STUDENT_ID,
            payment_date=dt.date.today(),
        )
        assert result is existing
        self.svc.payment_repo.create_payment.assert_not_awaited()
        self.svc._allocate_and_update_invoice.assert_not_awaited()


class TestPaymentServiceAllocationSequence:
    """
    Tests _allocate_and_update_invoice — the core 7-step allocation.
    This is the highest-risk method: balance_due refresh, PDF cache, status.
    """

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.finance.services.payment_service import PaymentService

        self.session = mock_session
        self.svc = PaymentService(mock_session)

    async def test_allocation_raises_over_allocation_error(self):
        """Payment has less unallocated than requested → PaymentOverAllocationError."""
        invoice = make_invoice(status="issued", balance_due=Decimal("5000.00"))

        # Payment only has ₹2000 unallocated
        self.svc.payment_repo.get_unallocated_amount = AsyncMock(
            return_value=Decimal("2000.00")
        )

        with pytest.raises(PaymentOverAllocationError):
            await self.svc._allocate_and_update_invoice(
                payment_id=_PAYMENT_ID,
                invoice=invoice,
                amount=Decimal("5000.00"),  # > 2000 available
                school_id=_SCHOOL_ID,
                component_id=None,
            )

    async def test_allocation_raises_amount_mismatch_when_exceeds_balance_due(self):
        """Amount > balance_due → PaymentAmountMismatchError."""
        invoice = make_invoice(status="issued", balance_due=Decimal("3000.00"))
        # Payment has plenty unallocated
        self.svc.payment_repo.get_unallocated_amount = AsyncMock(
            return_value=Decimal("10000.00")
        )

        with pytest.raises(PaymentAmountMismatchError):
            await self.svc._allocate_and_update_invoice(
                payment_id=_PAYMENT_ID,
                invoice=invoice,
                amount=Decimal("5000.00"),  # > balance_due 3000
                school_id=_SCHOOL_ID,
                component_id=None,
            )

    async def test_allocation_calls_increment_amount_paid_atomically(self):
        """Step 4: atomic increment of invoice.amount_paid via UPDATE."""
        invoice = make_invoice(status="issued", balance_due=Decimal("5000.00"))
        invoice.amount_paid = Decimal("0.00")

        self.svc.payment_repo.get_unallocated_amount = AsyncMock(
            return_value=Decimal("10000.00")
        )
        self.svc.allocation_repo.create_allocation = AsyncMock(
            return_value=make_payment_allocation()
        )
        self.svc.invoice_repo.increment_amount_paid = AsyncMock(return_value=invoice)
        self.svc.invoice_repo.update_status = AsyncMock(return_value=invoice)

        # After refresh, balance_due is 0 → status becomes 'paid'
        async def mock_refresh(obj, attrs):
            obj.balance_due = Decimal("0.00")

        self.session.refresh = mock_refresh

        await self.svc._allocate_and_update_invoice(
            payment_id=_PAYMENT_ID,
            invoice=invoice,
            amount=Decimal("5000.00"),
            school_id=_SCHOOL_ID,
            component_id=None,
        )

        self.svc.invoice_repo.increment_amount_paid.assert_awaited_once_with(
            invoice_id=invoice.id,
            school_id=_SCHOOL_ID,
            amount=Decimal("5000.00"),
        )

    async def test_allocation_invalidates_pdf_cache(self):
        """Step 6: invoice.invalidate_pdf_cache() called after allocation."""
        invoice = make_invoice(
            status="issued",
            balance_due=Decimal("5000.00"),
            pdf_r2_key="invoices/42/2025-26/1/INV001.pdf",
        )

        self.svc.payment_repo.get_unallocated_amount = AsyncMock(
            return_value=Decimal("10000.00")
        )
        self.svc.allocation_repo.create_allocation = AsyncMock(
            return_value=make_payment_allocation()
        )
        self.svc.invoice_repo.increment_amount_paid = AsyncMock(return_value=invoice)
        self.svc.invoice_repo.update_status = AsyncMock(return_value=invoice)

        async def mock_refresh(obj, attrs):
            obj.balance_due = Decimal("0.00")

        self.session.refresh = mock_refresh

        await self.svc._allocate_and_update_invoice(
            payment_id=_PAYMENT_ID,
            invoice=invoice,
            amount=Decimal("5000.00"),
            school_id=_SCHOOL_ID,
            component_id=None,
        )

        # PDF cache must be cleared
        assert invoice.pdf_r2_key is None

    async def test_allocation_creates_payment_allocation_record(self):
        """Step 3: PaymentAllocation inserted with correct data."""
        invoice = make_invoice(status="issued", balance_due=Decimal("5000.00"))

        self.svc.payment_repo.get_unallocated_amount = AsyncMock(
            return_value=Decimal("10000.00")
        )
        captured: list[dict] = []

        async def capture_allocation(school_id, data):
            captured.append(data)
            return make_payment_allocation()

        self.svc.allocation_repo.create_allocation = capture_allocation
        self.svc.invoice_repo.increment_amount_paid = AsyncMock(return_value=invoice)
        self.svc.invoice_repo.update_status = AsyncMock(return_value=invoice)

        async def mock_refresh(obj, attrs):
            obj.balance_due = Decimal("0.00")

        self.session.refresh = mock_refresh

        await self.svc._allocate_and_update_invoice(
            payment_id=_PAYMENT_ID,
            invoice=invoice,
            amount=Decimal("5000.00"),
            school_id=_SCHOOL_ID,
            component_id=None,
        )

        assert len(captured) == 1
        assert captured[0]["payment_id"] == _PAYMENT_ID
        assert captured[0]["invoice_id"] == invoice.id
        assert captured[0]["amount_allocated"] == Decimal("5000.00")


class TestPaymentServiceComputeNewStatus:
    """
    Tests _compute_new_status — the pure status transition logic.
    No DB needed.
    """

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.finance.services.payment_service import PaymentService

        self.svc = PaymentService(mock_session)

    def test_balance_due_zero_returns_paid(self):
        invoice = make_invoice(status="issued", balance_due=Decimal("0.00"))
        assert self.svc._compute_new_status(invoice) == "paid"

    def test_balance_due_positive_from_issued_returns_partial(self):
        invoice = make_invoice(status="issued", balance_due=Decimal("2000.00"))
        assert self.svc._compute_new_status(invoice) == "partial"

    def test_balance_due_positive_from_overdue_returns_partial(self):
        invoice = make_invoice(status="overdue", balance_due=Decimal("1000.00"))
        assert self.svc._compute_new_status(invoice) == "partial"

    def test_balance_due_positive_from_partial_stays_partial(self):
        invoice = make_invoice(status="partial", balance_due=Decimal("500.00"))
        assert self.svc._compute_new_status(invoice) == "partial"

    def test_balance_due_exactly_zero_decimal_returns_paid(self):
        invoice = make_invoice(status="partial", balance_due=Decimal("0.00"))
        assert self.svc._compute_new_status(invoice) == "paid"

    def test_balance_due_none_treated_as_zero(self):
        """balance_due=None edge case (before DB refresh)."""
        invoice = make_invoice(status="issued", balance_due=Decimal("0.00"))
        invoice.balance_due = None
        assert self.svc._compute_new_status(invoice) == "paid"


class TestPaymentServiceExplicitAllocation:
    """Tests allocate_payment_to_invoice for school_choice mode."""

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.finance.services.payment_service import PaymentService

        self.session = mock_session
        self.svc = PaymentService(mock_session)

    async def test_allocate_raises_not_found_when_invoice_missing(self):
        self.svc.invoice_repo.get_invoice = AsyncMock(return_value=None)
        with pytest.raises(ResourceNotFoundError):
            await self.svc.allocate_payment_to_invoice(
                school_id=_SCHOOL_ID,
                payment_id=_PAYMENT_ID,
                invoice_id=999,
                amount=Decimal("3000.00"),
            )

    async def test_allocate_calls_internal_allocation_and_commits(self):
        invoice = make_invoice(status="partial", balance_due=Decimal("5000.00"))
        self.svc.invoice_repo.get_invoice = AsyncMock(return_value=invoice)
        self.svc._allocate_and_update_invoice = AsyncMock()

        await self.svc.allocate_payment_to_invoice(
            school_id=_SCHOOL_ID,
            payment_id=_PAYMENT_ID,
            invoice_id=_INVOICE_ID,
            amount=Decimal("3000.00"),
            component_id=1,
        )
        self.svc._allocate_and_update_invoice.assert_awaited_once_with(
            payment_id=_PAYMENT_ID,
            invoice=invoice,
            amount=Decimal("3000.00"),
            school_id=_SCHOOL_ID,
            component_id=1,
        )
        self.session.commit.assert_awaited()
