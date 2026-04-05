"""
Finance Module — Model Unit Tests
===================================
Tests ORM model properties, helper methods, and invariants.
No DB required — pure Python unit tests.

Covers:
  - Invoice: is_terminal, is_outstanding, has_cached_pdf, invalidate_pdf_cache
  - FeeLateFeeLog: is_pending, is_applied, is_terminal, effective_amount
  - ExpenseVoucher: is_pending, is_approved, is_rejected, is_terminal
  - Payment: is_completed, is_online, total_allocated, unallocated_amount
  - FeeTemplateComponent: effective_gst_rate, applies_to_term
  - FeePaymentPolicy: has_late_fee
  - StudentFeeOverride: is_removal, is_amount_override, is_effective_on
  - Discount: is_percentage, is_component_scoped, compute_discount_amount
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest


# =====================================================================
#  Invoice Model
# =====================================================================


class TestInvoiceModel:

    def _invoice(self, **kwargs):
        from app.modules.finance.models import Invoice
        class _InvoiceProxy:
            is_terminal = Invoice.is_terminal
            is_outstanding = Invoice.is_outstanding
            has_cached_pdf = Invoice.has_cached_pdf
            invalidate_pdf_cache = Invoice.invalidate_pdf_cache
        defaults = {
            "id": 1,
            "status": "issued",
            "total_amount": Decimal("15000.00"),
            "amount_paid": Decimal("0.00"),
            "balance_due": Decimal("15000.00"),
            "pdf_r2_key": None,
            "pdf_generated_at": None,
            "notes": None,
        }
        inv = _InvoiceProxy()
        for k, v in {**defaults, **kwargs}.items():
            setattr(inv, k, v)
        return inv

    def test_is_terminal_false_for_issued(self):
        inv = self._invoice(status="issued")
        assert inv.is_terminal is False

    def test_is_terminal_false_for_partial(self):
        inv = self._invoice(status="partial")
        assert inv.is_terminal is False

    def test_is_terminal_false_for_overdue(self):
        inv = self._invoice(status="overdue")
        assert inv.is_terminal is False

    def test_is_terminal_true_for_paid(self):
        inv = self._invoice(status="paid")
        assert inv.is_terminal is True

    def test_is_terminal_true_for_cancelled(self):
        inv = self._invoice(status="cancelled")
        assert inv.is_terminal is True

    def test_is_outstanding_true_for_issued(self):
        inv = self._invoice(status="issued")
        assert inv.is_outstanding is True

    def test_is_outstanding_true_for_partial(self):
        inv = self._invoice(status="partial")
        assert inv.is_outstanding is True

    def test_is_outstanding_true_for_overdue(self):
        inv = self._invoice(status="overdue")
        assert inv.is_outstanding is True

    def test_is_outstanding_false_for_paid(self):
        inv = self._invoice(status="paid")
        assert inv.is_outstanding is False

    def test_is_outstanding_false_for_cancelled(self):
        inv = self._invoice(status="cancelled")
        assert inv.is_outstanding is False

    def test_has_cached_pdf_false_when_key_is_none(self):
        inv = self._invoice(pdf_r2_key=None)
        assert inv.has_cached_pdf is False

    def test_has_cached_pdf_true_when_key_set(self):
        inv = self._invoice(pdf_r2_key="invoices/42/2025-26/1/INV001.pdf")
        assert inv.has_cached_pdf is True

    def test_invalidate_pdf_cache_clears_key_and_timestamp(self):
        inv = self._invoice(
            pdf_r2_key="invoices/42/2025-26/1/INV001.pdf",
            pdf_generated_at=dt.datetime.now(dt.timezone.utc),
        )
        inv.invalidate_pdf_cache()
        assert inv.pdf_r2_key is None
        assert inv.pdf_generated_at is None

    def test_invalidate_pdf_cache_idempotent_when_already_none(self):
        inv = self._invoice(pdf_r2_key=None, pdf_generated_at=None)
        inv.invalidate_pdf_cache()  # Should not raise
        assert inv.pdf_r2_key is None


# =====================================================================
#  FeeLateFeeLog Model
# =====================================================================


class TestFeeLateFeeLogModel:

    def _log(self, **kwargs):
        from app.modules.finance.models import FeeLateFeeLog
        class _LateFeeLogProxy:
            is_pending = FeeLateFeeLog.is_pending
            is_applied = FeeLateFeeLog.is_applied
            is_terminal = FeeLateFeeLog.is_terminal
            effective_amount = FeeLateFeeLog.effective_amount
        defaults = {
            "id": 1,
            "status": "pending",
            "computed_amount": Decimal("100.00"),
            "applied_amount": Decimal("0.00"),
            "waived_amount": Decimal("0.00"),
            "is_waived": False,
        }
        log = _LateFeeLogProxy()
        for k, v in {**defaults, **kwargs}.items():
            setattr(log, k, v)
        return log

    def test_is_pending_true(self):
        log = self._log(status="pending")
        assert log.is_pending is True

    def test_is_pending_false_for_applied(self):
        log = self._log(status="applied")
        assert log.is_pending is False

    def test_is_applied_true(self):
        log = self._log(status="applied")
        assert log.is_applied is True

    def test_is_terminal_true_for_applied(self):
        log = self._log(status="applied")
        assert log.is_terminal is True

    def test_is_terminal_true_for_waived(self):
        log = self._log(status="waived")
        assert log.is_terminal is True

    def test_is_terminal_false_for_pending(self):
        log = self._log(status="pending")
        assert log.is_terminal is False

    def test_effective_amount_pending_returns_computed(self):
        log = self._log(status="pending", computed_amount=Decimal("150.00"))
        assert log.effective_amount == Decimal("150.00")

    def test_effective_amount_applied_returns_applied(self):
        log = self._log(
            status="applied",
            applied_amount=Decimal("120.00"),
            computed_amount=Decimal("150.00"),
        )
        assert log.effective_amount == Decimal("120.00")

    def test_effective_amount_waived_returns_zero(self):
        log = self._log(status="waived", computed_amount=Decimal("150.00"))
        assert log.effective_amount == Decimal("0.00")


# =====================================================================
#  ExpenseVoucher Model
# =====================================================================


class TestExpenseVoucherModel:

    def _voucher(self, status: str = "pending"):
        from app.modules.finance.models import ExpenseVoucher
        class _ExpenseVoucherProxy:
            is_pending = ExpenseVoucher.is_pending
            is_approved = ExpenseVoucher.is_approved
            is_rejected = ExpenseVoucher.is_rejected
            is_terminal = ExpenseVoucher.is_terminal
        v = _ExpenseVoucherProxy()
        v.id = 1
        v.status = status
        return v

    def test_is_pending_true(self):
        assert self._voucher("pending").is_pending is True

    def test_is_pending_false_for_approved(self):
        assert self._voucher("approved").is_pending is False

    def test_is_approved_true(self):
        assert self._voucher("approved").is_approved is True

    def test_is_approved_false_for_pending(self):
        assert self._voucher("pending").is_approved is False

    def test_is_rejected_true(self):
        assert self._voucher("rejected").is_rejected is True

    def test_is_terminal_true_for_approved(self):
        assert self._voucher("approved").is_terminal is True

    def test_is_terminal_true_for_rejected(self):
        assert self._voucher("rejected").is_terminal is True

    def test_is_terminal_false_for_pending(self):
        assert self._voucher("pending").is_terminal is False


# =====================================================================
#  Payment Model
# =====================================================================


class TestPaymentModel:

    def _payment(self, **kwargs):
        from app.modules.finance.models import Payment
        class _PaymentProxy:
            is_completed = Payment.is_completed
            is_online = Payment.is_online
            total_allocated = Payment.total_allocated
            unallocated_amount = Payment.unallocated_amount

        class MockAllocation:
            def __init__(self, amount):
                self.amount_allocated = amount

        defaults = {
            "id": 1,
            "status": "completed",
            "is_offline": True,
            "amount": Decimal("5000.00"),
            "allocations": [],
        }
        p = _PaymentProxy()
        for k, v in {**defaults, **kwargs}.items():
            setattr(p, k, v)
        return p

    def test_is_completed_true(self):
        p = self._payment(status="completed")
        assert p.is_completed is True

    def test_is_completed_false_for_pending(self):
        p = self._payment(status="pending")
        assert p.is_completed is False

    def test_is_online_false_when_offline(self):
        p = self._payment(is_offline=True)
        assert p.is_online is False

    def test_is_online_true_when_not_offline(self):
        p = self._payment(is_offline=False)
        assert p.is_online is True

    def test_total_allocated_sums_allocations(self):
        class PaymentAllocation:
            pass
        a1 = PaymentAllocation()
        a1.amount_allocated = Decimal("3000.00")
        a2 = PaymentAllocation()
        a2.amount_allocated = Decimal("2000.00")

        p = self._payment(allocations=[a1, a2], amount=Decimal("5000.00"))
        assert p.total_allocated == Decimal("5000.00")

    def test_total_allocated_zero_with_no_allocations(self):
        p = self._payment(allocations=[])
        assert p.total_allocated == Decimal("0.00")

    def test_unallocated_amount_calculation(self):
        class PaymentAllocation:
            pass
        a = PaymentAllocation()
        a.amount_allocated = Decimal("3000.00")

        p = self._payment(allocations=[a], amount=Decimal("5000.00"))
        assert p.unallocated_amount == Decimal("2000.00")


# =====================================================================
#  FeeTemplateComponent Model
# =====================================================================


class TestFeeTemplateComponentModel:

    def _ftc(self, **kwargs):
        from app.modules.finance.models import FeeTemplateComponent, FeeComponent
        class _FeeTemplateComponentProxy:
            effective_gst_rate = FeeTemplateComponent.effective_gst_rate
            applies_to_term = FeeTemplateComponent.applies_to_term
        class _FeeComponentProxy:
            pass

        comp = _FeeComponentProxy()
        comp.gst_rate = Decimal(kwargs.pop("component_gst_rate", "5.00"))
        defaults = {
            "id": 1,
            "template_id": 1,
            "component_id": 1,
            "amount": Decimal("1000.00"),
            "gst_rate_override": None,
            "applicable_terms": None,
            "component": comp,
        }
        ftc = _FeeTemplateComponentProxy()
        for k, v in {**defaults, **kwargs}.items():
            setattr(ftc, k, v)
        return ftc

    def test_effective_gst_rate_uses_override_when_set(self):
        ftc = self._ftc(gst_rate_override=Decimal("12.00"), component_gst_rate="5.00")
        assert ftc.effective_gst_rate() == Decimal("12.00")

    def test_effective_gst_rate_falls_back_to_component(self):
        ftc = self._ftc(gst_rate_override=None, component_gst_rate="5.00")
        assert ftc.effective_gst_rate() == Decimal("5.00")

    def test_applies_to_term_true_when_applicable_terms_none(self):
        ftc = self._ftc(applicable_terms=None)
        assert ftc.applies_to_term(1) is True
        assert ftc.applies_to_term(2) is True
        assert ftc.applies_to_term(99) is True

    def test_applies_to_term_true_when_term_in_list(self):
        ftc = self._ftc(applicable_terms=[1])
        assert ftc.applies_to_term(1) is True

    def test_applies_to_term_false_when_term_not_in_list(self):
        ftc = self._ftc(applicable_terms=[1])
        assert ftc.applies_to_term(2) is False

    def test_applies_to_term_multi_term(self):
        ftc = self._ftc(applicable_terms=[1, 3])
        assert ftc.applies_to_term(1) is True
        assert ftc.applies_to_term(2) is False
        assert ftc.applies_to_term(3) is True


# =====================================================================
#  FeePaymentPolicy Model
# =====================================================================


class TestFeePaymentPolicyModel:

    def _policy(self, **kwargs):
        from app.modules.finance.models import FeePaymentPolicy
        class _FeePaymentPolicyProxy:
            has_late_fee = FeePaymentPolicy.has_late_fee
        defaults = {
            "late_fee_type": "flat_per_day",
            "late_fee_value": Decimal("10.00"),
        }
        p = _FeePaymentPolicyProxy()
        for k, v in {**defaults, **kwargs}.items():
            setattr(p, k, v)
        return p

    def test_has_late_fee_true_for_flat_per_day_with_value(self):
        p = self._policy(late_fee_type="flat_per_day", late_fee_value=Decimal("10.00"))
        assert p.has_late_fee is True

    def test_has_late_fee_false_for_none_type(self):
        p = self._policy(late_fee_type="none", late_fee_value=Decimal("10.00"))
        assert p.has_late_fee is False

    def test_has_late_fee_false_when_value_is_zero(self):
        p = self._policy(late_fee_type="flat_per_day", late_fee_value=Decimal("0.00"))
        assert p.has_late_fee is False

    def test_has_late_fee_true_for_pct_per_month(self):
        p = self._policy(late_fee_type="pct_per_month", late_fee_value=Decimal("2.00"))
        assert p.has_late_fee is True


# =====================================================================
#  StudentFeeOverride Model
# =====================================================================


class TestStudentFeeOverrideModel:

    def _override(self, **kwargs):
        from app.modules.finance.models import StudentFeeOverride
        class _StudentFeeOverrideProxy:
            is_removal = StudentFeeOverride.is_removal
            is_amount_override = StudentFeeOverride.is_amount_override
            is_effective_on = StudentFeeOverride.is_effective_on
        defaults = {
            "id": 1,
            "override_type": "remove",
            "is_active": True,
            "effective_from": dt.date(2026, 4, 1),
            "effective_to": None,
        }
        o = _StudentFeeOverrideProxy()
        for k, v in {**defaults, **kwargs}.items():
            setattr(o, k, v)
        return o

    def test_is_removal_true(self):
        o = self._override(override_type="remove")
        assert o.is_removal is True

    def test_is_removal_false_for_amount_override(self):
        o = self._override(override_type="amount_override")
        assert o.is_removal is False

    def test_is_amount_override_true(self):
        o = self._override(override_type="amount_override")
        assert o.is_amount_override is True

    def test_is_effective_on_true_when_within_range(self):
        o = self._override(
            is_active=True,
            effective_from=dt.date(2026, 4, 1),
            effective_to=dt.date(2026, 12, 31),
        )
        assert o.is_effective_on(dt.date(2026, 6, 15)) is True

    def test_is_effective_on_false_when_inactive(self):
        o = self._override(is_active=False)
        assert o.is_effective_on(dt.date(2026, 6, 15)) is False

    def test_is_effective_on_false_when_before_start(self):
        o = self._override(
            is_active=True,
            effective_from=dt.date(2026, 7, 1),
            effective_to=None,
        )
        assert o.is_effective_on(dt.date(2026, 6, 15)) is False

    def test_is_effective_on_false_when_after_end(self):
        o = self._override(
            is_active=True,
            effective_from=dt.date(2026, 4, 1),
            effective_to=dt.date(2026, 6, 30),
        )
        assert o.is_effective_on(dt.date(2026, 7, 1)) is False

    def test_is_effective_on_true_with_no_end_date(self):
        o = self._override(
            is_active=True,
            effective_from=dt.date(2026, 4, 1),
            effective_to=None,
        )
        assert o.is_effective_on(dt.date(2027, 1, 1)) is True


# =====================================================================
#  Discount Model
# =====================================================================


class TestDiscountModel:

    def _discount(self, **kwargs):
        from app.modules.finance.models import Discount
        class _DiscountProxy:
            is_percentage = Discount.is_percentage
            is_component_scoped = Discount.is_component_scoped
            compute_discount_amount = Discount.compute_discount_amount
        defaults = {
            "id": 1,
            "type": "percentage",
            "value": Decimal("10.00"),
            "scope": "template",
            "component_id": None,
            "max_discount_amount": None,
            "is_active": True,
        }
        d = _DiscountProxy()
        for k, v in {**defaults, **kwargs}.items():
            setattr(d, k, v)
        return d

    def test_is_percentage_true(self):
        d = self._discount(type="percentage")
        assert d.is_percentage is True

    def test_is_percentage_false_for_flat(self):
        d = self._discount(type="flat")
        assert d.is_percentage is False

    def test_is_component_scoped_true(self):
        d = self._discount(scope="component")
        assert d.is_component_scoped is True

    def test_is_component_scoped_false_for_template(self):
        d = self._discount(scope="template")
        assert d.is_component_scoped is False

    def test_compute_discount_percentage(self):
        """10% of ₹5000 = ₹500."""
        d = self._discount(type="percentage", value=Decimal("10.00"))
        result = d.compute_discount_amount(Decimal("5000.00"))
        assert result == Decimal("500.00")

    def test_compute_discount_flat(self):
        """₹500 flat on any base = ₹500."""
        d = self._discount(type="flat", value=Decimal("500.00"))
        result = d.compute_discount_amount(Decimal("5000.00"))
        assert result == Decimal("500.00")

    def test_compute_discount_percentage_rounds_half_up(self):
        """10% of ₹3333 = ₹333.30 (not ₹333.33)."""
        d = self._discount(type="percentage", value=Decimal("10.00"))
        result = d.compute_discount_amount(Decimal("3333.00"))
        assert result == Decimal("333.30")


# =====================================================================
#  FeeTerm Model
# =====================================================================


class TestFeeTermModel:

    def _term(self, term_number: int = 1):
        from app.modules.finance.models import FeeTerm
        class _FeeTermProxy:
            is_first_term = FeeTerm.is_first_term
        t = _FeeTermProxy()
        t.id = 1
        t.term_number = term_number
        return t

    def test_is_first_term_true_for_term_number_1(self):
        assert self._term(term_number=1).is_first_term is True

    def test_is_first_term_false_for_term_number_2(self):
        assert self._term(term_number=2).is_first_term is False

    def test_is_first_term_false_for_term_number_3(self):
        assert self._term(term_number=3).is_first_term is False
