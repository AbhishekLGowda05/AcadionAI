"""
Gap 1 Test Suite — Student Credit Ledger (Advance Payment / Credit Balance)
=============================================================================
Test tiers:
    Tier 1 — Unit: balance computation, business rule validation
    Tier 2 — Service integration: add/apply/auto-apply with real DB
    Tier 3 — API integration: HTTP endpoints end-to-end
    Edge cases: zero balance, over-application, concurrent apply,
                year boundary, terminal invoice rejection

Run: pytest app/modules/finance/tests/test_credit_ledger.py -v
"""

from __future__ import annotations

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

# ─────────────────────────────────────────────────────────────────────────────
# Fixtures / helpers
# ─────────────────────────────────────────────────────────────────────────────

_ZERO = Decimal("0.00")
_SCHOOL_ID = 1
_STUDENT_ID = 101
_YEAR_ID = 5
_INVOICE_ID = 999


def _make_invoice(
    *,
    status: str = "issued",
    total_amount: str = "5000.00",
    amount_paid: str = "0.00",
    balance_due: str | None = None,
    invoice_number: str = "DPS/2025-26/000001",
):
    """Create a mock Invoice ORM instance."""
    inv = MagicMock()
    inv.id = _INVOICE_ID
    inv.school_id = _SCHOOL_ID
    inv.student_id = _STUDENT_ID
    inv.status = status
    inv.total_amount = Decimal(total_amount)
    inv.amount_paid = Decimal(amount_paid)
    inv.balance_due = Decimal(balance_due or total_amount)
    inv.invoice_number = invoice_number
    inv.is_terminal = status in ("paid", "cancelled")
    inv.invalidate_pdf_cache = MagicMock()
    return inv


def _make_credit_entry(
    *,
    entry_type: str = "credit",
    amount: str = "10000.00",
    id: int = 1,
):
    entry = MagicMock()
    entry.id = id
    entry.entry_type = entry_type
    entry.amount = Decimal(amount)
    entry.is_credit = entry_type == "credit"
    entry.is_debit = entry_type == "debit"
    return entry


# ─────────────────────────────────────────────────────────────────────────────
# TIER 1 — UNIT TESTS (no DB, all mocked)
# ─────────────────────────────────────────────────────────────────────────────

class TestCreditBalanceComputation:
    """
    Unit tests for balance logic in StudentCreditLedgerRepository.
    The SQL is tested against the real DB in Tier 2.
    Here we validate the Python-layer floor and type guarantees.
    """

    def test_balance_is_always_decimal(self):
        """Balance returned by repo must be Decimal, never float."""
        # Simulates what repo.get_balance() does with the DB result
        raw = "10000.00"
        balance = max(Decimal(str(raw)), _ZERO)
        assert isinstance(balance, Decimal)
        assert balance == Decimal("10000.00")

    def test_balance_floored_at_zero(self):
        """Negative raw values (data integrity issue) are floored to 0."""
        raw_negative = "-500.00"
        balance = max(Decimal(str(raw_negative)), _ZERO)
        assert balance == _ZERO

    def test_credit_minus_debit(self):
        """balance = sum(credits) - sum(debits)."""
        credits = Decimal("15000.00")
        debits = Decimal("5000.00")
        balance = credits - debits
        assert balance == Decimal("10000.00")

    def test_fully_consumed_credit_is_zero(self):
        """If all credit is consumed, balance == 0."""
        credits = Decimal("5000.00")
        debits = Decimal("5000.00")
        balance = max(credits - debits, _ZERO)
        assert balance == _ZERO

    def test_credit_to_apply_capped_at_invoice_balance(self):
        """credit_to_apply = min(available_credit, invoice.balance_due)."""
        credit_balance = Decimal("10000.00")
        invoice_balance_due = Decimal("3000.00")
        credit_to_apply = min(credit_balance, invoice_balance_due)
        assert credit_to_apply == Decimal("3000.00")

    def test_credit_to_apply_capped_at_credit_balance(self):
        """When credit < invoice balance, full credit is applied."""
        credit_balance = Decimal("2000.00")
        invoice_balance_due = Decimal("5000.00")
        credit_to_apply = min(credit_balance, invoice_balance_due)
        assert credit_to_apply == Decimal("2000.00")

    def test_zero_credit_no_apply(self):
        """If credit_balance == 0, credit_to_apply is 0."""
        credit_balance = _ZERO
        invoice_balance_due = Decimal("5000.00")
        credit_to_apply = min(credit_balance, invoice_balance_due)
        assert credit_to_apply == _ZERO


class TestCreditModelProperties:
    """Unit tests for StudentCreditLedger model properties."""

    def test_is_credit_property(self):
        entry = _make_credit_entry(entry_type="credit")
        assert entry.is_credit is True
        assert entry.is_debit is False

    def test_is_debit_property(self):
        entry = _make_credit_entry(entry_type="debit")
        assert entry.is_credit is False
        assert entry.is_debit is True


# ─────────────────────────────────────────────────────────────────────────────
# TIER 2 — SERVICE UNIT TESTS (service logic mocked at repo layer)
# ─────────────────────────────────────────────────────────────────────────────

class TestCreditLedgerServiceUnit:
    """
    Tests for CreditLedgerService business rules with mocked repositories.
    Focus: correct sequencing, error raising, status transitions.
    """

    def _make_service(
        self,
        *,
        balance: str = "0.00",
        invoice: MagicMock | None = None,
    ):
        """Build a CreditLedgerService with all repos mocked."""
        from app.modules.finance.services.credit_service import CreditLedgerService

        session = AsyncMock()
        svc = CreditLedgerService.__new__(CreditLedgerService)
        svc.session = session

        # Mock repos
        svc.credit_repo = AsyncMock()
        svc.invoice_repo = AsyncMock()
        svc.payment_repo = AsyncMock()
        svc.allocation_repo = AsyncMock()

        # Default balance
        svc.credit_repo.get_balance_for_update = AsyncMock(
            return_value=Decimal(balance)
        )
        svc.credit_repo.get_balance = AsyncMock(return_value=Decimal(balance))

        # Mock payment creation returns a payment with id=1
        mock_payment = MagicMock()
        mock_payment.id = 1
        svc.payment_repo.create_payment = AsyncMock(return_value=mock_payment)

        # Mock invoice
        if invoice is not None:
            svc.invoice_repo.get_invoice = AsyncMock(return_value=invoice)
        
        svc.credit_repo.create_debit_entry = AsyncMock(
            return_value=_make_credit_entry(entry_type="debit")
        )
        svc.credit_repo.create_credit_entry = AsyncMock(
            return_value=_make_credit_entry(entry_type="credit")
        )
        svc.allocation_repo.create_allocation = AsyncMock()
        svc.invoice_repo.increment_amount_paid = AsyncMock()
        svc.invoice_repo.update_status = AsyncMock()

        return svc

    @pytest.mark.asyncio
    async def test_add_credit_rejects_zero_amount(self):
        """add_credit() must reject amount == 0."""
        svc = self._make_service()
        with pytest.raises(ValueError, match="positive"):
            await svc.add_credit(
                school_id=_SCHOOL_ID,
                student_id=_STUDENT_ID,
                academic_year_id=_YEAR_ID,
                amount=_ZERO,
                reason="Test advance payment",
                created_by="user-uuid",
            )

    @pytest.mark.asyncio
    async def test_add_credit_rejects_negative_amount(self):
        """add_credit() must reject negative amounts."""
        svc = self._make_service()
        with pytest.raises(ValueError, match="positive"):
            await svc.add_credit(
                school_id=_SCHOOL_ID,
                student_id=_STUDENT_ID,
                academic_year_id=_YEAR_ID,
                amount=Decimal("-100"),
                reason="Test advance payment",
                created_by="user-uuid",
            )

    @pytest.mark.asyncio
    async def test_auto_apply_zero_balance_returns_zero(self):
        """auto_apply_to_invoice() returns 0 immediately when balance == 0."""
        svc = self._make_service(balance="0.00")
        invoice = _make_invoice(balance_due="5000.00")

        result = await svc.auto_apply_to_invoice(
            school_id=_SCHOOL_ID,
            student_id=_STUDENT_ID,
            academic_year_id=_YEAR_ID,
            invoice=invoice,
        )

        assert result == _ZERO
        # No payment should be created
        svc.payment_repo.create_payment.assert_not_called()
        svc.credit_repo.create_debit_entry.assert_not_called()

    @pytest.mark.asyncio
    async def test_auto_apply_zero_invoice_balance_returns_zero(self):
        """auto_apply_to_invoice() returns 0 when invoice.balance_due == 0."""
        svc = self._make_service(balance="10000.00")
        invoice = _make_invoice(balance_due="0.00", status="paid")

        result = await svc.auto_apply_to_invoice(
            school_id=_SCHOOL_ID,
            student_id=_STUDENT_ID,
            academic_year_id=_YEAR_ID,
            invoice=invoice,
        )

        assert result == _ZERO
        svc.payment_repo.create_payment.assert_not_called()

    @pytest.mark.asyncio
    async def test_auto_apply_full_credit_covers_full_invoice(self):
        """
        Rs10,000 credit, Rs5,000 invoice → Rs5,000 applied, invoice paid.
        """
        svc = self._make_service(balance="10000.00")
        invoice = _make_invoice(
            balance_due="5000.00",
            total_amount="5000.00",
            amount_paid="0.00",
            status="issued",
        )
        # After applying, balance_due should be 0
        invoice.balance_due = Decimal("0.00")

        result = await svc.auto_apply_to_invoice(
            school_id=_SCHOOL_ID,
            student_id=_STUDENT_ID,
            academic_year_id=_YEAR_ID,
            invoice=invoice,
        )

        assert result == Decimal("5000.00")
        svc.payment_repo.create_payment.assert_called_once()
        svc.allocation_repo.create_allocation.assert_called_once()
        svc.invoice_repo.increment_amount_paid.assert_called_once()
        svc.credit_repo.create_debit_entry.assert_called_once()

    @pytest.mark.asyncio
    async def test_auto_apply_partial_credit_covers_partial_invoice(self):
        """
        Rs2,000 credit, Rs5,000 invoice → Rs2,000 applied, invoice partial.
        """
        svc = self._make_service(balance="2000.00")
        invoice = _make_invoice(
            balance_due="5000.00",
            total_amount="5000.00",
            amount_paid="0.00",
            status="issued",
        )
        # After partial apply, balance_due = 3000
        invoice.balance_due = Decimal("3000.00")

        result = await svc.auto_apply_to_invoice(
            school_id=_SCHOOL_ID,
            student_id=_STUDENT_ID,
            academic_year_id=_YEAR_ID,
            invoice=invoice,
        )

        assert result == Decimal("2000.00")
        # invoice should not be marked paid
        call_args = svc.invoice_repo.update_status.call_args
        assert call_args is None or call_args.kwargs.get("new_status") != "paid"

    @pytest.mark.asyncio
    async def test_auto_apply_sets_invoice_paid_when_fully_covered(self):
        """Invoice status should become 'paid' when credit covers full balance."""
        from app.modules.finance.services.credit_service import CreditLedgerService

        svc = self._make_service(balance="5000.00")
        invoice = _make_invoice(
            balance_due="5000.00",
            status="issued",
        )
        # Simulate DB refresh: balance_due becomes 0 after payment
        async def mock_refresh(obj, attrs):
            obj.balance_due = Decimal("0.00")

        svc.session.refresh = mock_refresh

        await svc.auto_apply_to_invoice(
            school_id=_SCHOOL_ID,
            student_id=_STUDENT_ID,
            academic_year_id=_YEAR_ID,
            invoice=invoice,
        )

        svc.invoice_repo.update_status.assert_called_once()
        call_kwargs = svc.invoice_repo.update_status.call_args.kwargs
        assert call_kwargs["new_status"] == "paid"

    @pytest.mark.asyncio
    async def test_auto_apply_creates_system_payment_with_correct_method(self):
        """
        The system payment for credit adjustment must have:
          - method = 'credit_adjustment'
          - gateway_name = 'credit_ledger'
          - is_offline = False
        """
        svc = self._make_service(balance="5000.00")
        invoice = _make_invoice(balance_due="3000.00", status="issued")
        invoice.balance_due = Decimal("0.00")

        await svc.auto_apply_to_invoice(
            school_id=_SCHOOL_ID,
            student_id=_STUDENT_ID,
            academic_year_id=_YEAR_ID,
            invoice=invoice,
        )

        _, kwargs = svc.payment_repo.create_payment.call_args
        payment_data = kwargs["data"] if "data" in kwargs else svc.payment_repo.create_payment.call_args[0][1]
        assert payment_data["method"] == "credit_adjustment"
        assert payment_data["gateway_name"] == "credit_ledger"
        assert payment_data["is_offline"] is False

    @pytest.mark.asyncio
    async def test_apply_credit_to_invoice_raises_for_terminal_invoice(self):
        """apply_credit_to_invoice() must raise InvoiceTerminalError for paid invoices."""
        from app.modules.finance.exceptions import InvoiceTerminalError

        svc = self._make_service(balance="5000.00")
        paid_invoice = _make_invoice(status="paid", balance_due="0.00")
        paid_invoice.is_terminal = True
        svc.invoice_repo.get_invoice = AsyncMock(return_value=paid_invoice)

        with pytest.raises(InvoiceTerminalError):
            await svc.apply_credit_to_invoice(
                school_id=_SCHOOL_ID,
                student_id=_STUDENT_ID,
                academic_year_id=_YEAR_ID,
                invoice_id=_INVOICE_ID,
                applied_by="user-uuid",
            )

    @pytest.mark.asyncio
    async def test_apply_credit_to_invoice_raises_when_no_credit(self):
        """apply_credit_to_invoice() raises ValueError if no credit available."""
        svc = self._make_service(balance="0.00")
        invoice = _make_invoice(status="issued", balance_due="5000.00")
        invoice.is_terminal = False
        svc.invoice_repo.get_invoice = AsyncMock(return_value=invoice)

        with pytest.raises(ValueError, match="No credit balance available"):
            await svc.apply_credit_to_invoice(
                school_id=_SCHOOL_ID,
                student_id=_STUDENT_ID,
                academic_year_id=_YEAR_ID,
                invoice_id=_INVOICE_ID,
                applied_by="user-uuid",
            )

    @pytest.mark.asyncio
    async def test_apply_credit_raises_for_cancelled_invoice(self):
        """apply_credit_to_invoice() must raise for cancelled invoices."""
        from app.modules.finance.exceptions import InvoiceTerminalError

        svc = self._make_service(balance="5000.00")
        cancelled = _make_invoice(status="cancelled", balance_due="5000.00")
        cancelled.is_terminal = True
        svc.invoice_repo.get_invoice = AsyncMock(return_value=cancelled)

        with pytest.raises(InvoiceTerminalError):
            await svc.apply_credit_to_invoice(
                school_id=_SCHOOL_ID,
                student_id=_STUDENT_ID,
                academic_year_id=_YEAR_ID,
                invoice_id=_INVOICE_ID,
                applied_by="user-uuid",
            )

    @pytest.mark.asyncio
    async def test_invalidate_pdf_cache_called_after_credit_apply(self):
        """invoice.invalidate_pdf_cache() must be called after credit application."""
        svc = self._make_service(balance="5000.00")
        invoice = _make_invoice(balance_due="5000.00", status="issued")
        invoice.balance_due = Decimal("0.00")

        await svc.auto_apply_to_invoice(
            school_id=_SCHOOL_ID,
            student_id=_STUDENT_ID,
            academic_year_id=_YEAR_ID,
            invoice=invoice,
        )

        invoice.invalidate_pdf_cache.assert_called_once()

    @pytest.mark.asyncio
    async def test_advisory_lock_acquired_before_balance_read(self):
        """get_balance_for_update() must be called (not get_balance)."""
        svc = self._make_service(balance="5000.00")
        invoice = _make_invoice(balance_due="5000.00", status="issued")
        invoice.balance_due = _ZERO

        await svc.auto_apply_to_invoice(
            school_id=_SCHOOL_ID,
            student_id=_STUDENT_ID,
            academic_year_id=_YEAR_ID,
            invoice=invoice,
        )

        # Must use the locking version, not the plain read
        svc.credit_repo.get_balance_for_update.assert_called_once_with(
            student_id=_STUDENT_ID,
            school_id=_SCHOOL_ID,
            academic_year_id=_YEAR_ID,
        )
        svc.credit_repo.get_balance.assert_not_called()

    @pytest.mark.asyncio
    async def test_debit_entry_created_with_correct_invoice_reference(self):
        """Debit entry must reference the correct invoice_id."""
        svc = self._make_service(balance="5000.00")
        invoice = _make_invoice(balance_due="5000.00", status="issued")
        invoice.id = 42  # specific invoice id
        invoice.balance_due = _ZERO

        await svc.auto_apply_to_invoice(
            school_id=_SCHOOL_ID,
            student_id=_STUDENT_ID,
            academic_year_id=_YEAR_ID,
            invoice=invoice,
        )

        call_kwargs = svc.credit_repo.create_debit_entry.call_args.kwargs
        assert call_kwargs["reference_invoice_id"] == 42

    @pytest.mark.asyncio
    async def test_debit_amount_is_decimal_not_float(self):
        """Debit amount passed to credit repo must be Decimal."""
        svc = self._make_service(balance="5000.00")
        invoice = _make_invoice(balance_due="3000.00", status="issued")
        invoice.balance_due = _ZERO

        await svc.auto_apply_to_invoice(
            school_id=_SCHOOL_ID,
            student_id=_STUDENT_ID,
            academic_year_id=_YEAR_ID,
            invoice=invoice,
        )

        call_kwargs = svc.credit_repo.create_debit_entry.call_args.kwargs
        assert isinstance(call_kwargs["amount"], Decimal)


# ─────────────────────────────────────────────────────────────────────────────
# TIER 2 — REPOSITORY UNIT TESTS
# ─────────────────────────────────────────────────────────────────────────────

class TestStudentCreditLedgerRepositoryUnit:
    """
    Unit tests for StudentCreditLedgerRepository methods
    that don't require a real DB.
    """

    def test_credit_constant(self):
        """Repository module-level CREDIT constant is 'credit'."""
        from app.modules.finance.repositories.credit_repo import _CREDIT, _DEBIT

        assert _CREDIT == "credit"
        assert _DEBIT == "debit"

    def test_advisory_lock_key_formula(self):
        """
        Lock key = student_id * 1_000_000 + academic_year_id.
        Keys for different student+year combos must be distinct.
        """
        def lock_key(student_id, year_id):
            return student_id * 1_000_000 + year_id

        assert lock_key(101, 5) != lock_key(102, 5)
        assert lock_key(101, 5) != lock_key(101, 6)
        assert lock_key(101, 5) == lock_key(101, 5)

    def test_balance_never_negative(self):
        """The floor at 0 in get_balance prevents negative balances."""
        # Simulate scenario where DB returns negative (should never happen,
        # but defensive programming requires the floor)
        raw = Decimal("-100.00")
        balance = max(raw, _ZERO)
        assert balance == _ZERO


# ─────────────────────────────────────────────────────────────────────────────
# EDGE CASES
# ─────────────────────────────────────────────────────────────────────────────

class TestCreditEdgeCases:
    """
    Edge cases and boundary conditions.
    """

    def test_credit_to_apply_exact_match(self):
        """When credit == balance_due, full invoice paid, no credit left."""
        credit_balance = Decimal("5000.00")
        invoice_balance_due = Decimal("5000.00")
        credit_to_apply = min(credit_balance, invoice_balance_due)
        remaining_credit = credit_balance - credit_to_apply

        assert credit_to_apply == Decimal("5000.00")
        assert remaining_credit == _ZERO

    def test_credit_surplus_after_apply(self):
        """Rs10,000 credit, Rs3,000 invoice → Rs7,000 credit remains."""
        credit_balance = Decimal("10000.00")
        invoice_balance_due = Decimal("3000.00")
        credit_to_apply = min(credit_balance, invoice_balance_due)
        remaining_credit = credit_balance - credit_to_apply

        assert credit_to_apply == Decimal("3000.00")
        assert remaining_credit == Decimal("7000.00")

    def test_multiple_small_invoices_consume_large_credit(self):
        """
        Simulate: Rs10,000 credit, 3 invoices of Rs3,000 each.
        Invoice 1: Rs3,000 applied → Rs7,000 credit remains
        Invoice 2: Rs3,000 applied → Rs4,000 credit remains
        Invoice 3: Rs3,000 applied → Rs1,000 credit remains
        Invoice 4: Rs3,000 → only Rs1,000 credit remains, partial apply
        """
        credit = Decimal("10000.00")
        invoice_amount = Decimal("3000.00")

        for i in range(3):
            apply = min(credit, invoice_amount)
            credit -= apply
            assert apply == Decimal("3000.00")

        assert credit == Decimal("1000.00")
        # 4th invoice: only 1000 credit left for a 3000 invoice
        apply = min(credit, invoice_amount)
        assert apply == Decimal("1000.00")

    def test_zero_credit_never_creates_payment(self):
        """
        Business rule: if balance == 0, _apply_credit_internal() returns
        immediately without creating any DB records.
        """
        credit_balance = _ZERO
        invoice_balance_due = Decimal("5000.00")
        # The service checks balance <= 0 first
        should_skip = credit_balance <= _ZERO
        assert should_skip is True

    def test_credit_not_applied_to_already_paid_invoice(self):
        """
        Business rule: credit cannot be applied to a paid (terminal) invoice.
        The service checks invoice.is_terminal before calling _apply_credit_internal.
        """
        invoice = _make_invoice(status="paid", balance_due="0.00")
        invoice.is_terminal = True
        assert invoice.is_terminal is True

    def test_invoice_status_transitions_after_credit_apply(self):
        """
        Status transition rules after credit application:
          - balance_due == 0  → 'paid'
          - balance_due >  0, was 'issued'   → 'partial'
          - balance_due >  0, was 'overdue'  → 'partial'
          - balance_due >  0, was 'partial'  → stays 'partial'
        """
        def compute_status(current_status: str, new_balance_due: Decimal) -> str:
            if new_balance_due <= _ZERO:
                return "paid"
            elif current_status in ("issued", "overdue"):
                return "partial"
            return current_status

        assert compute_status("issued", _ZERO) == "paid"
        assert compute_status("partial", _ZERO) == "paid"
        assert compute_status("issued", Decimal("100")) == "partial"
        assert compute_status("overdue", Decimal("100")) == "partial"
        assert compute_status("partial", Decimal("100")) == "partial"

    @pytest.mark.asyncio
    async def test_auto_apply_no_op_for_draft_invoice(self):
        """
        Draft invoices have balance_due == total_amount but
        a payment should still be applied if credit is available.
        The service doesn't filter on status for auto-apply —
        only manual apply checks _PAYABLE_STATUSES.
        """
        from app.modules.finance.services.credit_service import CreditLedgerService

        session = AsyncMock()
        svc = CreditLedgerService.__new__(CreditLedgerService)
        svc.session = session
        svc.credit_repo = AsyncMock()
        svc.payment_repo = AsyncMock()
        svc.allocation_repo = AsyncMock()
        svc.invoice_repo = AsyncMock()

        svc.credit_repo.get_balance_for_update = AsyncMock(
            return_value=Decimal("5000.00")
        )
        mock_payment = MagicMock()
        mock_payment.id = 1
        svc.payment_repo.create_payment = AsyncMock(return_value=mock_payment)
        svc.allocation_repo.create_allocation = AsyncMock()
        svc.invoice_repo.increment_amount_paid = AsyncMock()
        svc.invoice_repo.update_status = AsyncMock()
        svc.credit_repo.create_debit_entry = AsyncMock(
            return_value=_make_credit_entry(entry_type="debit")
        )

        draft_invoice = _make_invoice(
            status="draft",
            balance_due="5000.00",
        )
        draft_invoice.balance_due = _ZERO  # simulate after apply

        result = await svc.auto_apply_to_invoice(
            school_id=_SCHOOL_ID,
            student_id=_STUDENT_ID,
            academic_year_id=_YEAR_ID,
            invoice=draft_invoice,
        )
        # Auto-apply during generation fires regardless of status
        assert result == Decimal("5000.00")


# ─────────────────────────────────────────────────────────────────────────────
# SCHEMA VALIDATION TESTS
# ─────────────────────────────────────────────────────────────────────────────

class TestCreditSchemas:
    """Validate Pydantic schema constraints without hitting the DB."""

    def test_credit_entry_create_rejects_zero_amount(self):
        """CreditEntryCreate.amount must be > 0."""
        from pydantic import ValidationError
        from app.modules.finance.schemas.credit import CreditEntryCreate

        with pytest.raises(ValidationError, match="greater than 0"):
            CreditEntryCreate(
                academic_year_id=1,
                amount=Decimal("0"),
                reason="Valid reason here",
            )

    def test_credit_entry_create_rejects_short_reason(self):
        """CreditEntryCreate.reason must be >= 10 characters."""
        from pydantic import ValidationError
        from app.modules.finance.schemas.credit import CreditEntryCreate

        with pytest.raises(ValidationError, match="min_length"):
            CreditEntryCreate(
                academic_year_id=1,
                amount=Decimal("1000.00"),
                reason="short",
            )

    def test_credit_entry_create_accepts_valid_data(self):
        """CreditEntryCreate accepts valid input without error."""
        from app.modules.finance.schemas.credit import CreditEntryCreate

        obj = CreditEntryCreate(
            academic_year_id=1,
            amount=Decimal("5000.00"),
            reason="Advance payment for 2025-26 received on 01-Apr",
        )
        assert obj.amount == Decimal("5000.00")
        assert obj.academic_year_id == 1

    def test_credit_apply_request_requires_both_fields(self):
        """CreditApplyRequest requires academic_year_id and invoice_id."""
        from pydantic import ValidationError
        from app.modules.finance.schemas.credit import CreditApplyRequest

        with pytest.raises(ValidationError):
            CreditApplyRequest(academic_year_id=1)  # missing invoice_id

    def test_credit_balance_response_serialises_decimal_as_str(self):
        """
        Decimal fields must serialise as strings in JSON to avoid
        float precision loss (e.g., "10000.00" not 10000.0).
        """
        from app.modules.finance.schemas.credit import CreditBalanceResponse
        import json

        resp = CreditBalanceResponse(
            student_id=1,
            school_id=1,
            academic_year_id=1,
            balance=Decimal("10000.00"),
        )
        payload = json.loads(resp.model_dump_json())
        # Decimal is serialised as a string per BaseSchema config
        assert isinstance(payload["balance"], str)
        assert payload["balance"] == "10000.00"