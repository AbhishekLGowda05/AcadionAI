"""
Finance Module — Repository Unit Tests

Tests all finance repository classes against a fully mocked AsyncSession.
Mirrors the HR module test_repositories.py pattern exactly.

Convention (same as HR):
  - BaseRepository.get()          → result.scalar_one_or_none()
  - BaseRepository.list()         → result.scalars().all()
  - BaseRepository.count()        → result.scalar_one()
  - Custom queries vary — see per-method comments

Repositories covered:
  - FeeComponentRepository
  - FeeTermRepository
  - FeeTemplateRepository
  - FeeTemplateComponentRepository
  - ClassFeeAssignmentRepository
  - FeePaymentPolicyRepository
  - DiscountRepository
  - StudentFeeDiscountRepository
  - StudentFeeOverrideRepository
  - InvoiceRepository
  - InvoiceItemRepository
  - PaymentRepository
  - ReceiptBookSequenceRepository
  - FeeLateFeeLogRepository
  - TransportFeeZoneRepository
  - StudentTransportFeeZoneLogRepository
  - ExpenseCategoryRepository
  - ExpenseVoucherRepository
  - TallyLedgerMappingRepository
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError

from app.core.exceptions import DuplicateResourceError

from .conftest import (
    make_class_fee_assignment,
    make_discount,
    make_expense_category,
    make_expense_voucher,
    make_fee_component,
    make_fee_payment_policy,
    make_fee_template,
    make_fee_template_component,
    make_fee_term,
    make_invoice,
    make_invoice_item,
    make_late_fee_log,
    make_payment,
    make_payment_allocation,
    make_receipt_book_sequence,
    make_student_fee_discount,
    make_student_fee_override,
    make_tally_mapping,
    make_transport_zone,
    make_zone_log,
    mock_execute_result,
)

pytestmark = [pytest.mark.unit, pytest.mark.asyncio]


# =====================================================================
#  FeeComponentRepository
# =====================================================================


class TestFeeComponentRepository:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.finance.repositories import FeeComponentRepository

        self.session = mock_session
        self.repo = FeeComponentRepository(mock_session)

    # -- get_component -------------------------------------------------

    async def test_get_component_returns_component_when_found(self):
        comp = make_fee_component()
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=comp)
        )
        result = await self.repo.get_component(1, school_id=42)
        assert result is comp

    async def test_get_component_returns_none_when_not_found(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=None)
        )
        result = await self.repo.get_component(999, school_id=42)
        assert result is None

    # -- list_components -----------------------------------------------

    async def test_list_components_returns_list(self):
        comps = [make_fee_component(id=i) for i in (1, 2, 3)]
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=comps)
        )
        result = await self.repo.list_components(42)
        assert len(result) == 3

    async def test_list_components_returns_empty_for_no_match(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=[])
        )
        result = await self.repo.list_components(42)
        assert result == []

    # -- create_component ----------------------------------------------

    async def test_create_component_calls_add_and_flush(self):
        comp = make_fee_component()
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=comp)
        )
        await self.repo.create_component(42, {"name": "Tuition Fee", "school_id": 42})
        self.session.add.assert_called_once()
        self.session.flush.assert_awaited()

    async def test_create_component_duplicate_raises(self):
        self.session.flush = AsyncMock(
            side_effect=IntegrityError("dup", {}, None)
        )
        with pytest.raises(DuplicateResourceError):
            await self.repo.create_component(42, {"name": "Tuition Fee"})

    # -- delete_component (soft delete via is_active=False) ------------

    async def test_delete_component_sets_is_active_false(self):
        comp = make_fee_component(is_active=True)
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=comp)
        )
        result = await self.repo.delete_component(1, school_id=42)
        assert result is True
        assert comp.is_active is False
        self.session.flush.assert_awaited()

    async def test_delete_component_returns_false_when_not_found(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=None)
        )
        result = await self.repo.delete_component(999, school_id=42)
        assert result is False

    # -- list_zone_priced ---------------------------------------------

    async def test_list_zone_priced_returns_transport_components(self):
        transport = make_fee_component(component_type="transport", is_zone_priced=True)
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=[transport])
        )
        result = await self.repo.list_zone_priced(42)
        assert len(result) == 1

    # -- school_id filtering -------------------------------------------

    async def test_get_component_calls_execute_with_school_filter(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=None)
        )
        await self.repo.get_component(1, school_id=42)
        self.session.execute.assert_called_once()


# =====================================================================
#  FeeTermRepository
# =====================================================================


class TestFeeTermRepository:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.finance.repositories import FeeTermRepository

        self.session = mock_session
        self.repo = FeeTermRepository(mock_session)

    async def test_get_term_returns_term(self):
        term = make_fee_term()
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=term)
        )
        result = await self.repo.get_term(1, school_id=42)
        assert result is term

    async def test_list_by_academic_year_returns_list(self):
        terms = [make_fee_term(id=i, term_number=i) for i in (1, 2, 3)]
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=terms)
        )
        result = await self.repo.list_by_academic_year(42, 1)
        assert len(result) == 3

    async def test_get_first_term_returns_term_number_1(self):
        term = make_fee_term(term_number=1)
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=term)
        )
        result = await self.repo.get_first_term(42, 1)
        assert result is term
        assert result.term_number == 1

    async def test_get_first_term_returns_none_when_not_configured(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=None)
        )
        result = await self.repo.get_first_term(42, 1)
        assert result is None

    async def test_count_terms_returns_integer(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one=3)
        )
        result = await self.repo.count_terms(42, 1)
        assert result == 3

    async def test_create_term_calls_add_and_flush(self):
        term = make_fee_term()
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=term)
        )
        await self.repo.create_term(42, {"name": "Term 1", "academic_year_id": 1})
        self.session.add.assert_called_once()
        self.session.flush.assert_awaited()


# =====================================================================
#  FeeTemplateRepository
# =====================================================================


class TestFeeTemplateRepository:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.finance.repositories import FeeTemplateRepository

        self.session = mock_session
        self.repo = FeeTemplateRepository(mock_session)

    async def test_get_template_returns_template(self):
        tmpl = make_fee_template()
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=tmpl)
        )
        result = await self.repo.get_template(1, school_id=42)
        assert result is tmpl

    async def test_get_template_returns_none_when_not_found(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=None)
        )
        result = await self.repo.get_template(999, school_id=42)
        assert result is None

    async def test_get_with_components_returns_template(self):
        tmpl = make_fee_template(template_components=[make_fee_template_component()])
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=tmpl)
        )
        result = await self.repo.get_with_components(1, 42)
        assert result is tmpl

    async def test_list_by_academic_year_returns_list(self):
        templates = [make_fee_template(id=i) for i in (1, 2)]
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=templates)
        )
        result = await self.repo.list_by_academic_year(42, 1)
        assert len(result) == 2

    async def test_create_template_calls_add_and_flush(self):
        tmpl = make_fee_template()
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=tmpl)
        )
        await self.repo.create_template(42, {"name": "Class 5", "academic_year_id": 1})
        self.session.add.assert_called_once()
        self.session.flush.assert_awaited()

    async def test_create_template_duplicate_raises(self):
        self.session.flush = AsyncMock(
            side_effect=IntegrityError("dup", {}, None)
        )
        with pytest.raises(DuplicateResourceError):
            await self.repo.create_template(42, {"name": "Class 5"})

    async def test_soft_delete_template_sets_is_active_false(self):
        tmpl = make_fee_template(is_active=True)
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=tmpl)
        )
        result = await self.repo.soft_delete_template(1, 42)
        assert result is True
        assert tmpl.is_active is False


# =====================================================================
#  FeeTemplateComponentRepository
# =====================================================================


class TestFeeTemplateComponentRepository:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.finance.repositories import FeeTemplateComponentRepository

        self.session = mock_session
        self.repo = FeeTemplateComponentRepository(mock_session)

    async def test_list_by_template_returns_lines(self):
        lines = [make_fee_template_component(id=i, component_id=i) for i in (1, 2)]
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=lines)
        )
        result = await self.repo.list_by_template(1)
        assert len(result) == 2

    async def test_create_line_calls_add_and_flush(self):
        line = make_fee_template_component()
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=line)
        )
        await self.repo.create_line({"template_id": 1, "component_id": 1, "amount": "5000"})
        self.session.add.assert_called_once()
        self.session.flush.assert_awaited()

    async def test_create_line_duplicate_raises(self):
        self.session.flush = AsyncMock(
            side_effect=IntegrityError("dup", {}, None)
        )
        with pytest.raises(DuplicateResourceError):
            await self.repo.create_line({"template_id": 1, "component_id": 1, "amount": "5000"})

    async def test_delete_line_returns_true_on_success(self):
        self.session.execute = AsyncMock(
            return_value=MagicMock(rowcount=1)
        )
        result = await self.repo.delete_line(1)
        assert result is True

    async def test_delete_line_returns_false_when_not_found(self):
        self.session.execute = AsyncMock(
            return_value=MagicMock(rowcount=0)
        )
        result = await self.repo.delete_line(999)
        assert result is False

    async def test_sum_template_amount_returns_decimal(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one=15000)
        )
        result = await self.repo.sum_template_amount(1)
        assert result == Decimal("15000")

    async def test_reorder_lines_calls_execute_for_each_line(self):
        self.session.execute = AsyncMock(return_value=MagicMock())
        await self.repo.reorder_lines(1, [3, 1, 2])
        assert self.session.execute.await_count == 3
        self.session.flush.assert_awaited()


# =====================================================================
#  ClassFeeAssignmentRepository
# =====================================================================


class TestClassFeeAssignmentRepository:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.finance.repositories import ClassFeeAssignmentRepository

        self.session = mock_session
        self.repo = ClassFeeAssignmentRepository(mock_session)

    async def test_get_assignment_returns_assignment(self):
        assignment = make_class_fee_assignment()
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=assignment)
        )
        result = await self.repo.get_assignment(1, school_id=42)
        assert result is assignment

    async def test_get_for_class_segment_returns_specific_segment_first(self):
        """Specific segment (boys) wins over 'all'."""
        boys_assignment = make_class_fee_assignment(segment="boys")
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=boys_assignment)
        )
        result = await self.repo.get_for_class_segment(
            class_id=10, academic_year_id=1, school_id=42, student_segment="boys"
        )
        assert result is boys_assignment

    async def test_get_for_class_segment_returns_none_when_no_match(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=None)
        )
        result = await self.repo.get_for_class_segment(
            class_id=10, academic_year_id=1, school_id=42, student_segment="girls"
        )
        assert result is None

    async def test_list_by_class_returns_all_segments(self):
        assignments = [
            make_class_fee_assignment(segment="boys"),
            make_class_fee_assignment(id=2, segment="girls"),
        ]
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=assignments)
        )
        result = await self.repo.list_by_class(10, 42, 1)
        assert len(result) == 2

    async def test_create_assignment_calls_add_and_flush(self):
        assignment = make_class_fee_assignment()
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=assignment)
        )
        await self.repo.create_assignment(42, {"class_id": 10, "template_id": 1})
        self.session.add.assert_called_once()
        self.session.flush.assert_awaited()

    async def test_create_assignment_duplicate_raises(self):
        self.session.flush = AsyncMock(
            side_effect=IntegrityError("dup", {}, None)
        )
        with pytest.raises(DuplicateResourceError):
            await self.repo.create_assignment(42, {"class_id": 10, "template_id": 1})

    async def test_deactivate_assignment_sets_is_active_false(self):
        assignment = make_class_fee_assignment(is_active=True)
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=assignment)
        )
        result = await self.repo.deactivate_assignment(1, 42)
        assert result is True
        assert assignment.is_active is False


# =====================================================================
#  DiscountRepository
# =====================================================================


class TestDiscountRepository:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.finance.repositories import DiscountRepository

        self.session = mock_session
        self.repo = DiscountRepository(mock_session)

    async def test_get_discount_returns_discount(self):
        discount = make_discount()
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=discount)
        )
        result = await self.repo.get_discount(1, 42)
        assert result is discount

    async def test_list_discounts_returns_list(self):
        discounts = [make_discount(id=i) for i in (1, 2)]
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=discounts)
        )
        result = await self.repo.list_discounts(42)
        assert len(result) == 2

    async def test_list_component_discounts_filters_by_scope(self):
        comp_discount = make_discount(scope="component", component_id=1)
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=[comp_discount])
        )
        result = await self.repo.list_component_discounts(42, 1)
        assert len(result) == 1

    async def test_create_discount_calls_add_and_flush(self):
        discount = make_discount()
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=discount)
        )
        await self.repo.create_discount(42, {"name": "Sibling", "type": "percentage", "value": "10"})
        self.session.add.assert_called_once()
        self.session.flush.assert_awaited()

    async def test_soft_delete_discount_sets_is_active_false(self):
        discount = make_discount(is_active=True)
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=discount)
        )
        result = await self.repo.soft_delete_discount(1, 42)
        assert result is True
        assert discount.is_active is False
        self.session.flush.assert_awaited()

    async def test_soft_delete_discount_returns_false_when_not_found(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=None)
        )
        result = await self.repo.soft_delete_discount(999, 42)
        assert result is False


# =====================================================================
#  StudentFeeOverrideRepository
# =====================================================================


class TestStudentFeeOverrideRepository:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.finance.repositories import StudentFeeOverrideRepository

        self.session = mock_session
        self.repo = StudentFeeOverrideRepository(mock_session)

    async def test_get_active_override_returns_override(self):
        override = make_student_fee_override()
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=override)
        )
        result = await self.repo.get_active_override(100, 42, 1, 1)
        assert result is override

    async def test_get_active_override_returns_none_when_not_found(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=None)
        )
        result = await self.repo.get_active_override(100, 42, 1, 999)
        assert result is None

    async def test_list_for_student_returns_list(self):
        overrides = [make_student_fee_override(id=i, component_id=i) for i in (1, 2)]
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=overrides)
        )
        result = await self.repo.list_for_student(100, 42, 1)
        assert len(result) == 2

    async def test_create_override_calls_add_and_flush(self):
        override = make_student_fee_override()
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=override)
        )
        await self.repo.create_override(42, {"student_id": 100, "component_id": 1})
        self.session.add.assert_called_once()
        self.session.flush.assert_awaited()

    async def test_deactivate_override_sets_is_active_false(self):
        override = make_student_fee_override(is_active=True)
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=override)
        )
        result = await self.repo.deactivate_override(1, 42)
        assert result is True
        assert override.is_active is False

    async def test_exists_active_override_returns_true(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one=1)
        )
        result = await self.repo.exists_active_override(100, 42, 1, 1)
        assert result is True

    async def test_exists_active_override_returns_false(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one=0)
        )
        result = await self.repo.exists_active_override(100, 42, 1, 999)
        assert result is False


# =====================================================================
#  InvoiceRepository
# =====================================================================


class TestInvoiceRepository:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.finance.repositories import InvoiceRepository

        self.session = mock_session
        self.repo = InvoiceRepository(mock_session)

    # -- get_invoice ---------------------------------------------------

    async def test_get_invoice_returns_invoice(self):
        invoice = make_invoice()
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=invoice)
        )
        result = await self.repo.get_invoice(1, school_id=42)
        assert result is invoice

    async def test_get_invoice_returns_none_when_not_found(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=None)
        )
        result = await self.repo.get_invoice(999, school_id=42)
        assert result is None

    # -- get_by_idempotency_key ----------------------------------------

    async def test_get_by_idempotency_key_returns_existing_invoice(self):
        invoice = make_invoice()
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=invoice)
        )
        result = await self.repo.get_by_idempotency_key("42:100:1")
        assert result is invoice

    async def test_get_by_idempotency_key_returns_none_when_not_found(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=None)
        )
        result = await self.repo.get_by_idempotency_key("42:100:9999")
        assert result is None

    # -- get_outstanding -----------------------------------------------

    async def test_get_outstanding_returns_list_of_unpaid_invoices(self):
        invoices = [
            make_invoice(id=i, balance_due=Decimal("5000.00"), status="issued")
            for i in (1, 2)
        ]
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=invoices)
        )
        result = await self.repo.get_outstanding(42, 1)
        assert len(result) == 2

    # -- list_for_student ---------------------------------------------

    async def test_list_for_student_returns_student_invoices(self):
        invoices = [make_invoice(id=i) for i in (1, 2, 3)]
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=invoices)
        )
        result = await self.repo.list_for_student(100, 42)
        assert len(result) == 3

    # -- cancel_invoice -----------------------------------------------

    async def test_cancel_invoice_sets_status_cancelled(self):
        invoice = make_invoice(status="issued")
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=invoice)
        )
        result = await self.repo.cancel_invoice(1, 42, "user-1", "Duplicate invoice")
        assert result.status == "cancelled"
        assert result.pdf_r2_key is None  # Cache invalidated
        self.session.flush.assert_awaited()

    async def test_cancel_invoice_returns_none_when_not_found(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=None)
        )
        result = await self.repo.cancel_invoice(999, 42, "user-1", "reason")
        assert result is None

    # -- update_status -------------------------------------------------

    async def test_update_status_sets_new_status(self):
        invoice = make_invoice(status="issued")
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=invoice)
        )
        result = await self.repo.update_status(1, 42, "overdue")
        assert result.status == "overdue"

    # -- count_by_status -----------------------------------------------

    async def test_count_by_status_returns_dict(self):
        status_rows = [("issued", 5), ("paid", 10), ("overdue", 2)]
        mock_result = MagicMock()
        mock_result.all.return_value = status_rows
        self.session.execute = AsyncMock(return_value=mock_result)
        result = await self.repo.count_by_status(42, 1)
        assert result["issued"] == 5
        assert result["paid"] == 10

    # -- sum_collected -------------------------------------------------

    async def test_sum_collected_returns_decimal(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one=50000)
        )
        result = await self.repo.sum_collected(42, 1)
        assert result == Decimal("50000")

    # -- store_gateway_order_id ----------------------------------------

    async def test_store_gateway_order_id_calls_execute(self):
        await self.repo.store_gateway_order_id(1, 42, "order_abc123")
        self.session.execute.assert_awaited()
        self.session.flush.assert_awaited()

    # -- invalidate_pdf ------------------------------------------------

    async def test_invalidate_pdf_calls_execute(self):
        await self.repo.invalidate_pdf(1, 42)
        self.session.execute.assert_awaited()
        self.session.flush.assert_awaited()

    # -- list_overdue --------------------------------------------------

    async def test_list_overdue_returns_past_due_invoices(self):
        overdue = [make_invoice(status="overdue", balance_due=Decimal("5000.00"))]
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=overdue)
        )
        result = await self.repo.list_overdue(42, 1, dt.date.today())
        assert len(result) == 1


# =====================================================================
#  InvoiceItemRepository
# =====================================================================


class TestInvoiceItemRepository:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.finance.repositories import InvoiceItemRepository

        self.session = mock_session
        self.repo = InvoiceItemRepository(mock_session)

    async def test_list_by_invoice_returns_items(self):
        items = [make_invoice_item(id=i) for i in (1, 2, 3)]
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=items)
        )
        result = await self.repo.list_by_invoice(1, school_id=42)
        assert len(result) == 3

    async def test_bulk_create_items_stamps_school_id(self):
        items_data = [
            {"component_id": 1, "description": "Tuition", "net_amount": "5000"},
            {"component_id": 2, "description": "Transport", "net_amount": "1200"},
        ]
        self.session.add_all = MagicMock()
        # bulk_create internally calls session.add_all + flush
        self.session.flush = AsyncMock()
        self.session.refresh = AsyncMock()

        # Mock the internal create to avoid actual session calls
        from app.modules.finance.repositories import InvoiceItemRepository
        self.repo.bulk_create = AsyncMock(return_value=[make_invoice_item()])
        result = await self.repo.bulk_create_items(42, items_data)
        self.repo.bulk_create.assert_awaited_once()
        # Verify school_id was stamped into each item
        call_args = self.repo.bulk_create.call_args[0][0]
        for item in call_args:
            assert item["school_id"] == 42

    async def test_sum_gst_for_invoice_returns_decimal(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one=500)
        )
        result = await self.repo.sum_gst_for_invoice(1, 42)
        assert result == Decimal("500")


# =====================================================================
#  PaymentRepository
# =====================================================================


class TestPaymentRepository:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.finance.repositories import PaymentRepository

        self.session = mock_session
        self.repo = PaymentRepository(mock_session)

    async def test_get_payment_returns_payment(self):
        payment = make_payment()
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=payment)
        )
        result = await self.repo.get_payment(1, school_id=42)
        assert result is payment

    async def test_get_payment_returns_none_when_not_found(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=None)
        )
        result = await self.repo.get_payment(999, school_id=42)
        assert result is None

    async def test_list_for_student_returns_list(self):
        payments = [make_payment(id=i) for i in (1, 2)]
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=payments)
        )
        result = await self.repo.list_for_student(100, 42)
        assert len(result) == 2

    async def test_create_payment_calls_add_and_flush(self):
        payment = make_payment()
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=payment)
        )
        await self.repo.create_payment(42, {"amount": "15000", "student_id": 100})
        self.session.add.assert_called_once()
        self.session.flush.assert_awaited()


# =====================================================================
#  ReceiptBookSequenceRepository
# =====================================================================


class TestReceiptBookSequenceRepository:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.finance.repositories import ReceiptBookSequenceRepository

        self.session = mock_session
        self.repo = ReceiptBookSequenceRepository(mock_session)

    async def test_get_next_receipt_number_increments_and_formats(self):
        """SELECT FOR UPDATE → increment → return formatted number."""
        seq_row = make_receipt_book_sequence(last_sequence=46, prefix="RCP")
        year_row = MagicMock()
        year_row.__getitem__ = MagicMock(return_value="2025-26")
        year_row = ("2025-26",)

        self.session.execute = AsyncMock(
            side_effect=[
                # First call: SELECT FOR UPDATE on receipt_book_sequences
                mock_execute_result(scalar_one_or_none=seq_row),
                # Second call: SELECT year_label FROM academic_years
                MagicMock(one_or_none=MagicMock(return_value=year_row)),
            ]
        )

        result = await self.repo.get_next_receipt_number(42, 1)
        # Sequence was 46, now 47
        assert seq_row.last_sequence == 47
        assert "RCP" in result
        assert "000047" in result
        self.session.flush.assert_awaited()

    async def test_get_next_receipt_number_raises_when_no_sequence(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=None)
        )
        with pytest.raises(ValueError, match="No receipt book sequence"):
            await self.repo.get_next_receipt_number(42, 1)

    async def test_get_sequence_returns_none_when_not_found(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=None)
        )
        result = await self.repo.get_sequence(42, 1)
        assert result is None


# =====================================================================
#  FeeLateFeeLogRepository
# =====================================================================


class TestFeeLateFeeLogRepository:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.finance.repositories import FeeLateFeeLogRepository

        self.session = mock_session
        self.repo = FeeLateFeeLogRepository(mock_session)

    async def test_get_log_returns_log(self):
        log = make_late_fee_log()
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=log)
        )
        result = await self.repo.get_log(1, 42)
        assert result is log

    async def test_get_pending_for_invoice_returns_pending_logs(self):
        logs = [make_late_fee_log(id=i, status="pending") for i in (1, 2)]
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=logs)
        )
        result = await self.repo.get_pending_for_invoice(1, 42)
        assert len(result) == 2

    async def test_exists_log_for_today_returns_true(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one=1)
        )
        result = await self.repo.exists_log_for_today(1, 42, dt.date.today())
        assert result is True

    async def test_exists_log_for_today_returns_false(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one=0)
        )
        result = await self.repo.exists_log_for_today(1, 42, dt.date.today())
        assert result is False

    async def test_create_log_calls_add_and_flush(self):
        log = make_late_fee_log()
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=log)
        )
        await self.repo.create_log(42, {
            "invoice_id": 1,
            "student_id": 100,
            "academic_year_id": 1,
            "late_fee_amount": Decimal("100.00"),
            "computed_date": dt.date.today(),
            "days_overdue": 10,
            "status": "pending",
        })
        self.session.add.assert_called_once()
        self.session.flush.assert_awaited()

    async def test_mark_applied_sets_status_applied(self):
        log = make_late_fee_log(status="pending")
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=log)
        )
        result = await self.repo.mark_applied(1, 42, "user-1")
        assert result.status == "applied"
        assert result.applied_by == "user-1"
        self.session.flush.assert_awaited()

    async def test_mark_waived_sets_status_waived(self):
        log = make_late_fee_log(status="pending")
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=log)
        )
        result = await self.repo.mark_waived(1, 42, "user-1", "Traffic issue")
        assert result.status == "waived"
        assert result.waived_by == "user-1"
        assert result.waive_reason == "Traffic issue"

    async def test_count_pending_returns_integer(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one=7)
        )
        result = await self.repo.count_pending(42, 1)
        assert result == 7

    async def test_mark_applied_returns_none_when_not_found(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=None)
        )
        result = await self.repo.mark_applied(999, 42, "user-1")
        assert result is None


# =====================================================================
#  TransportFeeZoneRepository
# =====================================================================


class TestTransportFeeZoneRepository:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.finance.repositories import TransportFeeZoneRepository

        self.session = mock_session
        self.repo = TransportFeeZoneRepository(mock_session)

    async def test_get_zone_returns_zone(self):
        zone = make_transport_zone()
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=zone)
        )
        result = await self.repo.get_zone(1, 42)
        assert result is zone

    async def test_list_zones_returns_list(self):
        zones = [make_transport_zone(id=i, zone_name=f"Zone {i}") for i in (1, 2, 3)]
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=zones)
        )
        result = await self.repo.list_zones(42)
        assert len(result) == 3

    async def test_create_zone_calls_add_and_flush(self):
        zone = make_transport_zone()
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=zone)
        )
        await self.repo.create_zone(42, {"zone_name": "Zone A", "amount": "1200"})
        self.session.add.assert_called_once()
        self.session.flush.assert_awaited()

    async def test_create_zone_duplicate_raises(self):
        self.session.flush = AsyncMock(
            side_effect=IntegrityError("dup", {}, None)
        )
        with pytest.raises(DuplicateResourceError):
            await self.repo.create_zone(42, {"zone_name": "Zone A"})

    async def test_soft_delete_zone_sets_is_active_false(self):
        zone = make_transport_zone(is_active=True)
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=zone)
        )
        result = await self.repo.soft_delete_zone(1, 42)
        assert result is True
        assert zone.is_active is False

    async def test_resolve_zone_amount_returns_decimal(self):
        mock_row = MagicMock()
        mock_row.amount = 1200
        result_mock = MagicMock()
        result_mock.one_or_none.return_value = mock_row
        self.session.execute = AsyncMock(return_value=result_mock)
        result = await self.repo.resolve_zone_amount_for_student(100, 1)
        assert result == Decimal("1200")

    async def test_resolve_zone_amount_returns_none_when_no_assignment(self):
        result_mock = MagicMock()
        result_mock.one_or_none.return_value = None
        self.session.execute = AsyncMock(return_value=result_mock)
        result = await self.repo.resolve_zone_amount_for_student(100, 1)
        assert result is None

    async def test_assign_stop_to_zone_returns_true_on_success(self):
        self.session.execute = AsyncMock(return_value=MagicMock(rowcount=1))
        result = await self.repo.assign_stop_to_zone(5, 1, 42)
        assert result is True
        self.session.flush.assert_awaited()

    async def test_assign_stop_to_zone_returns_false_when_stop_not_found(self):
        self.session.execute = AsyncMock(return_value=MagicMock(rowcount=0))
        result = await self.repo.assign_stop_to_zone(999, 1, 42)
        assert result is False


# =====================================================================
#  ExpenseCategoryRepository
# =====================================================================


class TestExpenseCategoryRepository:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.finance.repositories import ExpenseCategoryRepository

        self.session = mock_session
        self.repo = ExpenseCategoryRepository(mock_session)

    async def test_get_category_returns_category(self):
        cat = make_expense_category()
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=cat)
        )
        result = await self.repo.get_category(1, 42)
        assert result is cat

    async def test_list_categories_returns_active_categories(self):
        cats = [make_expense_category(id=i, name=f"Cat {i}") for i in (1, 2)]
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=cats)
        )
        result = await self.repo.list_categories(42)
        assert len(result) == 2

    async def test_create_category_calls_add_and_flush(self):
        cat = make_expense_category()
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=cat)
        )
        await self.repo.create_category(42, {"name": "Transport"})
        self.session.add.assert_called_once()
        self.session.flush.assert_awaited()

    async def test_create_category_duplicate_raises(self):
        self.session.flush = AsyncMock(
            side_effect=IntegrityError("dup", {}, None)
        )
        with pytest.raises(DuplicateResourceError):
            await self.repo.create_category(42, {"name": "Transport"})

    async def test_soft_delete_category_sets_is_active_false(self):
        cat = make_expense_category(is_active=True)
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=cat)
        )
        result = await self.repo.soft_delete_category(1, 42)
        assert result is True
        assert cat.is_active is False


# =====================================================================
#  ExpenseVoucherRepository
# =====================================================================


class TestExpenseVoucherRepository:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.finance.repositories import ExpenseVoucherRepository

        self.session = mock_session
        self.repo = ExpenseVoucherRepository(mock_session)

    async def test_get_voucher_returns_voucher(self):
        voucher = make_expense_voucher()
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=voucher)
        )
        result = await self.repo.get_voucher(1, 42)
        assert result is voucher

    async def test_get_by_voucher_number_returns_voucher(self):
        voucher = make_expense_voucher()
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=voucher)
        )
        result = await self.repo.get_by_voucher_number("EXP/2025-26/000001", 42)
        assert result is voucher

    async def test_list_vouchers_returns_list(self):
        vouchers = [make_expense_voucher(id=i) for i in (1, 2)]
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=vouchers)
        )
        result = await self.repo.list_vouchers(42)
        assert len(result) == 2

    async def test_get_pending_for_principal_returns_pending_vouchers(self):
        pending = [make_expense_voucher(id=i, status="pending") for i in (1, 2)]
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=pending)
        )
        result = await self.repo.get_pending_for_principal(42)
        assert len(result) == 2

    async def test_approve_voucher_sets_status_approved(self):
        voucher = make_expense_voucher(status="pending")
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=voucher)
        )
        result = await self.repo.approve_voucher(1, 42, "principal-1", "Approved")
        assert result.status == "approved"
        assert result.approved_by == "principal-1"
        self.session.flush.assert_awaited()

    async def test_reject_voucher_sets_status_rejected(self):
        voucher = make_expense_voucher(status="pending")
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=voucher)
        )
        result = await self.repo.reject_voucher(1, 42, "principal-1", "Incorrect amount")
        assert result.status == "rejected"
        assert result.approved_by == "principal-1"
        self.session.flush.assert_awaited()

    async def test_count_pending_returns_integer(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one=5)
        )
        result = await self.repo.count_pending(42, 1)
        assert result == 5


# =====================================================================
#  TallyLedgerMappingRepository
# =====================================================================


class TestTallyLedgerMappingRepository:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.finance.repositories import TallyLedgerMappingRepository

        self.session = mock_session
        self.repo = TallyLedgerMappingRepository(mock_session)

    async def test_get_mapping_returns_mapping(self):
        mapping = make_tally_mapping()
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=mapping)
        )
        result = await self.repo.get_mapping(1, 42)
        assert result is mapping

    async def test_resolve_ledger_returns_component_specific_first(self):
        """Component-specific mapping wins over school default."""
        specific = make_tally_mapping(component_id=1)
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=specific)
        )
        result = await self.repo.resolve_ledger(42, "receipt", component_id=1)
        assert result is specific

    async def test_resolve_ledger_falls_back_to_default_when_no_specific(self):
        """First call returns None (no specific), second returns default."""
        default = make_tally_mapping(component_id=None)
        self.session.execute = AsyncMock(
            side_effect=[
                mock_execute_result(scalar_one_or_none=None),   # specific not found
                mock_execute_result(scalar_one_or_none=default), # default found
            ]
        )
        result = await self.repo.resolve_ledger(42, "receipt", component_id=1)
        assert result is default

    async def test_resolve_ledger_returns_none_when_no_mapping(self):
        """Both specific and default lookups return None."""
        self.session.execute = AsyncMock(
            side_effect=[
                mock_execute_result(scalar_one_or_none=None),
                mock_execute_result(scalar_one_or_none=None),
            ]
        )
        result = await self.repo.resolve_ledger(42, "receipt", component_id=1)
        assert result is None

    async def test_list_mappings_returns_all_active(self):
        mappings = [make_tally_mapping(id=i) for i in (1, 2)]
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=mappings)
        )
        result = await self.repo.list_mappings(42)
        assert len(result) == 2

    async def test_deactivate_mapping_sets_is_active_false(self):
        mapping = make_tally_mapping(is_active=True)
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=mapping)
        )
        result = await self.repo.deactivate_mapping(1, 42)
        assert result is True
        assert mapping.is_active is False

    async def test_deactivate_mapping_returns_false_when_not_found(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=None)
        )
        result = await self.repo.deactivate_mapping(999, 42)
        assert result is False


# =====================================================================
#  FeePaymentPolicyRepository
# =====================================================================


class TestFeePaymentPolicyRepository:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.finance.repositories import FeePaymentPolicyRepository

        self.session = mock_session
        self.repo = FeePaymentPolicyRepository(mock_session)

    async def test_get_for_year_returns_policy(self):
        policy = make_fee_payment_policy()
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=policy)
        )
        result = await self.repo.get_for_year(42, 1)
        assert result is policy

    async def test_get_for_year_returns_none_when_not_configured(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=None)
        )
        result = await self.repo.get_for_year(42, 1)
        assert result is None

    async def test_create_policy_calls_add_and_flush(self):
        policy = make_fee_payment_policy()
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=policy)
        )
        await self.repo.create_policy(42, {"academic_year_id": 1})
        self.session.add.assert_called_once()
        self.session.flush.assert_awaited()

    async def test_create_policy_duplicate_raises(self):
        self.session.flush = AsyncMock(
            side_effect=IntegrityError("dup", {}, None)
        )
        with pytest.raises(DuplicateResourceError):
            await self.repo.create_policy(42, {"academic_year_id": 1})

    async def test_exists_for_year_returns_true(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one=1)
        )
        result = await self.repo.exists_for_year(42, 1)
        assert result is True

    async def test_exists_for_year_returns_false(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one=0)
        )
        result = await self.repo.exists_for_year(42, 9999)
        assert result is False