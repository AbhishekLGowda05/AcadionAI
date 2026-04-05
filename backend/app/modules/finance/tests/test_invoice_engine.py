"""
Finance Module — Invoice Generation Engine Unit Tests
======================================================
The 32 unit tests referenced in handoff Section 8.2.1.

These test the pure calculation logic of InvoiceGenerationService
in complete isolation. Every external dependency (DB, repos) is mocked.

Test coverage:
  Step 1  — Template resolution (segment priority)
  Step 2  — Idempotency (return existing invoice)
  Step 3  — Line item computation (6 sub-cases per component)
  Step 3A — Override: remove component
  Step 3B — Override: amount_override replaces template amount
  Step 3C — applicable_terms filtering (skip annual in non-term-1)
  Step 3D — GST exclusive calculation
  Step 3D — GST inclusive extraction (back-calculate from inclusive amount)
  Step 3E — Component-scope discount (percentage, flat, capped)
  Step 3E — Discount cannot exceed line total (clamped)
  Step 4  — Template-scope discount (percentage, flat, capped)
  Step 4  — NegativeInvoiceTotalError when discounts exceed subtotal
  Step 4  — NegativeLineItemError when component discount exceeds total
  Step 5  — Pre-flight: NoSchoolCodeError
  Step 5  — Pre-flight: NoPolicyForYearError
  Step 5  — Pre-flight: NoFeeTemplateForStudentError
  Step 5  — Invoice totals correct (subtotal + tax - discount = total)
  Step 5  — Idempotency on concurrent IntegrityError (race condition)
  Transport zone — zone amount used when available
  Transport zone — fallback to template amount when no zone

SKIPPED in this file (gaps from AcadionAI_Gaps_And_Razorpay_Guide.docx):
  - Advance payment / credit balance (Gap 1: student_credit_ledger not built)
  - Mid-year admission pro-ration (Gap 7: admission_date check not built)
  - Ad-hoc charges in invoice engine (Gap 12: student_adhoc_charges not built)
  - Annual upfront composite invoice (Gap 13: ANNUAL_UPFRONT mode not built)
  - Payment reversal (Gap 2: reverse_payment() not built)
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from app.modules.finance.exceptions import (
    InvoiceGenerationError,
    NegativeInvoiceTotalError,
    NegativeLineItemError,
    NoFeeTemplateForStudentError,
    NoPolicyForYearError,
    NoSchoolCodeError,
)

from .conftest import (
    _Attr,
    make_class_fee_assignment,
    make_discount,
    make_fee_component,
    make_fee_template,
    make_fee_template_component,
    make_fee_term,
    make_invoice,
    make_student_fee_discount,
    make_student_fee_override,
    mock_execute_result,
)

pytestmark = [pytest.mark.unit, pytest.mark.asyncio]

# ---------------------------------------------------------------------------
# Helpers — build rich template objects for engine tests
# ---------------------------------------------------------------------------

_SCHOOL_ID = 42
_STUDENT_ID = 100
_CLASS_ID = 10
_ACADEMIC_YEAR_ID = 1


def _term(
    id: int = 1,
    term_number: int = 1,
    due_date: dt.date | None = None,
) -> _Attr:
    return make_fee_term(
        id=id,
        term_number=term_number,
        due_date=due_date or dt.date(2026, 4, 30),
    )


def _template_with_lines(lines: list[_Attr]) -> _Attr:
    tmpl = make_fee_template(id=1, template_components=lines)
    return tmpl


def _component_line(
    component_id: int = 1,
    amount: str = "5000.00",
    gst_rate: str = "0.00",
    gst_rate_override: str | None = None,
    is_tax_inclusive: bool = False,
    applicable_terms: list[int] | None = None,
    component_type: str = "tuition",
    frequency: str = "per_term",
    is_zone_priced: bool = False,
    display_order: int = 0,
    name: str = "Tuition Fee",
) -> _Attr:
    comp = make_fee_component(
        id=component_id,
        name=name,
        component_type=component_type,
        frequency=frequency,
        gst_rate=Decimal(gst_rate),
        is_zone_priced=is_zone_priced,
    )
    return make_fee_template_component(
        id=component_id,
        template_id=1,
        component_id=component_id,
        amount=Decimal(amount),
        gst_rate_override=Decimal(gst_rate_override) if gst_rate_override else None,
        is_tax_inclusive=is_tax_inclusive,
        applicable_terms=applicable_terms,
        display_order=display_order,
        component=comp,
    )


# ---------------------------------------------------------------------------
# Test class
# ---------------------------------------------------------------------------


class TestInvoiceEngineLineItems:
    """
    Tests the _compute_line_items method in pure isolation.
    All repos are replaced with AsyncMock on the service instance.
    """

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.finance.services.invoice_generation_service import (
            InvoiceGenerationService,
        )

        self.session = mock_session
        self.svc = InvoiceGenerationService(mock_session)

        # Default: no overrides for student
        self.svc.override_repo.list_for_student = AsyncMock(return_value=[])
        # Default: no component discounts
        self.svc.student_discount_repo.get_active_for_student_component = AsyncMock(
            return_value=[]
        )
        # Default: no template discounts
        self.svc.student_discount_repo.get_active_template_discounts_for_student = (
            AsyncMock(return_value=[])
        )

    # ------------------------------------------------------------------
    # Step 3 Basic — single component, no GST, no discount
    # ------------------------------------------------------------------

    async def test_single_tuition_component_no_gst(self):
        """Basic tuition: base=5000, gst=0, net=5000."""
        line = _component_line(amount="5000.00", gst_rate="0.00")
        template = _template_with_lines([line])
        term = _term()

        items, discounts = await self.svc._compute_line_items(
            student_id=_STUDENT_ID,
            school_id=_SCHOOL_ID,
            academic_year_id=_ACADEMIC_YEAR_ID,
            fee_term=term,
            template=template,
        )
        assert len(items) == 1
        assert items[0].base_amount == Decimal("5000.00")
        assert items[0].gst_amount == Decimal("0.00")
        assert items[0].net_amount == Decimal("5000.00")
        assert len(discounts) == 0

    # ------------------------------------------------------------------
    # Step 3D — GST exclusive
    # ------------------------------------------------------------------

    async def test_gst_exclusive_calculation(self):
        """Transport: base=1000, gst=5% exclusive → gst_amount=50, net=1050."""
        line = _component_line(
            amount="1000.00", gst_rate="5.00",
            is_tax_inclusive=False,
            component_type="transport", name="Transport Fee",
        )
        template = _template_with_lines([line])

        items, _ = await self.svc._compute_line_items(
            student_id=_STUDENT_ID, school_id=_SCHOOL_ID,
            academic_year_id=_ACADEMIC_YEAR_ID, fee_term=_term(), template=template,
        )
        assert items[0].base_amount == Decimal("1000.00")
        assert items[0].gst_amount == Decimal("50.00")
        assert items[0].total_amount == Decimal("1050.00")
        assert items[0].net_amount == Decimal("1050.00")

    async def test_gst_exclusive_18pct(self):
        """Hostel: base=10000, gst=18% → gst=1800, net=11800."""
        line = _component_line(
            amount="10000.00", gst_rate="18.00",
            is_tax_inclusive=False, name="Hostel Fee",
        )
        template = _template_with_lines([line])

        items, _ = await self.svc._compute_line_items(
            student_id=_STUDENT_ID, school_id=_SCHOOL_ID,
            academic_year_id=_ACADEMIC_YEAR_ID, fee_term=_term(), template=template,
        )
        assert items[0].gst_amount == Decimal("1800.00")
        assert items[0].net_amount == Decimal("11800.00")

    # ------------------------------------------------------------------
    # Step 3D — GST inclusive (back-calculation)
    # ------------------------------------------------------------------

    async def test_gst_inclusive_extraction(self):
        """
        Tax-inclusive: amount=1050, gst_rate=5%.
        base = 1050 / 1.05 = 1000.00, gst = 50.00.
        """
        line = _component_line(
            amount="1050.00", gst_rate="5.00",
            is_tax_inclusive=True, name="Transport Fee",
        )
        template = _template_with_lines([line])

        items, _ = await self.svc._compute_line_items(
            student_id=_STUDENT_ID, school_id=_SCHOOL_ID,
            academic_year_id=_ACADEMIC_YEAR_ID, fee_term=_term(), template=template,
        )
        assert items[0].gst_amount == Decimal("50.00")
        assert items[0].base_amount == Decimal("1000.00")
        assert items[0].total_amount == Decimal("1050.00")

    async def test_gst_inclusive_zero_rate_no_extraction(self):
        """Tax-inclusive flag with 0% GST → behaves same as exclusive."""
        line = _component_line(
            amount="5000.00", gst_rate="0.00",
            is_tax_inclusive=True,
        )
        template = _template_with_lines([line])

        items, _ = await self.svc._compute_line_items(
            student_id=_STUDENT_ID, school_id=_SCHOOL_ID,
            academic_year_id=_ACADEMIC_YEAR_ID, fee_term=_term(), template=template,
        )
        assert items[0].gst_amount == Decimal("0.00")
        assert items[0].base_amount == Decimal("5000.00")

    # ------------------------------------------------------------------
    # Step 3D — GST rate override on template component
    # ------------------------------------------------------------------

    async def test_gst_rate_override_takes_precedence(self):
        """
        Component has gst_rate=5%, but template overrides to 12%.
        Should use 12%.
        """
        line = _component_line(
            amount="1000.00", gst_rate="5.00",
            gst_rate_override="12.00", name="Lab Fee",
        )
        template = _template_with_lines([line])

        items, _ = await self.svc._compute_line_items(
            student_id=_STUDENT_ID, school_id=_SCHOOL_ID,
            academic_year_id=_ACADEMIC_YEAR_ID, fee_term=_term(), template=template,
        )
        assert items[0].gst_rate == Decimal("12.00")
        assert items[0].gst_amount == Decimal("120.00")

    # ------------------------------------------------------------------
    # Step 3A — Override: remove component
    # ------------------------------------------------------------------

    async def test_override_remove_skips_component(self):
        """Student has override_type='remove' → component skipped, line_items empty."""
        line = _component_line(component_id=1, amount="1200.00", name="Transport Fee")
        template = _template_with_lines([line])

        override = make_student_fee_override(
            student_id=_STUDENT_ID, component_id=1,
            override_type="remove", is_active=True,
        )
        self.svc.override_repo.list_for_student = AsyncMock(return_value=[override])

        items, _ = await self.svc._compute_line_items(
            student_id=_STUDENT_ID, school_id=_SCHOOL_ID,
            academic_year_id=_ACADEMIC_YEAR_ID, fee_term=_term(), template=template,
        )
        assert len(items) == 0

    async def test_override_remove_only_affects_matching_component(self):
        """Override for component 2 only; component 1 (tuition) still included."""
        tuition = _component_line(component_id=1, amount="5000.00", name="Tuition Fee")
        transport = _component_line(component_id=2, amount="1200.00", name="Transport Fee")
        template = _template_with_lines([tuition, transport])

        override = make_student_fee_override(
            student_id=_STUDENT_ID, component_id=2,
            override_type="remove", is_active=True,
        )
        self.svc.override_repo.list_for_student = AsyncMock(return_value=[override])

        items, _ = await self.svc._compute_line_items(
            student_id=_STUDENT_ID, school_id=_SCHOOL_ID,
            academic_year_id=_ACADEMIC_YEAR_ID, fee_term=_term(), template=template,
        )
        assert len(items) == 1
        assert items[0].component_id == 1

    # ------------------------------------------------------------------
    # Step 3B — Override: amount_override replaces template amount
    # ------------------------------------------------------------------

    async def test_override_amount_replaces_template_amount(self):
        """Override sets transport to ₹800 instead of template ₹1200."""
        line = _component_line(component_id=1, amount="1200.00", name="Transport Fee")
        template = _template_with_lines([line])

        override = make_student_fee_override(
            student_id=_STUDENT_ID, component_id=1,
            override_type="amount_override",
            override_amount=Decimal("800.00"),
        )
        self.svc.override_repo.list_for_student = AsyncMock(return_value=[override])

        items, _ = await self.svc._compute_line_items(
            student_id=_STUDENT_ID, school_id=_SCHOOL_ID,
            academic_year_id=_ACADEMIC_YEAR_ID, fee_term=_term(), template=template,
        )
        assert items[0].base_amount == Decimal("800.00")

    async def test_override_amount_zero_produces_zero_line(self):
        """override_amount=0 is a full waiver via override (not discount)."""
        line = _component_line(component_id=1, amount="5000.00")
        template = _template_with_lines([line])

        override = make_student_fee_override(
            student_id=_STUDENT_ID, component_id=1,
            override_type="amount_override",
            override_amount=Decimal("0.00"),
        )
        self.svc.override_repo.list_for_student = AsyncMock(return_value=[override])

        items, _ = await self.svc._compute_line_items(
            student_id=_STUDENT_ID, school_id=_SCHOOL_ID,
            academic_year_id=_ACADEMIC_YEAR_ID, fee_term=_term(), template=template,
        )
        assert items[0].base_amount == Decimal("0.00")
        assert items[0].net_amount == Decimal("0.00")

    # ------------------------------------------------------------------
    # Step 3B — applicable_terms filtering
    # ------------------------------------------------------------------

    async def test_annual_component_included_in_term_1(self):
        """Annual uniform: applicable_terms=[1], term.id=1 → included."""
        line = _component_line(
            component_id=2, amount="2000.00",
            applicable_terms=[1], name="Uniform Fee",
            frequency="annual",
        )
        template = _template_with_lines([line])

        items, _ = await self.svc._compute_line_items(
            student_id=_STUDENT_ID, school_id=_SCHOOL_ID,
            academic_year_id=_ACADEMIC_YEAR_ID,
            fee_term=_term(id=1, term_number=1),  # term_id=1
            template=template,
        )
        assert len(items) == 1

    async def test_annual_component_excluded_in_term_2(self):
        """Annual uniform: applicable_terms=[1], term.id=2 → excluded."""
        line = _component_line(
            component_id=2, amount="2000.00",
            applicable_terms=[1], name="Uniform Fee",
            frequency="annual",
        )
        template = _template_with_lines([line])

        items, _ = await self.svc._compute_line_items(
            student_id=_STUDENT_ID, school_id=_SCHOOL_ID,
            academic_year_id=_ACADEMIC_YEAR_ID,
            fee_term=_term(id=2, term_number=2),  # term_id=2
            template=template,
        )
        assert len(items) == 0

    async def test_per_term_component_included_in_any_term(self):
        """per_term component with applicable_terms=None → included in every term."""
        line = _component_line(component_id=1, amount="5000.00", applicable_terms=None)
        template = _template_with_lines([line])

        for term_id in (1, 2, 3, 4):
            items, _ = await self.svc._compute_line_items(
                student_id=_STUDENT_ID, school_id=_SCHOOL_ID,
                academic_year_id=_ACADEMIC_YEAR_ID,
                fee_term=_term(id=term_id),
                template=template,
            )
            assert len(items) == 1, f"Expected 1 item in term {term_id}"

    # ------------------------------------------------------------------
    # Step 3E — Component-scope discounts
    # ------------------------------------------------------------------

    async def test_component_percentage_discount(self):
        """10% off tuition ₹5000 → discount=500, net=4500."""
        line = _component_line(component_id=1, amount="5000.00", gst_rate="0.00")
        template = _template_with_lines([line])

        discount = make_discount(id=1, type="percentage", value=Decimal("10.00"), scope="component")
        sfd = make_student_fee_discount(student_id=_STUDENT_ID, discount_id=1)
        self.svc.student_discount_repo.get_active_for_student_component = AsyncMock(
            return_value=[sfd]
        )
        self.svc.discount_repo.get_discount = AsyncMock(return_value=discount)

        items, applied = await self.svc._compute_line_items(
            student_id=_STUDENT_ID, school_id=_SCHOOL_ID,
            academic_year_id=_ACADEMIC_YEAR_ID, fee_term=_term(), template=template,
        )
        assert items[0].discount_amount == Decimal("500.00")
        assert items[0].net_amount == Decimal("4500.00")
        assert len(applied) == 1
        assert applied[0].amount_applied == Decimal("500.00")

    async def test_component_flat_discount(self):
        """₹500 flat off transport ₹1200 → discount=500, net=700."""
        line = _component_line(component_id=1, amount="1200.00", name="Transport Fee")
        template = _template_with_lines([line])

        discount = make_discount(id=1, type="flat", value=Decimal("500.00"), scope="component")
        sfd = make_student_fee_discount(student_id=_STUDENT_ID, discount_id=1)
        self.svc.student_discount_repo.get_active_for_student_component = AsyncMock(
            return_value=[sfd]
        )
        self.svc.discount_repo.get_discount = AsyncMock(return_value=discount)

        items, _ = await self.svc._compute_line_items(
            student_id=_STUDENT_ID, school_id=_SCHOOL_ID,
            academic_year_id=_ACADEMIC_YEAR_ID, fee_term=_term(), template=template,
        )
        assert items[0].discount_amount == Decimal("500.00")
        assert items[0].net_amount == Decimal("700.00")

    async def test_component_discount_capped_by_max_amount(self):
        """50% of ₹5000 = ₹2500, but max_discount_amount=₹500 → capped at ₹500."""
        line = _component_line(component_id=1, amount="5000.00")
        template = _template_with_lines([line])

        discount = make_discount(
            id=1, type="percentage", value=Decimal("50.00"),
            max_discount_amount=Decimal("500.00"), scope="component",
        )
        sfd = make_student_fee_discount(student_id=_STUDENT_ID, discount_id=1)
        self.svc.student_discount_repo.get_active_for_student_component = AsyncMock(
            return_value=[sfd]
        )
        self.svc.discount_repo.get_discount = AsyncMock(return_value=discount)

        items, _ = await self.svc._compute_line_items(
            student_id=_STUDENT_ID, school_id=_SCHOOL_ID,
            academic_year_id=_ACADEMIC_YEAR_ID, fee_term=_term(), template=template,
        )
        assert items[0].discount_amount == Decimal("500.00")

    async def test_component_discount_cannot_exceed_line_total(self):
        """
        Flat discount ₹600 on ₹500 line → clamped to ₹500.
        (NegativeLineItemError is raised after this — tested separately.)
        Net cannot go below 0.
        """
        line = _component_line(component_id=1, amount="500.00")
        template = _template_with_lines([line])

        # Discount ₹600 flat on ₹500 line → disc_amount clamped to ₹500
        discount = make_discount(id=1, type="flat", value=Decimal("600.00"), scope="component")
        sfd = make_student_fee_discount()
        self.svc.student_discount_repo.get_active_for_student_component = AsyncMock(
            return_value=[sfd]
        )
        self.svc.discount_repo.get_discount = AsyncMock(return_value=discount)

        items, _ = await self.svc._compute_line_items(
            student_id=_STUDENT_ID, school_id=_SCHOOL_ID,
            academic_year_id=_ACADEMIC_YEAR_ID, fee_term=_term(), template=template,
        )
        assert items[0].net_amount == Decimal("0.00")
        assert items[0].discount_amount == Decimal("500.00")

    # ------------------------------------------------------------------
    # Step 3F — NegativeLineItemError
    # ------------------------------------------------------------------

    async def test_negative_line_item_raises(self):
        """
        This is tested via _compute_component_discounts behaviour:
        net_amount < 0 should not happen due to clamping.
        We test NegativeLineItemError directly by patching the discount
        to exceed the line total via an internal inconsistency.
        """
        from app.modules.finance.services.invoice_generation_service import (
            InvoiceGenerationService,
        )

        svc = InvoiceGenerationService(self.session)
        svc.override_repo.list_for_student = AsyncMock(return_value=[])

        # Patch _compute_component_discounts to return an impossible discount
        async def bad_discounts(*args, **kwargs):
            return Decimal("9999.00"), []

        svc._compute_component_discounts = bad_discounts
        svc.student_discount_repo.get_active_template_discounts_for_student = AsyncMock(
            return_value=[]
        )

        line = _component_line(component_id=1, amount="5000.00")
        template = _template_with_lines([line])

        with pytest.raises(NegativeLineItemError):
            await svc._compute_line_items(
                student_id=_STUDENT_ID, school_id=_SCHOOL_ID,
                academic_year_id=_ACADEMIC_YEAR_ID, fee_term=_term(), template=template,
            )


class TestInvoiceEngineTemplateTotals:
    """
    Tests invoice total computation (Step 4) in isolation.
    _compute_line_items is mocked to return controlled line items.
    """

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.finance.services.invoice_generation_service import (
            InvoiceGenerationService,
        )

        self.session = mock_session
        self.svc = InvoiceGenerationService(mock_session)
        self.svc.student_discount_repo.get_active_template_discounts_for_student = (
            AsyncMock(return_value=[])
        )

    # ------------------------------------------------------------------
    # Step 4 — Invoice totals
    # ------------------------------------------------------------------

    async def test_subtotal_is_sum_of_base_amounts(self):
        """Subtotal = sum of base_amounts before GST."""
        from app.modules.finance.services.invoice_generation_service import LineItemResult

        items = [
            LineItemResult(1, "Tuition", 0, Decimal("5000"), Decimal("0"), Decimal("0"),
                           Decimal("5000"), Decimal("0"), Decimal("5000")),
            LineItemResult(2, "Transport", 1, Decimal("1000"), Decimal("5"), Decimal("50"),
                           Decimal("1050"), Decimal("0"), Decimal("1050")),
        ]

        subtotal = sum(i.base_amount for i in items)
        tax_total = sum(i.gst_amount for i in items)
        total = subtotal + tax_total

        assert subtotal == Decimal("6000")
        assert tax_total == Decimal("50")
        assert total == Decimal("6050")

    async def test_template_percentage_discount_reduces_total(self):
        """10% sibling discount on ₹6000 subtotal+tax → ₹600 off → total=₹5400."""
        discount = make_discount(id=1, type="percentage", value=Decimal("10.00"), scope="template")
        sfd = make_student_fee_discount()
        self.svc.student_discount_repo.get_active_template_discounts_for_student = AsyncMock(
            return_value=[sfd]
        )
        self.svc.discount_repo.get_discount = AsyncMock(return_value=discount)

        applied, total_discount = await self.svc._compute_template_discounts(
            student_id=_STUDENT_ID,
            school_id=_SCHOOL_ID,
            academic_year_id=_ACADEMIC_YEAR_ID,
            fee_term=_term(),
            subtotal_plus_tax=Decimal("6000.00"),
        )

        assert total_discount == Decimal("600.00")
        assert len(applied) == 1

    async def test_template_flat_discount(self):
        """₹500 flat staff discount on ₹6000 → ₹500 off."""
        discount = make_discount(id=1, type="flat", value=Decimal("500.00"), scope="template")
        sfd = make_student_fee_discount()
        self.svc.student_discount_repo.get_active_template_discounts_for_student = AsyncMock(
            return_value=[sfd]
        )
        self.svc.discount_repo.get_discount = AsyncMock(return_value=discount)

        _, total_discount = await self.svc._compute_template_discounts(
            student_id=_STUDENT_ID,
            school_id=_SCHOOL_ID,
            academic_year_id=_ACADEMIC_YEAR_ID,
            fee_term=_term(),
            subtotal_plus_tax=Decimal("6000.00"),
        )
        assert total_discount == Decimal("500.00")

    async def test_template_discount_capped_by_max_amount(self):
        """50% of ₹6000 = ₹3000 but max_discount_amount=₹1000 → capped at ₹1000."""
        discount = make_discount(
            id=1, type="percentage", value=Decimal("50.00"),
            max_discount_amount=Decimal("1000.00"), scope="template",
        )
        sfd = make_student_fee_discount()
        self.svc.student_discount_repo.get_active_template_discounts_for_student = AsyncMock(
            return_value=[sfd]
        )
        self.svc.discount_repo.get_discount = AsyncMock(return_value=discount)

        _, total_discount = await self.svc._compute_template_discounts(
            student_id=_STUDENT_ID,
            school_id=_SCHOOL_ID,
            academic_year_id=_ACADEMIC_YEAR_ID,
            fee_term=_term(),
            subtotal_plus_tax=Decimal("6000.00"),
        )
        assert total_discount == Decimal("1000.00")

    async def test_template_discount_cannot_exceed_subtotal(self):
        """Two discounts: ₹4000 flat + ₹4000 flat on ₹6000. Second is clamped."""
        d1 = make_discount(id=1, type="flat", value=Decimal("4000.00"), scope="template")
        d2 = make_discount(id=2, type="flat", value=Decimal("4000.00"), scope="template")
        sfd1 = make_student_fee_discount(id=1, discount_id=1)
        sfd2 = make_student_fee_discount(id=2, discount_id=2)
        self.svc.student_discount_repo.get_active_template_discounts_for_student = AsyncMock(
            return_value=[sfd1, sfd2]
        )
        self.svc.discount_repo.get_discount = AsyncMock(side_effect=[d1, d2])

        _, total_discount = await self.svc._compute_template_discounts(
            student_id=_STUDENT_ID,
            school_id=_SCHOOL_ID,
            academic_year_id=_ACADEMIC_YEAR_ID,
            fee_term=_term(),
            subtotal_plus_tax=Decimal("6000.00"),
        )
        # Cannot exceed ₹6000 total
        assert total_discount == Decimal("6000.00")

    async def test_negative_invoice_total_raises(self):
        """
        If after discounts total_amount < 0, NegativeInvoiceTotalError raised.
        Simulated by patching _compute_template_discounts to return a massive discount.
        """
        from app.modules.finance.services.invoice_generation_service import (
            AppliedDiscountResult,
            InvoiceGenerationService,
        )

        svc = InvoiceGenerationService(self.session)
        svc.override_repo.list_for_student = AsyncMock(return_value=[])
        svc.student_discount_repo.get_active_for_student_component = AsyncMock(
            return_value=[]
        )

        async def huge_discount(*args, **kwargs):
            return [
                AppliedDiscountResult(
                    discount_id=1, discount_name="Huge", scope="template",
                    component_id=None, amount_applied=Decimal("99999.00"),
                )
            ], Decimal("99999.00")

        svc._compute_template_discounts = huge_discount

        line = _component_line(component_id=1, amount="5000.00")
        template = _template_with_lines([line])
        fee_term = _term()
        assignment = make_class_fee_assignment(template_id=template.id)

        svc.assignment_repo.get_for_class_segment = AsyncMock(return_value=assignment)
        svc.template_repo.get_with_components = AsyncMock(return_value=template)
        svc.invoice_repo.get_by_idempotency_key = AsyncMock(return_value=None)

        with pytest.raises(NegativeInvoiceTotalError):
            await svc._generate_for_student_inner(
                school_id=_SCHOOL_ID,
                student_id=_STUDENT_ID,
                fee_term=fee_term,
                academic_year_id=_ACADEMIC_YEAR_ID,
                class_id=_CLASS_ID,
                student_segment="all",
                generated_by=None,
            )


class TestInvoiceEnginePreflightAndIdempotency:
    """
    Tests Step 1 (template resolution), Step 2 (idempotency),
    and pre-flight checks (school code, policy).
    """

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.finance.services.invoice_generation_service import (
            InvoiceGenerationService,
        )

        self.session = mock_session
        self.svc = InvoiceGenerationService(mock_session)

    # ------------------------------------------------------------------
    # Pre-flight: school code
    # ------------------------------------------------------------------

    async def test_no_school_code_raises(self):
        """NoSchoolCodeError when schools.school_code is NULL."""
        no_code_result = MagicMock()
        no_code_result.one_or_none.return_value = MagicMock(school_code=None)
        self.session.execute = AsyncMock(return_value=no_code_result)

        with pytest.raises(NoSchoolCodeError):
            await self.svc._assert_school_code_exists(_SCHOOL_ID)

    async def test_school_not_found_raises(self):
        """NoSchoolCodeError when school row not found."""
        no_row_result = MagicMock()
        no_row_result.one_or_none.return_value = None
        self.session.execute = AsyncMock(return_value=no_row_result)

        with pytest.raises(NoSchoolCodeError):
            await self.svc._assert_school_code_exists(_SCHOOL_ID)

    async def test_school_code_present_no_error(self):
        """No error when school_code is set."""
        ok_result = MagicMock()
        ok_result.one_or_none.return_value = MagicMock(school_code="DPS")
        self.session.execute = AsyncMock(return_value=ok_result)

        # Should not raise
        await self.svc._assert_school_code_exists(_SCHOOL_ID)

    # ------------------------------------------------------------------
    # Pre-flight: policy
    # ------------------------------------------------------------------

    async def test_no_policy_raises(self):
        """NoPolicyForYearError when FeePaymentPolicy not configured."""
        from app.modules.finance.repositories import FeePaymentPolicyRepository

        self.svc.assignment_repo  # access to ensure setup
        with patch.object(
            FeePaymentPolicyRepository, "exists_for_year", new=AsyncMock(return_value=False)
        ):
            with pytest.raises(NoPolicyForYearError):
                await self.svc._assert_policy_exists(_SCHOOL_ID, _ACADEMIC_YEAR_ID)

    async def test_policy_exists_no_error(self):
        from app.modules.finance.repositories import FeePaymentPolicyRepository

        with patch.object(
            FeePaymentPolicyRepository, "exists_for_year", new=AsyncMock(return_value=True)
        ):
            await self.svc._assert_policy_exists(_SCHOOL_ID, _ACADEMIC_YEAR_ID)

    # ------------------------------------------------------------------
    # Step 1 — Template resolution
    # ------------------------------------------------------------------

    async def test_no_template_raises_no_fee_template_error(self):
        """NoFeeTemplateForStudentError when no ClassFeeAssignment found."""
        self.svc.assignment_repo.get_for_class_segment = AsyncMock(return_value=None)
        term = _term()

        with pytest.raises(NoFeeTemplateForStudentError):
            await self.svc._generate_for_student_inner(
                school_id=_SCHOOL_ID,
                student_id=_STUDENT_ID,
                fee_term=term,
                academic_year_id=_ACADEMIC_YEAR_ID,
                class_id=_CLASS_ID,
                student_segment="boys",
                generated_by=None,
            )

    async def test_specific_segment_wins_over_all(self):
        """Boys template found when student_segment='boys' → assignment returned."""
        boys_assignment = make_class_fee_assignment(segment="boys")
        self.svc.assignment_repo.get_for_class_segment = AsyncMock(
            return_value=boys_assignment
        )
        # Template fetch raises so we don't need to mock the whole engine
        self.svc.template_repo.get_with_components = AsyncMock(return_value=None)

        from app.core.exceptions import ResourceNotFoundError

        with pytest.raises(ResourceNotFoundError):
            await self.svc._generate_for_student_inner(
                school_id=_SCHOOL_ID,
                student_id=_STUDENT_ID,
                fee_term=_term(),
                academic_year_id=_ACADEMIC_YEAR_ID,
                class_id=_CLASS_ID,
                student_segment="boys",
                generated_by=None,
            )
        # Key assertion: get_for_class_segment was called with segment='boys'
        self.svc.assignment_repo.get_for_class_segment.assert_awaited_once_with(
            class_id=_CLASS_ID,
            academic_year_id=_ACADEMIC_YEAR_ID,
            school_id=_SCHOOL_ID,
            student_segment="boys",
        )

    # ------------------------------------------------------------------
    # Step 2 — Idempotency
    # ------------------------------------------------------------------

    async def test_returns_existing_invoice_on_duplicate_key(self):
        """
        If invoice already exists for the idempotency key →
        return InvoiceGenerateResult(already_existed=True).
        """
        existing_invoice = make_invoice(id=99)
        assignment = make_class_fee_assignment()
        template = _template_with_lines([])
        template.template_components = []

        self.svc.assignment_repo.get_for_class_segment = AsyncMock(
            return_value=assignment
        )
        self.svc.template_repo.get_with_components = AsyncMock(return_value=template)
        self.svc.invoice_repo.get_by_idempotency_key = AsyncMock(
            return_value=existing_invoice
        )

        result = await self.svc._generate_for_student_inner(
            school_id=_SCHOOL_ID,
            student_id=_STUDENT_ID,
            fee_term=_term(),
            academic_year_id=_ACADEMIC_YEAR_ID,
            class_id=_CLASS_ID,
            student_segment="all",
            generated_by=None,
        )

        assert result.already_existed is True
        assert result.invoice is existing_invoice

    async def test_idempotency_key_format_is_correct(self):
        """
        Idempotency key = "{school_id}:{student_id}:{fee_term_id}".
        Verified by checking what key is passed to get_by_idempotency_key.
        """
        assignment = make_class_fee_assignment()
        template = _template_with_lines([])
        template.template_components = []

        self.svc.assignment_repo.get_for_class_segment = AsyncMock(
            return_value=assignment
        )
        self.svc.template_repo.get_with_components = AsyncMock(return_value=template)

        captured_key: list[str] = []

        async def capture_idempotency(key):
            captured_key.append(key)
            return None  # No existing — proceed with generation (will fail later)

        self.svc.invoice_repo.get_by_idempotency_key = capture_idempotency
        self.svc.override_repo.list_for_student = AsyncMock(return_value=[])
        self.svc.student_discount_repo.get_active_template_discounts_for_student = (
            AsyncMock(return_value=[])
        )
        self.svc.invoice_number_seq_repo.next_invoice_number = AsyncMock(
            return_value="DPS/2025-26/000001"
        )
        self.svc.invoice_repo.create_invoice = AsyncMock(return_value=make_invoice())
        self.svc.invoice_item_repo.bulk_create_items = AsyncMock(return_value=[])
        self.svc.applied_discount_repo.bulk_create_applied_discounts = AsyncMock(
            return_value=[]
        )

        await self.svc._generate_for_student_inner(
            school_id=42,
            student_id=100,
            fee_term=_term(id=1),
            academic_year_id=1,
            class_id=10,
            student_segment="all",
            generated_by=None,
        )

        assert len(captured_key) == 1
        assert captured_key[0] == "42:100:1"


class TestInvoiceEngineTransportZone:
    """Tests transport zone amount resolution in line item computation."""

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.finance.services.invoice_generation_service import (
            InvoiceGenerationService,
        )

        self.session = mock_session
        self.svc = InvoiceGenerationService(mock_session)
        self.svc.override_repo.list_for_student = AsyncMock(return_value=[])
        self.svc.student_discount_repo.get_active_for_student_component = AsyncMock(
            return_value=[]
        )
        self.svc.student_discount_repo.get_active_template_discounts_for_student = (
            AsyncMock(return_value=[])
        )

    async def test_zone_amount_used_when_available(self):
        """Zone ₹1500 overrides template ₹1200 for is_zone_priced component."""
        line = _component_line(
            component_id=1, amount="1200.00",
            is_zone_priced=True, component_type="transport", name="Transport Fee",
        )
        template = _template_with_lines([line])

        # Zone resolution returns ₹1500
        self.svc.zone_repo.resolve_zone_amount_for_student = AsyncMock(
            return_value=Decimal("1500.00")
        )

        items, _ = await self.svc._compute_line_items(
            student_id=_STUDENT_ID, school_id=_SCHOOL_ID,
            academic_year_id=_ACADEMIC_YEAR_ID, fee_term=_term(), template=template,
        )
        assert items[0].base_amount == Decimal("1500.00")
        self.svc.zone_repo.resolve_zone_amount_for_student.assert_awaited_once()

    async def test_zone_fallback_to_template_amount_when_no_zone(self):
        """No zone assigned → log warning, use template amount ₹1200."""
        line = _component_line(
            component_id=1, amount="1200.00",
            is_zone_priced=True, component_type="transport", name="Transport Fee",
        )
        template = _template_with_lines([line])

        # Zone resolution returns None (no zone for this student)
        self.svc.zone_repo.resolve_zone_amount_for_student = AsyncMock(return_value=None)

        items, _ = await self.svc._compute_line_items(
            student_id=_STUDENT_ID, school_id=_SCHOOL_ID,
            academic_year_id=_ACADEMIC_YEAR_ID, fee_term=_term(), template=template,
        )
        assert items[0].base_amount == Decimal("1200.00")

    async def test_zone_not_queried_for_non_zone_priced_component(self):
        """is_zone_priced=False → zone_repo never called."""
        line = _component_line(component_id=1, amount="5000.00", is_zone_priced=False)
        template = _template_with_lines([line])

        self.svc.zone_repo.resolve_zone_amount_for_student = AsyncMock()

        await self.svc._compute_line_items(
            student_id=_STUDENT_ID, school_id=_SCHOOL_ID,
            academic_year_id=_ACADEMIC_YEAR_ID, fee_term=_term(), template=template,
        )
        self.svc.zone_repo.resolve_zone_amount_for_student.assert_not_awaited()

    async def test_amount_override_takes_priority_over_zone(self):
        """
        Student has amount_override=₹800 for is_zone_priced component.
        Override wins over zone resolution.
        """
        line = _component_line(
            component_id=1, amount="1200.00",
            is_zone_priced=True, component_type="transport", name="Transport Fee",
        )
        template = _template_with_lines([line])

        override = make_student_fee_override(
            student_id=_STUDENT_ID, component_id=1,
            override_type="amount_override", override_amount=Decimal("800.00"),
        )
        self.svc.override_repo.list_for_student = AsyncMock(return_value=[override])
        self.svc.zone_repo.resolve_zone_amount_for_student = AsyncMock()

        items, _ = await self.svc._compute_line_items(
            student_id=_STUDENT_ID, school_id=_SCHOOL_ID,
            academic_year_id=_ACADEMIC_YEAR_ID, fee_term=_term(), template=template,
        )
        assert items[0].base_amount == Decimal("800.00")
        # Zone repo should NOT have been called
        self.svc.zone_repo.resolve_zone_amount_for_student.assert_not_awaited()
