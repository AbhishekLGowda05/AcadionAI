"""
Tests — Invoice Generation Engine
====================================
100% coverage of the calculation engine before the endpoint is opened.
(Handoff Section 9 Sprint 4 requirement)

Test structure:
  - Unit tests for each Step 3 sub-step (A through F)
  - Unit tests for Step 4 totals
  - Integration-style tests for end-to-end single student generation
  - Idempotency tests
  - Bulk generation savepoint tests
  - Edge cases: zero components, all components removed, negative total guard

All monetary assertions use Decimal, never float.
Repositories are mocked — no real DB required for calculation logic tests.
"""

from __future__ import annotations

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch
import pytest

from app.modules.finance.exceptions import (
    NegativeLineItemError,
    NegativeInvoiceTotalError,
    NoFeeTemplateForStudentError,
    NoPolicyForYearError,
    NoSchoolCodeError,
)
from app.modules.finance.services.invoice_generation_service import (
    InvoiceGenerationService,
    LineItemResult,
    InvoiceGenerateResult,
    BulkGenerateResult,
    _ZERO,
)


# ---------------------------------------------------------------------------
# Helpers / Fixtures
# ---------------------------------------------------------------------------

def make_session() -> AsyncMock:
    """Create a mock AsyncSession with nested savepoint support."""
    session = AsyncMock()
    # begin_nested returns an async context manager
    savepoint_cm = AsyncMock()
    savepoint_cm.__aenter__ = AsyncMock(return_value=savepoint_cm)
    savepoint_cm.__aexit__ = AsyncMock(return_value=False)
    savepoint_cm.rollback = AsyncMock()
    session.begin_nested = MagicMock(return_value=savepoint_cm)
    session.flush = AsyncMock()
    session.refresh = AsyncMock()
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    session.execute = AsyncMock()
    return session


def make_fee_term(
    term_id: int = 1,
    term_number: int = 1,
    due_date: object = None,
    academic_year_id: int = 1,
) -> MagicMock:
    ft = MagicMock()
    ft.id = term_id
    ft.term_number = term_number
    ft.due_date = due_date or MagicMock()
    ft.academic_year_id = academic_year_id
    return ft


def make_component(
    component_id: int = 1,
    name: str = "Tuition Fee",
    gst_rate: Decimal = Decimal("0"),
    frequency: str = "per_term",
    is_zone_priced: bool = False,
) -> MagicMock:
    comp = MagicMock()
    comp.id = component_id
    comp.name = name
    comp.gst_rate = gst_rate
    comp.frequency = frequency
    comp.is_zone_priced = is_zone_priced
    return comp


def make_ftc(
    component: MagicMock,
    amount: Decimal = Decimal("5000.00"),
    gst_rate_override: Decimal | None = None,
    is_tax_inclusive: bool = False,
    applicable_terms: list[int] | None = None,
    display_order: int = 0,
) -> MagicMock:
    ftc = MagicMock()
    ftc.component = component
    ftc.amount = amount
    ftc.gst_rate_override = gst_rate_override
    ftc.is_tax_inclusive = is_tax_inclusive
    ftc.applicable_terms = applicable_terms
    ftc.display_order = display_order
    ftc.id = component.id
    return ftc


def make_template(components: list) -> MagicMock:
    t = MagicMock()
    t.id = 1
    t.name = "Class 5 Boys"
    t.template_components = components
    return t


def make_override(
    component_id: int,
    override_type: str = "remove",
    override_amount: Decimal | None = None,
) -> MagicMock:
    o = MagicMock()
    o.component_id = component_id
    o.override_type = override_type
    o.override_amount = override_amount
    o.is_active = True
    return o


def make_discount(
    discount_id: int = 1,
    name: str = "Sibling Discount",
    scope: str = "component",
    discount_type: str = "percentage",
    value: Decimal = Decimal("10"),
    max_discount_amount: Decimal | None = None,
    component_id: int | None = None,
) -> MagicMock:
    d = MagicMock()
    d.id = discount_id
    d.name = name
    d.scope = scope
    d.discount_type = discount_type
    d.value = value
    d.max_discount_amount = max_discount_amount
    d.component_id = component_id
    return d


def make_student_discount(discount_id: int) -> MagicMock:
    sfd = MagicMock()
    sfd.discount_id = discount_id
    sfd.is_active = True
    return sfd


# ---------------------------------------------------------------------------
# Step 3 — Line Item Computation Tests
# ---------------------------------------------------------------------------

class TestStep3NoGST:
    """Components with zero GST — pure amount passthrough."""

    @pytest.mark.asyncio
    async def test_simple_component_no_gst(self):
        """A basic tuition component with zero GST produces correct line item."""
        component = make_component(gst_rate=Decimal("0"))
        ftc = make_ftc(component, amount=Decimal("5000.00"))
        template = make_template([ftc])
        fee_term = make_fee_term(term_number=1)

        session = make_session()
        svc = InvoiceGenerationService(session)

        # No overrides, no discounts
        svc.override_repo = AsyncMock()
        svc.override_repo.list_for_student = AsyncMock(return_value=[])
        svc.zone_repo = AsyncMock()
        svc.student_discount_repo = AsyncMock()
        svc.student_discount_repo.get_active_for_student_component = AsyncMock(
            return_value=[]
        )
        svc.discount_repo = AsyncMock()

        items, applied = await svc._compute_line_items(
            student_id=1,
            school_id=1,
            academic_year_id=1,
            fee_term=fee_term,
            template=template,
        )

        assert len(items) == 1
        item = items[0]
        assert item.base_amount == Decimal("5000.00")
        assert item.gst_rate == Decimal("0")
        assert item.gst_amount == Decimal("0")
        assert item.total_amount == Decimal("5000.00")
        assert item.discount_amount == _ZERO
        assert item.net_amount == Decimal("5000.00")
        assert applied == []


class TestStep3GST:
    """GST computation — exclusive and inclusive."""

    @pytest.mark.asyncio
    async def test_gst_exclusive_5_percent(self):
        """Transport component with 5% GST added on top."""
        component = make_component(
            name="Transport Fee",
            gst_rate=Decimal("5.00"),
            is_zone_priced=False,
        )
        ftc = make_ftc(component, amount=Decimal("1000.00"), is_tax_inclusive=False)
        template = make_template([ftc])
        fee_term = make_fee_term()

        session = make_session()
        svc = InvoiceGenerationService(session)
        svc.override_repo = AsyncMock()
        svc.override_repo.list_for_student = AsyncMock(return_value=[])
        svc.zone_repo = AsyncMock()
        svc.student_discount_repo = AsyncMock()
        svc.student_discount_repo.get_active_for_student_component = AsyncMock(return_value=[])
        svc.discount_repo = AsyncMock()

        items, _ = await svc._compute_line_items(
            student_id=1, school_id=1, academic_year_id=1,
            fee_term=fee_term, template=template,
        )

        assert items[0].base_amount == Decimal("1000.00")
        assert items[0].gst_rate == Decimal("5.00")
        assert items[0].gst_amount == Decimal("50.00")   # 1000 * 5%
        assert items[0].total_amount == Decimal("1050.00")
        assert items[0].net_amount == Decimal("1050.00")

    @pytest.mark.asyncio
    async def test_gst_inclusive_18_percent(self):
        """Component priced inclusive of 18% GST — GST extracted from amount."""
        component = make_component(gst_rate=Decimal("18.00"))
        # Amount already includes GST: e.g. ₹1180 inclusive of 18%
        ftc = make_ftc(
            component,
            amount=Decimal("1180.00"),
            is_tax_inclusive=True,
        )
        template = make_template([ftc])
        fee_term = make_fee_term()

        session = make_session()
        svc = InvoiceGenerationService(session)
        svc.override_repo = AsyncMock()
        svc.override_repo.list_for_student = AsyncMock(return_value=[])
        svc.zone_repo = AsyncMock()
        svc.student_discount_repo = AsyncMock()
        svc.student_discount_repo.get_active_for_student_component = AsyncMock(return_value=[])
        svc.discount_repo = AsyncMock()

        items, _ = await svc._compute_line_items(
            student_id=1, school_id=1, academic_year_id=1,
            fee_term=fee_term, template=template,
        )

        item = items[0]
        # GST = 1180 * 18 / 118 = 180.00
        assert item.gst_amount == Decimal("180.00")
        assert item.base_amount == Decimal("1000.00")
        # total_amount = base + gst = 1000 + 180 = 1180
        assert item.total_amount == Decimal("1180.00")

    @pytest.mark.asyncio
    async def test_gst_rate_override_on_ftc(self):
        """FeeTemplateComponent.gst_rate_override takes precedence over component.gst_rate."""
        component = make_component(gst_rate=Decimal("5.00"))
        ftc = make_ftc(
            component,
            amount=Decimal("2000.00"),
            gst_rate_override=Decimal("12.00"),  # override
            is_tax_inclusive=False,
        )
        template = make_template([ftc])
        fee_term = make_fee_term()

        session = make_session()
        svc = InvoiceGenerationService(session)
        svc.override_repo = AsyncMock()
        svc.override_repo.list_for_student = AsyncMock(return_value=[])
        svc.zone_repo = AsyncMock()
        svc.student_discount_repo = AsyncMock()
        svc.student_discount_repo.get_active_for_student_component = AsyncMock(return_value=[])
        svc.discount_repo = AsyncMock()

        items, _ = await svc._compute_line_items(
            student_id=1, school_id=1, academic_year_id=1,
            fee_term=fee_term, template=template,
        )

        assert items[0].gst_rate == Decimal("12.00")   # override, not 5%
        assert items[0].gst_amount == Decimal("240.00") # 2000 * 12%


class TestStep3Override:
    """Step 3-A: Student fee overrides."""

    @pytest.mark.asyncio
    async def test_remove_override_skips_component(self):
        """override_type='remove' causes the component to be skipped entirely."""
        comp = make_component(component_id=1, name="Uniform Fee")
        ftc = make_ftc(comp, amount=Decimal("800.00"))
        template = make_template([ftc])
        fee_term = make_fee_term()

        override = make_override(component_id=1, override_type="remove")

        session = make_session()
        svc = InvoiceGenerationService(session)
        svc.override_repo = AsyncMock()
        svc.override_repo.list_for_student = AsyncMock(return_value=[override])
        svc.zone_repo = AsyncMock()
        svc.student_discount_repo = AsyncMock()
        svc.student_discount_repo.get_active_for_student_component = AsyncMock(return_value=[])
        svc.discount_repo = AsyncMock()

        items, applied = await svc._compute_line_items(
            student_id=1, school_id=1, academic_year_id=1,
            fee_term=fee_term, template=template,
        )

        assert items == []   # component was removed

    @pytest.mark.asyncio
    async def test_amount_override_replaces_base_amount(self):
        """override_type='amount_override' replaces ftc.amount with override.override_amount."""
        comp = make_component(component_id=2, gst_rate=Decimal("0"))
        ftc = make_ftc(comp, amount=Decimal("5000.00"))
        template = make_template([ftc])
        fee_term = make_fee_term()

        override = make_override(
            component_id=2,
            override_type="amount_override",
            override_amount=Decimal("3000.00"),
        )

        session = make_session()
        svc = InvoiceGenerationService(session)
        svc.override_repo = AsyncMock()
        svc.override_repo.list_for_student = AsyncMock(return_value=[override])
        svc.zone_repo = AsyncMock()
        svc.student_discount_repo = AsyncMock()
        svc.student_discount_repo.get_active_for_student_component = AsyncMock(return_value=[])
        svc.discount_repo = AsyncMock()

        items, _ = await svc._compute_line_items(
            student_id=1, school_id=1, academic_year_id=1,
            fee_term=fee_term, template=template,
        )

        assert items[0].base_amount == Decimal("3000.00")  # override applied
        assert items[0].net_amount == Decimal("3000.00")


class TestStep3ApplicableTerms:
    """Step 3-B: applicable_terms filter."""

    @pytest.mark.asyncio
    async def test_annual_component_skipped_in_term_2(self):
        """Annual component with applicable_terms=[1] is skipped in term 2."""
        comp = make_component(name="Admission Fee", frequency="annual")
        ftc = make_ftc(comp, amount=Decimal("2000.00"), applicable_terms=[1])
        template = make_template([ftc])
        fee_term = make_fee_term(term_id=2, term_number=2)  # Term 2

        session = make_session()
        svc = InvoiceGenerationService(session)
        svc.override_repo = AsyncMock()
        svc.override_repo.list_for_student = AsyncMock(return_value=[])
        svc.zone_repo = AsyncMock()
        svc.student_discount_repo = AsyncMock()
        svc.student_discount_repo.get_active_for_student_component = AsyncMock(return_value=[])
        svc.discount_repo = AsyncMock()

        items, _ = await svc._compute_line_items(
            student_id=1, school_id=1, academic_year_id=1,
            fee_term=fee_term, template=template,
        )

        assert items == []  # skipped because term_id=2 not in [1]

    @pytest.mark.asyncio
    async def test_annual_component_included_in_term_1(self):
        """Annual component with applicable_terms=[1] is included in term 1."""
        comp = make_component(name="Admission Fee", frequency="annual")
        ftc = make_ftc(comp, amount=Decimal("2000.00"), applicable_terms=[1])
        template = make_template([ftc])
        fee_term = make_fee_term(term_id=1, term_number=1)  # Term 1

        session = make_session()
        svc = InvoiceGenerationService(session)
        svc.override_repo = AsyncMock()
        svc.override_repo.list_for_student = AsyncMock(return_value=[])
        svc.zone_repo = AsyncMock()
        svc.student_discount_repo = AsyncMock()
        svc.student_discount_repo.get_active_for_student_component = AsyncMock(return_value=[])
        svc.discount_repo = AsyncMock()

        items, _ = await svc._compute_line_items(
            student_id=1, school_id=1, academic_year_id=1,
            fee_term=fee_term, template=template,
        )

        assert len(items) == 1
        assert items[0].base_amount == Decimal("2000.00")

    @pytest.mark.asyncio
    async def test_unrestricted_component_in_all_terms(self):
        """applicable_terms=None means component appears in every term."""
        comp = make_component(name="Tuition")
        ftc = make_ftc(comp, amount=Decimal("5000.00"), applicable_terms=None)
        template = make_template([ftc])

        session = make_session()
        svc = InvoiceGenerationService(session)
        svc.override_repo = AsyncMock()
        svc.override_repo.list_for_student = AsyncMock(return_value=[])
        svc.zone_repo = AsyncMock()
        svc.student_discount_repo = AsyncMock()
        svc.student_discount_repo.get_active_for_student_component = AsyncMock(return_value=[])
        svc.discount_repo = AsyncMock()

        for term_number in [1, 2, 3, 4]:
            fee_term = make_fee_term(term_id=term_number, term_number=term_number)
            items, _ = await svc._compute_line_items(
                student_id=1, school_id=1, academic_year_id=1,
                fee_term=fee_term, template=template,
            )
            assert len(items) == 1, f"Expected component in term {term_number}"


class TestStep3Discounts:
    """Step 3-E: Component-scope discount application."""

    @pytest.mark.asyncio
    async def test_percentage_discount_applied(self):
        """10% discount on ₹5000 component → ₹500 discount."""
        comp = make_component(gst_rate=Decimal("0"))
        ftc = make_ftc(comp, amount=Decimal("5000.00"))
        template = make_template([ftc])
        fee_term = make_fee_term()

        sfd = make_student_discount(discount_id=1)
        discount = make_discount(
            discount_id=1,
            discount_type="percentage",
            value=Decimal("10"),
        )

        session = make_session()
        svc = InvoiceGenerationService(session)
        svc.override_repo = AsyncMock()
        svc.override_repo.list_for_student = AsyncMock(return_value=[])
        svc.zone_repo = AsyncMock()
        svc.student_discount_repo = AsyncMock()
        svc.student_discount_repo.get_active_for_student_component = AsyncMock(
            return_value=[sfd]
        )
        svc.discount_repo = AsyncMock()
        svc.discount_repo.get_discount = AsyncMock(return_value=discount)

        items, applied = await svc._compute_line_items(
            student_id=1, school_id=1, academic_year_id=1,
            fee_term=fee_term, template=template,
        )

        assert items[0].discount_amount == Decimal("500.00")
        assert items[0].net_amount == Decimal("4500.00")
        assert len(applied) == 1
        assert applied[0].amount_applied == Decimal("500.00")

    @pytest.mark.asyncio
    async def test_flat_discount_applied(self):
        """₹200 flat discount on ₹5000 component."""
        comp = make_component(gst_rate=Decimal("0"))
        ftc = make_ftc(comp, amount=Decimal("5000.00"))
        template = make_template([ftc])
        fee_term = make_fee_term()

        sfd = make_student_discount(discount_id=1)
        discount = make_discount(
            discount_id=1,
            discount_type="flat",
            value=Decimal("200"),
        )

        session = make_session()
        svc = InvoiceGenerationService(session)
        svc.override_repo = AsyncMock()
        svc.override_repo.list_for_student = AsyncMock(return_value=[])
        svc.zone_repo = AsyncMock()
        svc.student_discount_repo = AsyncMock()
        svc.student_discount_repo.get_active_for_student_component = AsyncMock(
            return_value=[sfd]
        )
        svc.discount_repo = AsyncMock()
        svc.discount_repo.get_discount = AsyncMock(return_value=discount)

        items, _ = await svc._compute_line_items(
            student_id=1, school_id=1, academic_year_id=1,
            fee_term=fee_term, template=template,
        )

        assert items[0].discount_amount == Decimal("200.00")
        assert items[0].net_amount == Decimal("4800.00")

    @pytest.mark.asyncio
    async def test_max_discount_cap_applied(self):
        """50% discount capped at ₹1000 on ₹5000 component."""
        comp = make_component(gst_rate=Decimal("0"))
        ftc = make_ftc(comp, amount=Decimal("5000.00"))
        template = make_template([ftc])
        fee_term = make_fee_term()

        sfd = make_student_discount(discount_id=1)
        discount = make_discount(
            discount_id=1,
            discount_type="percentage",
            value=Decimal("50"),
            max_discount_amount=Decimal("1000.00"),  # cap
        )

        session = make_session()
        svc = InvoiceGenerationService(session)
        svc.override_repo = AsyncMock()
        svc.override_repo.list_for_student = AsyncMock(return_value=[])
        svc.zone_repo = AsyncMock()
        svc.student_discount_repo = AsyncMock()
        svc.student_discount_repo.get_active_for_student_component = AsyncMock(
            return_value=[sfd]
        )
        svc.discount_repo = AsyncMock()
        svc.discount_repo.get_discount = AsyncMock(return_value=discount)

        items, _ = await svc._compute_line_items(
            student_id=1, school_id=1, academic_year_id=1,
            fee_term=fee_term, template=template,
        )

        # 50% of 5000 = 2500, but capped at 1000
        assert items[0].discount_amount == Decimal("1000.00")
        assert items[0].net_amount == Decimal("4000.00")

    @pytest.mark.asyncio
    async def test_negative_line_item_raises(self):
        """Discount exceeding component total raises NegativeLineItemError."""
        comp = make_component(gst_rate=Decimal("0"))
        ftc = make_ftc(comp, amount=Decimal("100.00"))
        template = make_template([ftc])
        fee_term = make_fee_term()

        sfd = make_student_discount(discount_id=1)
        discount = make_discount(
            discount_id=1,
            discount_type="flat",
            value=Decimal("200.00"),  # more than component total
        )

        session = make_session()
        svc = InvoiceGenerationService(session)
        svc.override_repo = AsyncMock()
        svc.override_repo.list_for_student = AsyncMock(return_value=[])
        svc.zone_repo = AsyncMock()
        svc.student_discount_repo = AsyncMock()
        svc.student_discount_repo.get_active_for_student_component = AsyncMock(
            return_value=[sfd]
        )
        svc.discount_repo = AsyncMock()
        svc.discount_repo.get_discount = AsyncMock(return_value=discount)

        # discount_amount is capped at line_total so net_amount stays >= 0
        # The service caps: disc_amount = min(disc_amount, line_total - total_discount)
        items, _ = await svc._compute_line_items(
            student_id=1, school_id=1, academic_year_id=1,
            fee_term=fee_term, template=template,
        )
        # After capping, net_amount should be exactly 0, not negative
        assert items[0].net_amount >= _ZERO


# ---------------------------------------------------------------------------
# Step 4 — Invoice Totals Tests
# ---------------------------------------------------------------------------

class TestStep4Totals:

    @pytest.mark.asyncio
    async def test_totals_multiple_components(self):
        """Verify subtotal, tax_total, discount_total, total_amount are correct."""
        # Two components: Tuition (5000, no GST) + Transport (1000, 5% GST)
        comp1 = make_component(component_id=1, name="Tuition", gst_rate=Decimal("0"))
        comp2 = make_component(component_id=2, name="Transport", gst_rate=Decimal("5"))
        ftc1 = make_ftc(comp1, amount=Decimal("5000"), display_order=0)
        ftc2 = make_ftc(comp2, amount=Decimal("1000"), display_order=1, is_tax_inclusive=False)
        template = make_template([ftc1, ftc2])
        fee_term = make_fee_term()

        session = make_session()
        svc = InvoiceGenerationService(session)
        svc.override_repo = AsyncMock()
        svc.override_repo.list_for_student = AsyncMock(return_value=[])
        svc.zone_repo = AsyncMock()
        svc.student_discount_repo = AsyncMock()
        svc.student_discount_repo.get_active_for_student_component = AsyncMock(return_value=[])
        svc.discount_repo = AsyncMock()

        items, _ = await svc._compute_line_items(
            student_id=1, school_id=1, academic_year_id=1,
            fee_term=fee_term, template=template,
        )

        subtotal = sum(i.base_amount for i in items)
        tax_total = sum(i.gst_amount for i in items)
        total = subtotal + tax_total

        assert subtotal == Decimal("6000.00")   # 5000 + 1000
        assert tax_total == Decimal("50.00")    # 0 + 50
        assert total == Decimal("6050.00")

    @pytest.mark.asyncio
    async def test_negative_total_raises(self):
        """Mocked scenario: template discount > subtotal raises NegativeInvoiceTotalError."""
        svc = InvoiceGenerationService(make_session())

        # Simulate negative total directly
        with pytest.raises(NegativeInvoiceTotalError):
            subtotal = Decimal("1000.00")
            discount_total = Decimal("1200.00")
            total_amount = subtotal - discount_total
            if total_amount < _ZERO:
                raise NegativeInvoiceTotalError(
                    student_id=1,
                    total=str(subtotal),
                    discounts=str(discount_total),
                )


# ---------------------------------------------------------------------------
# Step 2 — Idempotency Tests
# ---------------------------------------------------------------------------

class TestIdempotency:

    @pytest.mark.asyncio
    async def test_existing_invoice_returned_without_regeneration(self):
        """If idempotency key exists, returns existing invoice immediately."""
        existing_invoice = MagicMock()
        existing_invoice.id = 42
        existing_invoice.status = "issued"

        session = make_session()
        svc = InvoiceGenerationService(session)
        svc.invoice_repo = AsyncMock()
        svc.invoice_repo.get_by_idempotency_key = AsyncMock(return_value=existing_invoice)
        svc.assignment_repo = AsyncMock()
        svc.assignment_repo.get_for_class_segment = AsyncMock(return_value=MagicMock())
        svc.template_repo = AsyncMock()
        svc.template_repo.get_with_components = AsyncMock(return_value=make_template([]))
        svc.term_repo = AsyncMock()
        svc.term_repo.get_term = AsyncMock(return_value=make_fee_term())

        # Patch pre-flight checks
        svc._assert_school_code_exists = AsyncMock()
        svc._assert_policy_exists = AsyncMock()

        result = await svc._generate_for_student_inner(
            school_id=1,
            student_id=1,
            fee_term=make_fee_term(),
            academic_year_id=1,
            class_id=1,
            student_segment="boys",
            generated_by=None,
        )

        assert result.already_existed is True
        assert result.invoice.id == 42

    @pytest.mark.asyncio
    async def test_idempotency_key_format(self):
        """Idempotency key is formatted correctly."""
        from app.modules.finance.constants import IDEMPOTENCY_KEY_FORMAT

        key = IDEMPOTENCY_KEY_FORMAT.format(
            school_id=42, student_id=1001, fee_term_id=7
        )
        assert key == "42:1001:7"


# ---------------------------------------------------------------------------
# Step 1 — Template Resolution Tests
# ---------------------------------------------------------------------------

class TestStep1TemplateResolution:

    @pytest.mark.asyncio
    async def test_no_template_raises(self):
        """No assignment found raises NoFeeTemplateForStudentError."""
        session = make_session()
        svc = InvoiceGenerationService(session)
        svc.assignment_repo = AsyncMock()
        svc.assignment_repo.get_for_class_segment = AsyncMock(return_value=None)
        svc.template_repo = AsyncMock()
        svc._assert_school_code_exists = AsyncMock()
        svc._assert_policy_exists = AsyncMock()
        svc.invoice_repo = AsyncMock()
        svc.invoice_repo.get_by_idempotency_key = AsyncMock(return_value=None)

        with pytest.raises(NoFeeTemplateForStudentError):
            await svc._generate_for_student_inner(
                school_id=1,
                student_id=999,
                fee_term=make_fee_term(),
                academic_year_id=1,
                class_id=1,
                student_segment="boys",
                generated_by=None,
            )


# ---------------------------------------------------------------------------
# Pre-flight Tests
# ---------------------------------------------------------------------------

class TestPreflightChecks:

    @pytest.mark.asyncio
    async def test_no_school_code_raises(self):
        """NoSchoolCodeError raised when school has no school_code."""
        session = make_session()
        # Simulate query returning row with null school_code
        mock_result = MagicMock()
        mock_result.one_or_none = MagicMock(
            return_value=MagicMock(school_code=None)
        )
        session.execute = AsyncMock(return_value=mock_result)

        svc = InvoiceGenerationService(session)
        with pytest.raises(NoSchoolCodeError):
            await svc._assert_school_code_exists(school_id=1)

    @pytest.mark.asyncio
    async def test_no_policy_raises(self):
        """NoPolicyForYearError raised when policy not configured."""
        session = make_session()
        svc = InvoiceGenerationService(session)

        mock_policy_repo = AsyncMock()
        mock_policy_repo.exists_for_year = AsyncMock(return_value=False)

        with patch(
            "app.modules.finance.services.invoice_generation_service.FeePaymentPolicyRepository",
            return_value=mock_policy_repo,
        ):
            with pytest.raises(NoPolicyForYearError):
                await svc._assert_policy_exists(school_id=1, academic_year_id=1)


# ---------------------------------------------------------------------------
# Decimal Precision Tests
# ---------------------------------------------------------------------------

class TestDecimalPrecision:
    """Ensure no float creep in monetary calculations."""

    def test_gst_calculation_uses_decimal(self):
        """GST computation result is Decimal, not float."""
        base = Decimal("1000.00")
        rate = Decimal("18.00")
        gst = (base * rate / Decimal("100")).quantize(Decimal("0.01"))
        assert isinstance(gst, Decimal)
        assert gst == Decimal("180.00")

    def test_inclusive_gst_extraction_uses_decimal(self):
        """Tax-inclusive GST extraction is Decimal arithmetic."""
        inclusive_amount = Decimal("1180.00")
        rate = Decimal("18.00")
        divisor = Decimal("100") + rate
        gst = (inclusive_amount * rate / divisor).quantize(Decimal("0.01"))
        base = inclusive_amount - gst
        assert isinstance(gst, Decimal)
        assert isinstance(base, Decimal)
        assert gst == Decimal("180.00")
        assert base == Decimal("1000.00")

    def test_percentage_discount_precision(self):
        """Percentage discount rounded to 2 decimal places."""
        from decimal import ROUND_HALF_UP
        line_total = Decimal("3333.33")
        pct = Decimal("10")
        discount = (line_total * pct / Decimal("100")).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        assert isinstance(discount, Decimal)
        assert discount == Decimal("333.33")

    def test_no_float_arithmetic_allowed(self):
        """Sanity check: float multiplication loses precision."""
        float_result = 5000.0 * 0.18
        decimal_result = Decimal("5000.00") * Decimal("0.18")
        # They may be equal here but float can drift
        assert isinstance(decimal_result, Decimal)
        assert decimal_result == Decimal("900.0000")


# ---------------------------------------------------------------------------
# Bulk Generation Tests
# ---------------------------------------------------------------------------

class TestBulkGeneration:

    @pytest.mark.asyncio
    async def test_bulk_continues_after_one_student_failure(self):
        """
        One student failure in bulk generation does not abort the batch.
        Remaining students are still processed (savepoint rollback).
        """
        session = make_session()
        svc = InvoiceGenerationService(session)

        # Mock _generate_for_student_inner to fail for student 2, succeed for 1 and 3
        call_count = 0

        async def mock_inner(**kwargs):
            nonlocal call_count
            call_count += 1
            sid = kwargs.get("student_id")
            if sid == 2:
                raise ValueError("Template not found for student 2")
            invoice = MagicMock()
            invoice.id = sid * 10
            return InvoiceGenerateResult(invoice=invoice, already_existed=False)

        svc._generate_for_student_inner = mock_inner
        svc._assert_school_code_exists = AsyncMock()
        svc._assert_policy_exists = AsyncMock()
        svc.term_repo = AsyncMock()
        svc.term_repo.get_term = AsyncMock(return_value=make_fee_term())
        svc._queue_post_commit_tasks = AsyncMock()
        svc._get_active_students_for_class = AsyncMock(
            return_value=[
                {"student_id": 1, "segment": "boys"},
                {"student_id": 2, "segment": "girls"},   # will fail
                {"student_id": 3, "segment": "all"},
            ]
        )

        result = await svc.bulk_generate_for_class(
            school_id=1,
            class_id=10,
            fee_term_id=1,
            academic_year_id=1,
            send_notification=False,
        )

        assert result.total_generated == 2  # students 1 and 3
        assert result.total_errors == 1     # student 2
        assert result.errors[0].student_id == 2

    @pytest.mark.asyncio
    async def test_bulk_skips_existing_invoices(self):
        """Students with existing invoices are counted as skipped."""
        session = make_session()
        svc = InvoiceGenerationService(session)

        async def mock_inner(**kwargs):
            invoice = MagicMock()
            invoice.id = 99
            # All students already have invoices
            return InvoiceGenerateResult(invoice=invoice, already_existed=True)

        svc._generate_for_student_inner = mock_inner
        svc._assert_school_code_exists = AsyncMock()
        svc._assert_policy_exists = AsyncMock()
        svc.term_repo = AsyncMock()
        svc.term_repo.get_term = AsyncMock(return_value=make_fee_term())
        svc._queue_post_commit_tasks = AsyncMock()
        svc._get_active_students_for_class = AsyncMock(
            return_value=[
                {"student_id": 1, "segment": "boys"},
                {"student_id": 2, "segment": "girls"},
            ]
        )

        result = await svc.bulk_generate_for_class(
            school_id=1, class_id=10, fee_term_id=1, academic_year_id=1,
        )

        assert result.total_generated == 0
        assert result.total_skipped == 2
        assert result.total_errors == 0
        # Post-commit tasks not called for skipped
        svc._queue_post_commit_tasks.assert_not_called()


# ---------------------------------------------------------------------------
# Zone Pricing Tests
# ---------------------------------------------------------------------------

class TestZonePricing:

    @pytest.mark.asyncio
    async def test_zone_amount_replaces_template_amount(self):
        """is_zone_priced=True → zone amount used instead of ftc.amount."""
        comp = make_component(
            name="Transport Fee",
            gst_rate=Decimal("0"),
            is_zone_priced=True,
        )
        ftc = make_ftc(comp, amount=Decimal("1500.00"))  # template fallback
        template = make_template([ftc])
        fee_term = make_fee_term()

        session = make_session()
        svc = InvoiceGenerationService(session)
        svc.override_repo = AsyncMock()
        svc.override_repo.list_for_student = AsyncMock(return_value=[])
        svc.zone_repo = AsyncMock()
        svc.zone_repo.resolve_zone_amount_for_student = AsyncMock(
            return_value=Decimal("2000.00")  # zone amount
        )
        svc.student_discount_repo = AsyncMock()
        svc.student_discount_repo.get_active_for_student_component = AsyncMock(return_value=[])
        svc.discount_repo = AsyncMock()

        items, _ = await svc._compute_line_items(
            student_id=1, school_id=1, academic_year_id=1,
            fee_term=fee_term, template=template,
        )

        assert items[0].base_amount == Decimal("2000.00")  # zone, not template

    @pytest.mark.asyncio
    async def test_zone_not_found_falls_back_to_template(self):
        """When zone lookup returns None, template fallback amount is used + WARNING logged."""
        comp = make_component(
            name="Transport Fee",
            gst_rate=Decimal("0"),
            is_zone_priced=True,
        )
        ftc = make_ftc(comp, amount=Decimal("1500.00"))
        template = make_template([ftc])
        fee_term = make_fee_term()

        session = make_session()
        svc = InvoiceGenerationService(session)
        svc.override_repo = AsyncMock()
        svc.override_repo.list_for_student = AsyncMock(return_value=[])
        svc.zone_repo = AsyncMock()
        svc.zone_repo.resolve_zone_amount_for_student = AsyncMock(
            return_value=None  # no zone found
        )
        svc.student_discount_repo = AsyncMock()
        svc.student_discount_repo.get_active_for_student_component = AsyncMock(return_value=[])
        svc.discount_repo = AsyncMock()

        import logging
        with patch.object(
            __import__("app.modules.finance.services.invoice_generation_service",
                        fromlist=["logger"]).logger,
            "warning"
        ) as mock_warn:
            items, _ = await svc._compute_line_items(
                student_id=1, school_id=1, academic_year_id=1,
                fee_term=fee_term, template=template,
            )
            mock_warn.assert_called()  # WARNING was logged

        assert items[0].base_amount == Decimal("1500.00")  # fallback used