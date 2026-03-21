"""
Finance Module — Service Unit Tests

Tests all finance service classes against a fully mocked AsyncSession.
Covers:
  - FeeStructureService (4 business rules)
  - DiscountService
  - LateFeeService (computation formula + accountant actions)
  - VoucherService (approval workflow)
  - TransportZoneService
  - RazorpayService (signature verification only — integration skipped)

SKIPPED (per team decision):
  - RazorpayService.create_order() — requires live HTTP client mock
  - RazorpayWebhookService — Razorpay integration tests skipped
  - PDFService — requires Jinja2 + WeasyPrint environment
  - ReportService — raw SQL reports tested in integration suite
  - TallyExportService.generate_tally_export() — xlsx generation integration test
  - InvoiceGenerationService — full generation flow is an integration test
    (requires real DB for savepoint behaviour)
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from app.core.exceptions import DuplicateResourceError, ResourceNotFoundError
from app.modules.finance.exceptions import (
    AnnualComponentMissingTermsError,
    ComponentTypeMismatchError,
    NoPolicyForYearError,
    PolicyLockedError,
    TemplateHasIssuedInvoicesError,
)

from .conftest import (
    _Attr,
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
    make_late_fee_log,
    make_student_fee_discount,
    make_student_fee_override,
    make_transport_zone,
    mock_execute_result,
)

pytestmark = [pytest.mark.unit, pytest.mark.asyncio]


# =====================================================================
#  FeeStructureService — FeeComponent
# =====================================================================


class TestFeeStructureServiceComponent:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.finance.services.fee_structure_service import (
            FeeStructureService,
        )

        self.session = mock_session
        self.svc = FeeStructureService(mock_session)

    # -- get_component -------------------------------------------------

    async def test_get_component_returns_component_when_found(self):
        comp = make_fee_component()
        self.svc.component_repo.get_component = AsyncMock(return_value=comp)
        result = await self.svc.get_component(1, school_id=42)
        assert result is comp

    async def test_get_component_raises_not_found(self):
        self.svc.component_repo.get_component = AsyncMock(return_value=None)
        with pytest.raises(ResourceNotFoundError):
            await self.svc.get_component(999, school_id=42)

    # -- list_components -----------------------------------------------

    async def test_list_components_returns_items_and_total(self):
        comps = [make_fee_component(id=i) for i in (1, 2, 3)]
        self.svc.component_repo.list_components = AsyncMock(return_value=comps)
        self.svc.component_repo.count = AsyncMock(return_value=3)
        items, total = await self.svc.list_components(42)
        assert len(items) == 3
        assert total == 3

    # -- create_component (Rule 3) -------------------------------------

    async def test_create_component_succeeds_for_tuition(self):
        comp = make_fee_component()
        self.svc.component_repo.create_component = AsyncMock(return_value=comp)
        result = await self.svc.create_component(
            42,
            {"name": "Tuition Fee", "component_type": "tuition", "gst_rate": "0.00"},
        )
        assert result is comp
        self.session.commit.assert_awaited()

    async def test_create_component_raises_rule3_for_zone_priced_non_transport(self):
        """Rule 3: is_zone_priced=True requires component_type='transport'."""
        with pytest.raises(ComponentTypeMismatchError):
            await self.svc.create_component(
                42,
                {
                    "name": "Bad Component",
                    "component_type": "tuition",
                    "is_zone_priced": True,
                },
            )

    async def test_create_component_allows_zone_priced_for_transport(self):
        comp = make_fee_component(component_type="transport", is_zone_priced=True)
        self.svc.component_repo.create_component = AsyncMock(return_value=comp)
        result = await self.svc.create_component(
            42,
            {"name": "Transport Fee", "component_type": "transport", "is_zone_priced": True},
        )
        assert result is comp

    async def test_create_component_does_not_raise_for_non_zone_priced(self):
        comp = make_fee_component()
        self.svc.component_repo.create_component = AsyncMock(return_value=comp)
        result = await self.svc.create_component(
            42,
            {"name": "Tuition Fee", "component_type": "tuition", "is_zone_priced": False},
        )
        assert result is comp

    # -- update_component (Rule 3) ------------------------------------

    async def test_update_component_rule3_blocks_zone_priced_on_non_transport(self):
        comp = make_fee_component(component_type="tuition", is_zone_priced=False)
        self.svc.component_repo.get_component = AsyncMock(return_value=comp)
        with pytest.raises(ComponentTypeMismatchError):
            await self.svc.update_component(1, 42, {"is_zone_priced": True})

    async def test_update_component_raises_not_found_when_update_returns_none(self):
        comp = make_fee_component()
        self.svc.component_repo.get_component = AsyncMock(return_value=comp)
        self.svc.component_repo.update_component = AsyncMock(return_value=None)
        with pytest.raises(ResourceNotFoundError):
            await self.svc.update_component(1, 42, {"name": "New Name"})

    async def test_update_component_empty_updates_returns_existing(self):
        comp = make_fee_component()
        self.svc.component_repo.get_component = AsyncMock(return_value=comp)
        result = await self.svc.update_component(1, 42, {})
        assert result is comp
        self.session.commit.assert_not_awaited()

    # -- deactivate_component ------------------------------------------

    async def test_deactivate_component_calls_commit(self):
        self.svc.component_repo.delete_component = AsyncMock(return_value=True)
        await self.svc.deactivate_component(1, 42)
        self.session.commit.assert_awaited()

    async def test_deactivate_component_raises_not_found(self):
        self.svc.component_repo.delete_component = AsyncMock(return_value=False)
        with pytest.raises(ResourceNotFoundError):
            await self.svc.deactivate_component(999, 42)


# =====================================================================
#  FeeStructureService — FeeTerm
# =====================================================================


class TestFeeStructureServiceTerm:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.finance.services.fee_structure_service import (
            FeeStructureService,
        )

        self.session = mock_session
        self.svc = FeeStructureService(mock_session)

    async def test_get_term_returns_term(self):
        term = make_fee_term()
        self.svc.term_repo.get_term = AsyncMock(return_value=term)
        result = await self.svc.get_term(1, 42)
        assert result is term

    async def test_get_term_raises_not_found(self):
        self.svc.term_repo.get_term = AsyncMock(return_value=None)
        with pytest.raises(ResourceNotFoundError):
            await self.svc.get_term(999, 42)

    async def test_create_term_commits(self):
        term = make_fee_term()
        self.svc.term_repo.create_term = AsyncMock(return_value=term)
        result = await self.svc.create_term(
            42, {"academic_year_id": 1, "name": "Term 1", "due_date": dt.date(2026, 4, 30)}
        )
        assert result is term
        self.session.commit.assert_awaited()

    async def test_update_term_empty_updates_returns_existing(self):
        term = make_fee_term()
        self.svc.term_repo.get_term = AsyncMock(return_value=term)
        result = await self.svc.update_term(1, 42, {})
        assert result is term

    async def test_list_terms_delegates_to_repo(self):
        terms = [make_fee_term(id=i) for i in (1, 2)]
        self.svc.term_repo.list_by_academic_year = AsyncMock(return_value=terms)
        result = await self.svc.list_terms(42, 1)
        assert len(result) == 2


# =====================================================================
#  FeeStructureService — FeeTemplate + Rule 1
# =====================================================================


class TestFeeStructureServiceTemplate:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.finance.services.fee_structure_service import (
            FeeStructureService,
        )

        self.session = mock_session
        self.svc = FeeStructureService(mock_session)

    async def test_get_template_returns_template(self):
        tmpl = make_fee_template()
        self.svc.template_repo.get_template = AsyncMock(return_value=tmpl)
        result = await self.svc.get_template(1, 42)
        assert result is tmpl

    async def test_get_template_raises_not_found(self):
        self.svc.template_repo.get_template = AsyncMock(return_value=None)
        with pytest.raises(ResourceNotFoundError):
            await self.svc.get_template(999, 42)

    async def test_create_template_commits(self):
        tmpl = make_fee_template()
        self.svc.template_repo.create_template = AsyncMock(return_value=tmpl)
        result = await self.svc.create_template(42, {"name": "Class 5", "academic_year_id": 1})
        assert result is tmpl
        self.session.commit.assert_awaited()

    async def test_soft_delete_template_commits(self):
        self.svc.template_repo.soft_delete_template = AsyncMock(return_value=True)
        await self.svc.soft_delete_template(1, 42)
        self.session.commit.assert_awaited()

    async def test_soft_delete_template_raises_not_found(self):
        self.svc.template_repo.soft_delete_template = AsyncMock(return_value=False)
        with pytest.raises(ResourceNotFoundError):
            await self.svc.soft_delete_template(999, 42)

    # -- add_component_to_template ------------------------------------

    async def test_add_component_raises_not_found_when_template_missing(self):
        self.svc.template_repo.get_template = AsyncMock(return_value=None)
        with pytest.raises(ResourceNotFoundError):
            await self.svc.add_component_to_template(
                999, 42, {"component_id": 1, "amount": "5000"}
            )

    async def test_add_component_raises_not_found_when_component_missing(self):
        self.svc.template_repo.get_template = AsyncMock(return_value=make_fee_template())
        self.svc.component_repo.get_component = AsyncMock(return_value=None)
        with pytest.raises(ResourceNotFoundError):
            await self.svc.add_component_to_template(
                1, 42, {"component_id": 999, "amount": "5000"}
            )

    async def test_add_annual_component_without_applicable_terms_raises(self):
        """Risk flag: ANNUAL COMPONENT DOUBLE-BILLING prevention."""
        annual_comp = make_fee_component(frequency="annual")
        self.svc.template_repo.get_template = AsyncMock(return_value=make_fee_template())
        self.svc.component_repo.get_component = AsyncMock(return_value=annual_comp)
        with pytest.raises(AnnualComponentMissingTermsError):
            await self.svc.add_component_to_template(
                1, 42, {"component_id": 1, "amount": "5000"}
            )

    async def test_add_annual_component_with_applicable_terms_succeeds(self):
        annual_comp = make_fee_component(frequency="annual")
        line = make_fee_template_component()
        self.svc.template_repo.get_template = AsyncMock(return_value=make_fee_template())
        self.svc.component_repo.get_component = AsyncMock(return_value=annual_comp)
        self.svc.template_component_repo.create_line = AsyncMock(return_value=line)
        self.svc.template_component_repo.sum_template_amount = AsyncMock(
            return_value=Decimal("5000.00")
        )
        self.svc.template_repo.update_total_amount = AsyncMock()
        result = await self.svc.add_component_to_template(
            1, 42, {"component_id": 1, "amount": "5000", "applicable_terms": [1]}
        )
        assert result is line

    # -- update_template_component (Rule 1) ---------------------------

    async def test_update_template_component_flags_draft_invoices_on_amount_change(self):
        """Rule 1: amount change → DRAFT invoices flagged for regeneration."""
        line = make_fee_template_component()
        self.svc.template_component_repo.update_line = AsyncMock(return_value=line)
        self.svc.template_component_repo.sum_template_amount = AsyncMock(
            return_value=Decimal("6000.00")
        )
        self.svc.template_repo.update_total_amount = AsyncMock()

        # _flag_draft_invoices_for_template uses raw SQL
        assignments = [make_class_fee_assignment()]
        self.svc.assignment_repo.list_by_template = AsyncMock(return_value=assignments)
        # Mock raw SQL execute for flag update
        flag_result = MagicMock()
        flag_result.fetchall.return_value = [(1,), (2,)]
        self.session.execute = AsyncMock(return_value=flag_result)

        result = await self.svc.update_template_component(
            1, 1, 42, {"amount": "6000.00"}
        )
        assert result is line
        self.session.commit.assert_awaited()

    async def test_update_template_component_no_rule1_for_non_amount_change(self):
        """Rule 1 only fires when amount is in the updates dict."""
        line = make_fee_template_component()
        self.svc.template_component_repo.update_line = AsyncMock(return_value=line)
        self.svc.template_component_repo.sum_template_amount = AsyncMock(
            return_value=Decimal("5000.00")
        )
        self.svc.template_repo.update_total_amount = AsyncMock()
        # _flag_draft_invoices should NOT be called
        self.svc._flag_draft_invoices_for_template = AsyncMock(return_value=0)

        await self.svc.update_template_component(1, 1, 42, {"display_order": 2})
        self.svc._flag_draft_invoices_for_template.assert_not_awaited()

    async def test_update_template_component_raises_not_found(self):
        self.svc.template_component_repo.update_line = AsyncMock(return_value=None)
        with pytest.raises(ResourceNotFoundError):
            await self.svc.update_template_component(999, 1, 42, {"amount": "6000"})


# =====================================================================
#  FeeStructureService — ClassFeeAssignment (Rule 2)
# =====================================================================


class TestFeeStructureServiceAssignment:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.finance.services.fee_structure_service import (
            FeeStructureService,
        )

        self.session = mock_session
        self.svc = FeeStructureService(mock_session)

    async def test_create_assignment_succeeds_when_no_issued_invoices(self):
        assignment = make_class_fee_assignment()
        template = make_fee_template()

        # _class_has_issued_invoices uses raw SQL → return count=0
        no_invoice_result = mock_execute_result(scalar_one=0)
        self.session.execute = AsyncMock(return_value=no_invoice_result)
        self.svc.template_repo.get_template = AsyncMock(return_value=template)
        self.svc.assignment_repo.create_assignment = AsyncMock(return_value=assignment)

        result = await self.svc.create_assignment(
            42,
            {"class_id": 10, "academic_year_id": 1, "template_id": 1, "segment": "all"},
        )
        assert result is assignment
        self.session.commit.assert_awaited()

    async def test_create_assignment_rule2_blocks_when_issued_invoices_exist(self):
        """Rule 2: issued invoices exist → TemplateHasIssuedInvoicesError."""
        issued_result = mock_execute_result(scalar_one=3)
        self.session.execute = AsyncMock(return_value=issued_result)

        with pytest.raises(TemplateHasIssuedInvoicesError):
            await self.svc.create_assignment(
                42,
                {"class_id": 10, "academic_year_id": 1, "template_id": 1, "segment": "all"},
            )

    async def test_create_assignment_raises_not_found_when_template_missing(self):
        no_invoice_result = mock_execute_result(scalar_one=0)
        self.session.execute = AsyncMock(return_value=no_invoice_result)
        self.svc.template_repo.get_template = AsyncMock(return_value=None)

        with pytest.raises(ResourceNotFoundError):
            await self.svc.create_assignment(
                42,
                {"class_id": 10, "academic_year_id": 1, "template_id": 999, "segment": "all"},
            )

    async def test_deactivate_assignment_commits(self):
        self.svc.assignment_repo.deactivate_assignment = AsyncMock(return_value=True)
        await self.svc.deactivate_assignment(1, 42)
        self.session.commit.assert_awaited()

    async def test_deactivate_assignment_raises_not_found(self):
        self.svc.assignment_repo.deactivate_assignment = AsyncMock(return_value=False)
        with pytest.raises(ResourceNotFoundError):
            await self.svc.deactivate_assignment(999, 42)


# =====================================================================
#  FeeStructureService — FeePaymentPolicy (Rule 4)
# =====================================================================


class TestFeeStructureServicePolicy:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.finance.services.fee_structure_service import (
            FeeStructureService,
        )

        self.session = mock_session
        self.svc = FeeStructureService(mock_session)

    async def test_get_policy_for_year_raises_no_policy_error_when_missing(self):
        self.svc.policy_repo.get_for_year = AsyncMock(return_value=None)
        with pytest.raises(NoPolicyForYearError):
            await self.svc.get_policy_for_year(42, 1)

    async def test_get_policy_for_year_returns_policy_when_found(self):
        policy = make_fee_payment_policy()
        self.svc.policy_repo.get_for_year = AsyncMock(return_value=policy)
        result = await self.svc.get_policy_for_year(42, 1)
        assert result is policy

    async def test_create_policy_commits(self):
        policy = make_fee_payment_policy()
        self.svc.policy_repo.create_policy = AsyncMock(return_value=policy)
        result = await self.svc.create_policy(42, {"academic_year_id": 1})
        assert result is policy
        self.session.commit.assert_awaited()

    async def test_update_policy_rule4_blocks_when_issued_invoices_exist(self):
        """Rule 4: issued invoices exist → PolicyLockedError."""
        policy = make_fee_payment_policy()
        self.svc.policy_repo.get_policy = AsyncMock(return_value=policy)

        # _year_has_issued_invoices → count > 0
        issued_result = mock_execute_result(scalar_one=5)
        self.session.execute = AsyncMock(return_value=issued_result)

        with pytest.raises(PolicyLockedError):
            await self.svc.update_policy(1, 42, {"late_fee_value": "20.00"})

    async def test_update_policy_succeeds_when_no_issued_invoices(self):
        policy = make_fee_payment_policy()
        self.svc.policy_repo.get_policy = AsyncMock(return_value=policy)
        self.svc.policy_repo.update_policy = AsyncMock(return_value=policy)

        no_invoice_result = mock_execute_result(scalar_one=0)
        self.session.execute = AsyncMock(return_value=no_invoice_result)

        result = await self.svc.update_policy(1, 42, {"late_fee_value": "20.00"})
        assert result is policy
        self.session.commit.assert_awaited()

    async def test_update_policy_empty_updates_returns_existing(self):
        policy = make_fee_payment_policy()
        self.svc.policy_repo.get_policy = AsyncMock(return_value=policy)
        result = await self.svc.update_policy(1, 42, {})
        assert result is policy
        self.session.commit.assert_not_awaited()


# =====================================================================
#  DiscountService
# =====================================================================


class TestDiscountService:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.finance.services.discount_service import DiscountService

        self.session = mock_session
        self.svc = DiscountService(mock_session)

    # -- get_discount --------------------------------------------------

    async def test_get_discount_returns_discount(self):
        discount = make_discount()
        self.svc.discount_repo.get_discount = AsyncMock(return_value=discount)
        result = await self.svc.get_discount(1, 42)
        assert result is discount

    async def test_get_discount_raises_not_found(self):
        self.svc.discount_repo.get_discount = AsyncMock(return_value=None)
        with pytest.raises(ResourceNotFoundError):
            await self.svc.get_discount(999, 42)

    # -- create_discount -----------------------------------------------

    async def test_create_template_discount_succeeds(self):
        discount = make_discount(scope="template")
        self.svc.discount_repo.create_discount = AsyncMock(return_value=discount)
        result = await self.svc.create_discount(
            42, {"name": "Sibling Discount", "scope": "template", "type": "percentage", "value": "10"}
        )
        assert result is discount
        self.session.commit.assert_awaited()

    async def test_create_component_discount_requires_component_id(self):
        with pytest.raises(ValueError, match="component_id is required"):
            await self.svc.create_discount(
                42, {"name": "Bad", "scope": "component", "type": "flat", "value": "500"}
            )

    async def test_create_template_discount_with_component_id_raises(self):
        with pytest.raises(ValueError, match="component_id must be null"):
            await self.svc.create_discount(
                42,
                {"name": "Bad", "scope": "template", "type": "flat", "value": "500", "component_id": 1},
            )

    async def test_create_component_discount_validates_component_exists(self):
        self.svc.component_repo.get_component = AsyncMock(return_value=None)
        with pytest.raises(ResourceNotFoundError):
            await self.svc.create_discount(
                42,
                {"name": "Disc", "scope": "component", "type": "flat", "value": "500", "component_id": 999},
            )

    async def test_create_component_discount_succeeds_when_component_exists(self):
        comp = make_fee_component()
        discount = make_discount(scope="component", component_id=1)
        self.svc.component_repo.get_component = AsyncMock(return_value=comp)
        self.svc.discount_repo.create_discount = AsyncMock(return_value=discount)
        result = await self.svc.create_discount(
            42, {"name": "D", "scope": "component", "type": "flat", "value": "500", "component_id": 1}
        )
        assert result is discount

    # -- deactivate_discount -------------------------------------------

    async def test_deactivate_discount_commits(self):
        self.svc.discount_repo.soft_delete_discount = AsyncMock(return_value=True)
        await self.svc.deactivate_discount(1, 42)
        self.session.commit.assert_awaited()

    async def test_deactivate_discount_raises_not_found(self):
        self.svc.discount_repo.soft_delete_discount = AsyncMock(return_value=False)
        with pytest.raises(ResourceNotFoundError):
            await self.svc.deactivate_discount(999, 42)

    # -- assign_discount_to_student ------------------------------------

    async def test_assign_discount_validates_discount_belongs_to_school(self):
        self.svc.discount_repo.get_discount = AsyncMock(return_value=None)
        with pytest.raises(ResourceNotFoundError):
            await self.svc.assign_discount_to_student(
                42, {"student_id": 100, "discount_id": 999, "academic_year_id": 1}
            )

    async def test_assign_discount_succeeds(self):
        discount = make_discount()
        assignment = make_student_fee_discount()
        self.svc.discount_repo.get_discount = AsyncMock(return_value=discount)
        self.svc.student_discount_repo.create_assignment = AsyncMock(return_value=assignment)
        result = await self.svc.assign_discount_to_student(
            42, {"student_id": 100, "discount_id": 1, "academic_year_id": 1}
        )
        assert result is assignment
        self.session.commit.assert_awaited()

    async def test_assign_discount_reraises_duplicate_error(self):
        discount = make_discount()
        self.svc.discount_repo.get_discount = AsyncMock(return_value=discount)
        self.svc.student_discount_repo.create_assignment = AsyncMock(
            side_effect=DuplicateResourceError("StudentFeeDiscount")
        )
        with pytest.raises(DuplicateResourceError):
            await self.svc.assign_discount_to_student(
                42, {"student_id": 100, "discount_id": 1, "academic_year_id": 1}
            )

    # -- create_override -----------------------------------------------

    async def test_create_override_validates_component_exists(self):
        self.svc.component_repo.get_component = AsyncMock(return_value=None)
        with pytest.raises(ResourceNotFoundError):
            await self.svc.create_override(
                42, {"student_id": 100, "academic_year_id": 1, "component_id": 999, "override_type": "remove"}
            )

    async def test_create_override_blocks_duplicate(self):
        comp = make_fee_component()
        self.svc.component_repo.get_component = AsyncMock(return_value=comp)
        self.svc.override_repo.exists_active_override = AsyncMock(return_value=True)
        with pytest.raises(DuplicateResourceError):
            await self.svc.create_override(
                42, {"student_id": 100, "academic_year_id": 1, "component_id": 1, "override_type": "remove"}
            )

    async def test_create_override_succeeds_when_no_existing(self):
        comp = make_fee_component()
        override = make_student_fee_override()
        self.svc.component_repo.get_component = AsyncMock(return_value=comp)
        self.svc.override_repo.exists_active_override = AsyncMock(return_value=False)
        self.svc.override_repo.create_override = AsyncMock(return_value=override)
        result = await self.svc.create_override(
            42, {"student_id": 100, "academic_year_id": 1, "component_id": 1, "override_type": "remove"}
        )
        assert result is override
        self.session.commit.assert_awaited()

    async def test_deactivate_override_commits(self):
        self.svc.override_repo.deactivate_override = AsyncMock(return_value=True)
        await self.svc.deactivate_override(1, 42)
        self.session.commit.assert_awaited()

    async def test_deactivate_override_raises_not_found(self):
        self.svc.override_repo.deactivate_override = AsyncMock(return_value=False)
        with pytest.raises(ResourceNotFoundError):
            await self.svc.deactivate_override(999, 42)


# =====================================================================
#  LateFeeService — Computation Formula
# =====================================================================


class TestLateFeeServiceFormula:
    """Tests the _compute_late_fee formula directly — no DB needed."""

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.finance.services.late_fee_service import LateFeeService

        self.svc = LateFeeService(mock_session)

    def test_flat_per_day_basic(self):
        fee = self.svc._compute_late_fee(
            balance_due=Decimal("10000.00"),
            due_date=dt.date(2026, 1, 1),
            as_of_date=dt.date(2026, 1, 11),  # 10 days overdue
            late_fee_type="flat_per_day",
            late_fee_value=Decimal("10.00"),
            late_fee_grace_days=0,
            late_fee_max_cap=None,
        )
        assert fee == Decimal("100.00")  # 10 days * ₹10

    def test_flat_per_day_with_grace_period(self):
        fee = self.svc._compute_late_fee(
            balance_due=Decimal("10000.00"),
            due_date=dt.date(2026, 1, 1),
            as_of_date=dt.date(2026, 1, 8),  # 7 days after due date
            late_fee_type="flat_per_day",
            late_fee_value=Decimal("10.00"),
            late_fee_grace_days=7,  # 7-day grace period
            late_fee_max_cap=None,
        )
        assert fee == Decimal("0.00")  # Within grace period

    def test_flat_per_day_just_after_grace(self):
        fee = self.svc._compute_late_fee(
            balance_due=Decimal("10000.00"),
            due_date=dt.date(2026, 1, 1),
            as_of_date=dt.date(2026, 1, 9),  # 8 days, grace=7
            late_fee_type="flat_per_day",
            late_fee_value=Decimal("10.00"),
            late_fee_grace_days=7,
            late_fee_max_cap=None,
        )
        assert fee == Decimal("10.00")  # 1 day after grace

    def test_flat_per_day_with_max_cap(self):
        fee = self.svc._compute_late_fee(
            balance_due=Decimal("10000.00"),
            due_date=dt.date(2026, 1, 1),
            as_of_date=dt.date(2026, 2, 1),  # 31 days = ₹310 but capped
            late_fee_type="flat_per_day",
            late_fee_value=Decimal("10.00"),
            late_fee_grace_days=0,
            late_fee_max_cap=Decimal("200.00"),
        )
        assert fee == Decimal("200.00")

    def test_pct_per_month_basic(self):
        fee = self.svc._compute_late_fee(
            balance_due=Decimal("10000.00"),
            due_date=dt.date(2026, 1, 1),
            as_of_date=dt.date(2026, 1, 31),  # 30 days = 1 month
            late_fee_type="pct_per_month",
            late_fee_value=Decimal("2.00"),  # 2% per month
            late_fee_grace_days=0,
            late_fee_max_cap=None,
        )
        # 10000 * 2/100 * (30/30) = 200.00
        assert fee == Decimal("200.00")

    def test_pct_per_month_with_cap(self):
        fee = self.svc._compute_late_fee(
            balance_due=Decimal("50000.00"),
            due_date=dt.date(2026, 1, 1),
            as_of_date=dt.date(2026, 3, 1),  # ~59 days
            late_fee_type="pct_per_month",
            late_fee_value=Decimal("5.00"),
            late_fee_grace_days=0,
            late_fee_max_cap=Decimal("500.00"),
        )
        assert fee == Decimal("500.00")

    def test_late_fee_type_none_returns_zero(self):
        fee = self.svc._compute_late_fee(
            balance_due=Decimal("10000.00"),
            due_date=dt.date(2026, 1, 1),
            as_of_date=dt.date(2026, 2, 1),
            late_fee_type="none",
            late_fee_value=Decimal("10.00"),
            late_fee_grace_days=0,
            late_fee_max_cap=None,
        )
        assert fee == Decimal("0.00")

    def test_unknown_type_returns_zero(self):
        fee = self.svc._compute_late_fee(
            balance_due=Decimal("10000.00"),
            due_date=dt.date(2026, 1, 1),
            as_of_date=dt.date(2026, 1, 11),
            late_fee_type="unknown_type",
            late_fee_value=Decimal("10.00"),
            late_fee_grace_days=0,
            late_fee_max_cap=None,
        )
        assert fee == Decimal("0.00")

    def test_not_yet_overdue_returns_zero(self):
        fee = self.svc._compute_late_fee(
            balance_due=Decimal("10000.00"),
            due_date=dt.date(2026, 1, 10),
            as_of_date=dt.date(2026, 1, 5),  # Before due date
            late_fee_type="flat_per_day",
            late_fee_value=Decimal("10.00"),
            late_fee_grace_days=0,
            late_fee_max_cap=None,
        )
        assert fee == Decimal("0.00")

    def test_exactly_on_due_date_returns_zero(self):
        fee = self.svc._compute_late_fee(
            balance_due=Decimal("10000.00"),
            due_date=dt.date(2026, 1, 10),
            as_of_date=dt.date(2026, 1, 10),
            late_fee_type="flat_per_day",
            late_fee_value=Decimal("10.00"),
            late_fee_grace_days=0,
            late_fee_max_cap=None,
        )
        assert fee == Decimal("0.00")


# =====================================================================
#  LateFeeService — Accountant Actions
# =====================================================================


class TestLateFeeServiceActions:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.finance.services.late_fee_service import LateFeeService

        self.session = mock_session
        self.svc = LateFeeService(mock_session)

    # -- apply_late_fee ------------------------------------------------

    async def test_apply_late_fee_raises_not_found_when_log_missing(self):
        self.svc.late_fee_repo.get_log = AsyncMock(return_value=None)
        with pytest.raises(ResourceNotFoundError):
            await self.svc.apply_late_fee(999, 42, "user-1")

    async def test_apply_late_fee_raises_value_error_when_not_pending(self):
        log = make_late_fee_log(status="applied")
        self.svc.late_fee_repo.get_log = AsyncMock(return_value=log)
        with pytest.raises(ValueError, match="'applied'"):
            await self.svc.apply_late_fee(1, 42, "user-1")

    async def test_apply_late_fee_raises_not_found_when_invoice_missing(self):
        log = make_late_fee_log(status="pending")
        self.svc.late_fee_repo.get_log = AsyncMock(return_value=log)
        self.svc.invoice_repo.get_invoice = AsyncMock(return_value=None)
        with pytest.raises(ResourceNotFoundError):
            await self.svc.apply_late_fee(1, 42, "user-1")

    async def test_apply_late_fee_raises_value_error_for_paid_invoice(self):
        log = make_late_fee_log(status="pending")
        invoice = make_invoice(status="paid")
        self.svc.late_fee_repo.get_log = AsyncMock(return_value=log)
        self.svc.invoice_repo.get_invoice = AsyncMock(return_value=invoice)
        with pytest.raises(ValueError, match="'paid'"):
            await self.svc.apply_late_fee(1, 42, "user-1")

    async def test_apply_late_fee_raises_value_error_for_cancelled_invoice(self):
        log = make_late_fee_log(status="pending")
        invoice = make_invoice(status="cancelled")
        self.svc.late_fee_repo.get_log = AsyncMock(return_value=log)
        self.svc.invoice_repo.get_invoice = AsyncMock(return_value=invoice)
        with pytest.raises(ValueError, match="'cancelled'"):
            await self.svc.apply_late_fee(1, 42, "user-1")

    async def test_apply_late_fee_executes_atomic_update_and_commits(self):
        log = make_late_fee_log(status="pending", late_fee_amount=Decimal("100.00"))
        invoice = make_invoice(status="issued")
        self.svc.late_fee_repo.get_log = AsyncMock(return_value=log)
        self.svc.invoice_repo.get_invoice = AsyncMock(return_value=invoice)
        self.svc.late_fee_repo.mark_applied = AsyncMock(return_value=log)

        # Mock the raw SQL UPDATE
        update_result = MagicMock()
        self.session.execute = AsyncMock(return_value=update_result)

        await self.svc.apply_late_fee(1, 42, "user-1")

        # Verify atomic SQL was executed, flush called, commit called
        self.session.execute.assert_awaited()
        self.session.flush.assert_awaited()
        self.session.commit.assert_awaited()
        # PDF cache invalidated
        assert invoice.pdf_r2_key is None

    # -- waive_late_fee ------------------------------------------------

    async def test_waive_late_fee_raises_not_found_when_log_missing(self):
        self.svc.late_fee_repo.get_log = AsyncMock(return_value=None)
        with pytest.raises(ResourceNotFoundError):
            await self.svc.waive_late_fee(999, 42, "user-1", "reason")

    async def test_waive_late_fee_raises_value_error_when_already_applied(self):
        log = make_late_fee_log(status="applied")
        self.svc.late_fee_repo.get_log = AsyncMock(return_value=log)
        with pytest.raises(ValueError):
            await self.svc.waive_late_fee(1, 42, "user-1", "reason")

    async def test_waive_late_fee_succeeds_for_pending_log(self):
        log = make_late_fee_log(status="pending")
        self.svc.late_fee_repo.get_log = AsyncMock(return_value=log)
        self.svc.late_fee_repo.mark_waived = AsyncMock(return_value=log)
        await self.svc.waive_late_fee(1, 42, "user-1", "Staff error")
        self.svc.late_fee_repo.mark_waived.assert_awaited_with(
            log_id=1,
            school_id=42,
            waived_by="user-1",
            waive_reason="Staff error",
        )
        self.session.commit.assert_awaited()

    # -- compute_late_fees_nightly (integration of formula + repo) -----

    async def test_nightly_job_returns_zero_counts_when_no_overdue(self):
        self.svc.late_fee_repo.get_overdue_invoices_for_nightly_job = AsyncMock(
            return_value=[]
        )
        result = await self.svc.compute_late_fees_nightly(42, 1)
        assert result["processed"] == 0
        assert result["skipped_already_logged"] == 0

    async def test_nightly_job_skips_within_grace_period(self):
        """Invoices 1 day overdue with 7-day grace → skipped."""
        overdue_rows = [
            {
                "invoice_id": 1,
                "student_id": 100,
                "due_date": dt.date.today() - dt.timedelta(days=1),
                "balance_due": Decimal("10000"),
                "total_amount": Decimal("10000"),
                "late_fee_type": "flat_per_day",
                "late_fee_value": Decimal("10"),
                "late_fee_grace_days": 7,
                "late_fee_max_cap": None,
            }
        ]
        self.svc.late_fee_repo.get_overdue_invoices_for_nightly_job = AsyncMock(
            return_value=overdue_rows
        )
        result = await self.svc.compute_late_fees_nightly(42, 1)
        assert result["skipped_already_logged"] == 1
        assert result["processed"] == 0

    async def test_nightly_job_processes_overdue_invoice(self):
        overdue_rows = [
            {
                "invoice_id": 1,
                "student_id": 100,
                "due_date": dt.date.today() - dt.timedelta(days=10),
                "balance_due": Decimal("10000"),
                "total_amount": Decimal("10000"),
                "late_fee_type": "flat_per_day",
                "late_fee_value": Decimal("10"),
                "late_fee_grace_days": 0,
                "late_fee_max_cap": None,
            }
        ]
        self.svc.late_fee_repo.get_overdue_invoices_for_nightly_job = AsyncMock(
            return_value=overdue_rows
        )
        self.svc.late_fee_repo.create_log = AsyncMock(return_value=make_late_fee_log())
        result = await self.svc.compute_late_fees_nightly(42, 1)
        assert result["processed"] == 1
        self.svc.late_fee_repo.create_log.assert_awaited_once()
        self.session.commit.assert_awaited()


# =====================================================================
#  VoucherService
# =====================================================================


class TestVoucherService:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.finance.services.voucher_service import VoucherService

        self.session = mock_session
        self.svc = VoucherService(mock_session)

    # -- category CRUD -------------------------------------------------

    async def test_get_category_returns_category(self):
        cat = make_expense_category()
        self.svc.category_repo.get_category = AsyncMock(return_value=cat)
        result = await self.svc.get_category(1, 42)
        assert result is cat

    async def test_get_category_raises_not_found(self):
        self.svc.category_repo.get_category = AsyncMock(return_value=None)
        with pytest.raises(ResourceNotFoundError):
            await self.svc.get_category(999, 42)

    async def test_create_category_commits(self):
        cat = make_expense_category()
        self.svc.category_repo.create_category = AsyncMock(return_value=cat)
        result = await self.svc.create_category(42, {"name": "Transport"})
        assert result is cat
        self.session.commit.assert_awaited()

    async def test_create_category_reraises_duplicate_error(self):
        self.svc.category_repo.create_category = AsyncMock(
            side_effect=DuplicateResourceError("ExpenseCategory")
        )
        with pytest.raises(DuplicateResourceError):
            await self.svc.create_category(42, {"name": "Transport"})

    async def test_deactivate_category_commits(self):
        self.svc.category_repo.soft_delete_category = AsyncMock(return_value=True)
        await self.svc.deactivate_category(1, 42)
        self.session.commit.assert_awaited()

    async def test_deactivate_category_raises_not_found(self):
        self.svc.category_repo.soft_delete_category = AsyncMock(return_value=False)
        with pytest.raises(ResourceNotFoundError):
            await self.svc.deactivate_category(999, 42)

    # -- voucher CRUD --------------------------------------------------

    async def test_get_voucher_returns_voucher(self):
        voucher = make_expense_voucher()
        self.svc.voucher_repo.get_voucher = AsyncMock(return_value=voucher)
        result = await self.svc.get_voucher(1, 42)
        assert result is voucher

    async def test_get_voucher_raises_not_found(self):
        self.svc.voucher_repo.get_voucher = AsyncMock(return_value=None)
        with pytest.raises(ResourceNotFoundError):
            await self.svc.get_voucher(999, 42)

    async def test_create_voucher_validates_category_exists(self):
        self.svc.category_repo.get_category = AsyncMock(return_value=None)
        with pytest.raises(ResourceNotFoundError):
            await self.svc.create_voucher(
                42, 1,
                {"category_id": 999, "amount": "5000", "title": "Bus fuel", "payment_method": "cash"},
                created_by="user-1",
            )

    async def test_create_voucher_generates_number_and_commits(self):
        cat = make_expense_category()
        voucher = make_expense_voucher()
        self.svc.category_repo.get_category = AsyncMock(return_value=cat)
        self.svc.voucher_seq_repo.next_voucher_number = AsyncMock(
            return_value="EXP/2025-26/000001"
        )
        self.svc.voucher_repo.create_voucher = AsyncMock(return_value=voucher)

        result = await self.svc.create_voucher(
            42, 1,
            {"category_id": 1, "amount": "5000", "title": "Bus fuel", "payment_method": "cash"},
            created_by="user-1",
        )
        assert result is voucher
        self.svc.voucher_seq_repo.next_voucher_number.assert_awaited_once()
        self.session.commit.assert_awaited()

    async def test_create_voucher_status_is_pending(self):
        cat = make_expense_category()
        captured_data: dict = {}

        async def capture_create(school_id, data):
            captured_data.update(data)
            return make_expense_voucher(status=data.get("status", "pending"))

        self.svc.category_repo.get_category = AsyncMock(return_value=cat)
        self.svc.voucher_seq_repo.next_voucher_number = AsyncMock(return_value="EXP/1")
        self.svc.voucher_repo.create_voucher = capture_create

        await self.svc.create_voucher(
            42, 1,
            {"category_id": 1, "amount": "5000", "title": "T", "payment_method": "cash"},
            created_by="user-1",
        )
        assert captured_data["status"] == "pending"

    # -- approval workflow ---------------------------------------------

    async def test_approve_voucher_raises_not_found_when_missing(self):
        self.svc.voucher_repo.get_voucher = AsyncMock(return_value=None)
        with pytest.raises(ResourceNotFoundError):
            await self.svc.approve_voucher(999, 42, "principal-1")

    async def test_approve_voucher_raises_value_error_when_not_pending(self):
        voucher = make_expense_voucher(status="approved")
        self.svc.voucher_repo.get_voucher = AsyncMock(return_value=voucher)
        with pytest.raises(ValueError, match="'approved'"):
            await self.svc.approve_voucher(1, 42, "principal-1")

    async def test_approve_voucher_succeeds_for_pending(self):
        voucher = make_expense_voucher(status="pending")
        approved_voucher = make_expense_voucher(status="approved")
        self.svc.voucher_repo.get_voucher = AsyncMock(return_value=voucher)
        self.svc.voucher_repo.approve_voucher = AsyncMock(return_value=approved_voucher)
        result = await self.svc.approve_voucher(1, 42, "principal-1", "Looks good")
        assert result is approved_voucher
        self.session.commit.assert_awaited()

    async def test_reject_voucher_raises_value_error_when_not_pending(self):
        voucher = make_expense_voucher(status="rejected")
        self.svc.voucher_repo.get_voucher = AsyncMock(return_value=voucher)
        with pytest.raises(ValueError, match="'rejected'"):
            await self.svc.reject_voucher(1, 42, "principal-1", "reason")

    async def test_reject_voucher_succeeds_for_pending(self):
        voucher = make_expense_voucher(status="pending")
        rejected_voucher = make_expense_voucher(status="rejected")
        self.svc.voucher_repo.get_voucher = AsyncMock(return_value=voucher)
        self.svc.voucher_repo.reject_voucher = AsyncMock(return_value=rejected_voucher)
        result = await self.svc.reject_voucher(1, 42, "principal-1", "Incorrect amount")
        assert result is rejected_voucher
        self.session.commit.assert_awaited()

    # -- receipt upload ------------------------------------------------

    async def test_attach_receipt_scan_commits(self):
        self.svc.voucher_repo.update_receipt_key = AsyncMock()
        await self.svc.attach_receipt_scan(1, 42, "voucher_receipts/42/2025-26/1_20260101.jpg")
        self.svc.voucher_repo.update_receipt_key.assert_awaited_once()
        self.session.commit.assert_awaited()


# =====================================================================
#  TransportZoneService
# =====================================================================


class TestTransportZoneService:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.finance.services.transport_zone_service import (
            TransportZoneService,
        )

        self.session = mock_session
        self.svc = TransportZoneService(mock_session)

    async def test_get_zone_returns_zone(self):
        zone = make_transport_zone()
        self.svc.zone_repo.get_zone = AsyncMock(return_value=zone)
        result = await self.svc.get_zone(1, 42)
        assert result is zone

    async def test_get_zone_raises_not_found(self):
        self.svc.zone_repo.get_zone = AsyncMock(return_value=None)
        with pytest.raises(ResourceNotFoundError):
            await self.svc.get_zone(999, 42)

    async def test_create_zone_commits(self):
        zone = make_transport_zone()
        self.svc.zone_repo.create_zone = AsyncMock(return_value=zone)
        result = await self.svc.create_zone(
            42, {"zone_name": "Zone A", "amount": "1200", "academic_year_id": 1}
        )
        assert result is zone
        self.session.commit.assert_awaited()

    async def test_update_zone_empty_updates_returns_existing(self):
        zone = make_transport_zone()
        self.svc.zone_repo.get_zone = AsyncMock(return_value=zone)
        result = await self.svc.update_zone(1, 42, {})
        assert result is zone
        self.session.commit.assert_not_awaited()

    async def test_update_zone_commits_on_real_changes(self):
        zone = make_transport_zone()
        updated_zone = make_transport_zone(amount=Decimal("1500.00"))
        self.svc.zone_repo.update_zone = AsyncMock(return_value=updated_zone)
        result = await self.svc.update_zone(1, 42, {"amount": "1500.00"})
        assert result is updated_zone
        self.session.commit.assert_awaited()

    async def test_deactivate_zone_commits(self):
        self.svc.zone_repo.soft_delete_zone = AsyncMock(return_value=True)
        await self.svc.deactivate_zone(1, 42)
        self.session.commit.assert_awaited()

    async def test_deactivate_zone_raises_not_found(self):
        self.svc.zone_repo.soft_delete_zone = AsyncMock(return_value=False)
        with pytest.raises(ResourceNotFoundError):
            await self.svc.deactivate_zone(999, 42)

    # -- zone resolution -----------------------------------------------

    async def test_resolve_zone_amount_returns_zone_amount_when_found(self):
        self.svc.zone_repo.resolve_zone_amount_for_student = AsyncMock(
            return_value=Decimal("1200.00")
        )
        amount = await self.svc.resolve_zone_amount_for_student(
            student_id=100,
            academic_year_id=1,
            fallback_template_amount=Decimal("1000.00"),
            school_id=42,
        )
        assert amount == Decimal("1200.00")

    async def test_resolve_zone_amount_falls_back_when_no_zone(self):
        self.svc.zone_repo.resolve_zone_amount_for_student = AsyncMock(return_value=None)
        amount = await self.svc.resolve_zone_amount_for_student(
            student_id=100,
            academic_year_id=1,
            fallback_template_amount=Decimal("1000.00"),
            school_id=42,
        )
        assert amount == Decimal("1000.00")

    # -- assign_stop_to_zone -------------------------------------------

    async def test_assign_stop_to_zone_raises_not_found_when_zone_missing(self):
        self.svc.zone_repo.get_zone = AsyncMock(return_value=None)
        with pytest.raises(ResourceNotFoundError):
            await self.svc.assign_stop_to_zone(
                stop_id=5, zone_id=999, school_id=42,
                changed_by_user_id="user-1", academic_year_id=1,
            )

    async def test_assign_stop_to_zone_raises_not_found_when_stop_missing(self):
        zone = make_transport_zone()
        self.svc.zone_repo.get_zone = AsyncMock(return_value=zone)
        self.svc.zone_repo.assign_stop_to_zone = AsyncMock(return_value=False)
        with pytest.raises(ResourceNotFoundError):
            await self.svc.assign_stop_to_zone(
                stop_id=999, zone_id=1, school_id=42,
                changed_by_user_id="user-1", academic_year_id=1,
            )

    async def test_assign_stop_to_zone_logs_student_changes_and_commits(self):
        zone = make_transport_zone()
        self.svc.zone_repo.get_zone = AsyncMock(return_value=zone)
        self.svc.zone_repo.assign_stop_to_zone = AsyncMock(return_value=True)
        self.svc._log_zone_change_for_stop_students = AsyncMock()

        await self.svc.assign_stop_to_zone(
            stop_id=5, zone_id=1, school_id=42,
            changed_by_user_id="user-1", academic_year_id=1,
        )
        self.svc._log_zone_change_for_stop_students.assert_awaited_once()
        self.session.commit.assert_awaited()


# =====================================================================
#  RazorpayService — Signature Verification Only
#  (create_order and webhook tests are skipped per team decision)
# =====================================================================


class TestRazorpayServiceSignatureVerification:
    """
    Tests only the HMAC signature verification logic.
    HTTP client and DB credential lookup are mocked.

    SKIPPED:
      - create_order: requires live HTTP client + Razorpay sandbox
      - RazorpayWebhookService: full Razorpay integration tests skipped
    """

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.finance.services.razorpay_service import RazorpayService
        from app.modules.finance.exceptions import PaymentSignatureInvalidError

        self.PaymentSignatureInvalidError = PaymentSignatureInvalidError

        mock_http = MagicMock()
        self.svc = RazorpayService(mock_session, mock_http)

    async def test_verify_signature_raises_on_invalid_signature(self):
        """Invalid signature → PaymentSignatureInvalidError."""
        self.svc._get_credentials = AsyncMock(return_value=("key_id", "secret123"))
        with pytest.raises(self.PaymentSignatureInvalidError):
            await self.svc.verify_signature(
                school_id=42,
                razorpay_order_id="order_abc",
                razorpay_payment_id="pay_xyz",
                razorpay_signature="invalid_signature",
            )

    async def test_verify_signature_returns_true_for_valid_signature(self):
        """Valid HMAC-SHA256 signature → returns True."""
        import hashlib
        import hmac as _hmac

        key_secret = "test_secret_key"
        order_id = "order_abc123"
        payment_id = "pay_xyz789"
        message = f"{order_id}|{payment_id}"
        valid_sig = _hmac.new(
            key_secret.encode("utf-8"),
            message.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

        self.svc._get_credentials = AsyncMock(return_value=("key_id", key_secret))
        result = await self.svc.verify_signature(
            school_id=42,
            razorpay_order_id=order_id,
            razorpay_payment_id=payment_id,
            razorpay_signature=valid_sig,
        )
        assert result is True

    def test_verify_webhook_signature_returns_true_for_valid(self):
        """Static method — no DB, no HTTP."""
        import hashlib
        import hmac as _hmac

        secret = "webhook_secret"
        body = b'{"event":"payment.captured"}'
        expected = _hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()

        from app.modules.finance.services.razorpay_service import RazorpayService

        result = RazorpayService.verify_webhook_signature(
            raw_body=body,
            signature_header=expected,
            webhook_secret=secret,
        )
        assert result is True

    def test_verify_webhook_signature_returns_false_for_invalid(self):
        from app.modules.finance.services.razorpay_service import RazorpayService

        result = RazorpayService.verify_webhook_signature(
            raw_body=b'{"event":"payment.captured"}',
            signature_header="definitely_wrong_signature",
            webhook_secret="webhook_secret",
        )
        assert result is False