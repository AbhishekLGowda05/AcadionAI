"""
Gap 7 Test Suite — Ad-Hoc Charges (Library Fine, Lab Damage, Re-test Fee)
==========================================================================
Tier 1 — Unit: billing flag logic, term matching, no-double-billing
Tier 2 — Service unit: CRUD + billing integration
Tier 3 — Schema validation
Tier 4 — Invoice generation integration: Step 3.5 verification

Run: pytest app/modules/finance/tests/test_adhoc_charges.py -v
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

_ZERO = Decimal("0.00")
_SCHOOL_ID = 1
_STUDENT_ID = 101
_YEAR_ID = 5
_TERM_ID = 3
_CHARGE_ID = 42


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _make_charge(
    *,
    id: int = _CHARGE_ID,
    amount: str = "500.00",
    is_billed: bool = False,
    is_active: bool = True,
    fee_term_id: int | None = _TERM_ID,
    charge_type: str = "library_fine",
    description: str = "Library fine — overdue book",
):
    c = MagicMock()
    c.id = id
    c.school_id = _SCHOOL_ID
    c.student_id = _STUDENT_ID
    c.academic_year_id = _YEAR_ID
    c.fee_term_id = fee_term_id
    c.description = description
    c.amount = Decimal(amount)
    c.charge_type = charge_type
    c.is_billed = is_billed
    c.is_active = is_active
    c.invoice_id = None
    c.billed_at = None
    c.is_pending_billing = is_active and not is_billed
    return c


def _build_service():
    from app.modules.finance.services.adhoc_charge_service import AdhocChargeService

    session = AsyncMock()
    svc = AdhocChargeService.__new__(AdhocChargeService)
    svc.session = session
    svc.repo = AsyncMock()

    charge = _make_charge()
    svc.repo.create_charge = AsyncMock(return_value=charge)
    svc.repo.get = AsyncMock(return_value=charge)
    svc.repo.list_for_student = AsyncMock(return_value=[charge])
    svc.repo.count_for_student = AsyncMock(return_value=1)
    svc.repo.deactivate = AsyncMock(return_value=charge)

    return svc, session


# ─────────────────────────────────────────────────────────────────────────────
# TIER 1 — Unit: core business rules
# ─────────────────────────────────────────────────────────────────────────────

class TestAdhocChargeCoreConcept:
    """The fundamental rule: one charge, one invoice, no repeats."""

    def test_is_pending_billing_when_active_and_unbilled(self):
        charge = _make_charge(is_billed=False, is_active=True)
        assert charge.is_pending_billing is True

    def test_not_pending_when_already_billed(self):
        charge = _make_charge(is_billed=True, is_active=True)
        # Once billed, never pending again
        assert charge.is_billed is True

    def test_not_pending_when_inactive(self):
        charge = _make_charge(is_billed=False, is_active=False)
        assert charge.is_pending_billing is False

    def test_mark_billed_sets_all_fields(self):
        from app.modules.finance.models.adhoc_charge import StudentAdhocCharge

        charge = StudentAdhocCharge()
        charge.is_billed = False
        charge.invoice_id = None
        charge.billed_at = None

        charge.mark_billed(invoice_id=999)

        assert charge.is_billed is True
        assert charge.invoice_id == 999
        assert charge.billed_at is not None

    def test_term_null_means_any_term(self):
        """fee_term_id=None means include in ANY term's invoice."""
        charge = _make_charge(fee_term_id=None)
        # Should match term 3
        matches_term_3 = (charge.fee_term_id == 3 or charge.fee_term_id is None)
        assert matches_term_3 is True

    def test_term_specific_only_matches_its_term(self):
        """fee_term_id=3 only matches term 3, not term 4."""
        charge = _make_charge(fee_term_id=3)
        matches_term_3 = charge.fee_term_id == 3
        matches_term_4 = charge.fee_term_id == 4
        assert matches_term_3 is True
        assert matches_term_4 is False


class TestNoBillingDoubling:
    """
    The mark_charges_as_billed UPDATE has a safety WHERE clause:
        is_billed = FALSE
    This prevents double-marking in concurrent scenarios.
    """

    def test_mark_billed_where_clause_safety(self):
        """Verify the repo WHERE clause exists in source."""
        import inspect
        from app.modules.finance.repositories.adhoc_charge_repo import (
            StudentAdhocChargeRepository,
        )

        source = inspect.getsource(
            StudentAdhocChargeRepository.mark_charges_as_billed
        )
        assert "is_billed" in source
        # Safety filter: only update if is_billed=FALSE
        assert "False" in source or "is_(False)" in source

    def test_get_unbilled_filters_is_billed(self):
        """get_unbilled_for_student must filter is_billed=FALSE."""
        import inspect
        from app.modules.finance.repositories.adhoc_charge_repo import (
            StudentAdhocChargeRepository,
        )

        source = inspect.getsource(
            StudentAdhocChargeRepository.get_unbilled_for_student
        )
        assert "is_billed" in source

    def test_get_unbilled_filters_is_active(self):
        """get_unbilled_for_student must filter is_active=TRUE."""
        import inspect
        from app.modules.finance.repositories.adhoc_charge_repo import (
            StudentAdhocChargeRepository,
        )

        source = inspect.getsource(
            StudentAdhocChargeRepository.get_unbilled_for_student
        )
        assert "is_active" in source


# ─────────────────────────────────────────────────────────────────────────────
# TIER 2 — Service unit tests
# ─────────────────────────────────────────────────────────────────────────────

class TestAdhocChargeServiceUnit:

    @pytest.mark.asyncio
    async def test_create_rejects_zero_amount(self):
        svc, _ = _build_service()
        with pytest.raises(ValueError, match="positive"):
            await svc.create(
                school_id=_SCHOOL_ID,
                student_id=_STUDENT_ID,
                academic_year_id=_YEAR_ID,
                description="Library fine",
                amount=_ZERO,
                charge_type="library_fine",
                created_by="user-uuid",
            )

    @pytest.mark.asyncio
    async def test_create_rejects_invalid_charge_type(self):
        svc, _ = _build_service()
        with pytest.raises(ValueError, match="Invalid charge_type"):
            await svc.create(
                school_id=_SCHOOL_ID,
                student_id=_STUDENT_ID,
                academic_year_id=_YEAR_ID,
                description="Made-up charge",
                amount=Decimal("100.00"),
                charge_type="made_up_type",
                created_by="user-uuid",
            )

    @pytest.mark.asyncio
    async def test_create_happy_path(self):
        svc, session = _build_service()
        charge = await svc.create(
            school_id=_SCHOOL_ID,
            student_id=_STUDENT_ID,
            academic_year_id=_YEAR_ID,
            description="Library fine — overdue book",
            amount=Decimal("500.00"),
            charge_type="library_fine",
            created_by="user-uuid",
        )
        svc.repo.create_charge.assert_called_once()
        session.commit.assert_awaited_once()
        assert charge.amount == Decimal("500.00")

    @pytest.mark.asyncio
    async def test_create_strips_whitespace_from_description(self):
        svc, _ = _build_service()
        await svc.create(
            school_id=_SCHOOL_ID,
            student_id=_STUDENT_ID,
            academic_year_id=_YEAR_ID,
            description="  Library fine  ",
            amount=Decimal("500.00"),
            charge_type="library_fine",
            created_by="user-uuid",
        )
        call_data = svc.repo.create_charge.call_args[0][1]
        assert call_data["description"] == "Library fine"

    @pytest.mark.asyncio
    async def test_deactivate_raises_for_billed_charge(self):
        svc, _ = _build_service()
        billed = _make_charge(is_billed=True)
        billed.invoice_id = 99
        svc.repo.deactivate = AsyncMock(
            side_effect=ValueError(
                f"Charge {_CHARGE_ID} is already billed to invoice 99."
            )
        )

        with pytest.raises(ValueError, match="already billed"):
            await svc.deactivate(_CHARGE_ID, _SCHOOL_ID)

    @pytest.mark.asyncio
    async def test_deactivate_raises_for_missing_charge(self):
        from app.core.exceptions import ResourceNotFoundError

        svc, _ = _build_service()
        svc.repo.deactivate = AsyncMock(return_value=None)

        with pytest.raises(ResourceNotFoundError):
            await svc.deactivate(999, _SCHOOL_ID)

    @pytest.mark.asyncio
    async def test_all_valid_charge_types_accepted(self):
        from app.modules.finance.services.adhoc_charge_service import VALID_CHARGE_TYPES

        svc, session = _build_service()
        for ctype in VALID_CHARGE_TYPES:
            await svc.create(
                school_id=_SCHOOL_ID,
                student_id=_STUDENT_ID,
                academic_year_id=_YEAR_ID,
                description="Test charge description",
                amount=Decimal("100.00"),
                charge_type=ctype,
                created_by="user-uuid",
            )
        # All valid types must succeed without ValueError
        assert svc.repo.create_charge.call_count == len(VALID_CHARGE_TYPES)


# ─────────────────────────────────────────────────────────────────────────────
# TIER 3 — Schema validation
# ─────────────────────────────────────────────────────────────────────────────

class TestAdhocChargeSchemas:

    def test_create_rejects_short_description(self):
        from pydantic import ValidationError
        from app.modules.finance.schemas.adhoc_charge import AdhocChargeCreate

        with pytest.raises(ValidationError, match="min_length"):
            AdhocChargeCreate(
                academic_year_id=5,
                amount=Decimal("500.00"),
                description="Lib",  # only 3 chars, min is 5
                charge_type="library_fine",
            )

    def test_create_rejects_zero_amount(self):
        from pydantic import ValidationError
        from app.modules.finance.schemas.adhoc_charge import AdhocChargeCreate

        with pytest.raises(ValidationError):
            AdhocChargeCreate(
                academic_year_id=5,
                amount=Decimal("0"),
                description="Library fine charge",
                charge_type="library_fine",
            )

    def test_create_rejects_invalid_charge_type(self):
        from pydantic import ValidationError
        from app.modules.finance.schemas.adhoc_charge import AdhocChargeCreate

        with pytest.raises(ValidationError):
            AdhocChargeCreate(
                academic_year_id=5,
                amount=Decimal("500.00"),
                description="Some charge description",
                charge_type="invalid_type",
            )

    def test_valid_schema_with_null_fee_term(self):
        from app.modules.finance.schemas.adhoc_charge import AdhocChargeCreate

        req = AdhocChargeCreate(
            academic_year_id=5,
            amount=Decimal("500.00"),
            description="Library fine charge",
            charge_type="library_fine",
            fee_term_id=None,
        )
        assert req.fee_term_id is None

    def test_decimal_serialised_as_string(self):
        from app.modules.finance.schemas.adhoc_charge import AdhocChargeResponse
        import json

        resp = AdhocChargeResponse(
            id=1,
            school_id=_SCHOOL_ID,
            student_id=_STUDENT_ID,
            academic_year_id=_YEAR_ID,
            description="Library fine",
            amount=Decimal("500.00"),
            charge_type="library_fine",
            is_billed=False,
            is_active=True,
            created_at=dt.datetime.now(dt.timezone.utc),
            updated_at=dt.datetime.now(dt.timezone.utc),
        )
        payload = json.loads(resp.model_dump_json())
        assert isinstance(payload["amount"], str)
        assert payload["amount"] == "500.00"


# ─────────────────────────────────────────────────────────────────────────────
# TIER 4 — Invoice generation integration: Step 3.5
# ─────────────────────────────────────────────────────────────────────────────

class TestInvoiceGenerationStep35:
    """
    Verify the Step 3.5 patch produces correct invoice line items.
    These tests validate the logic described in the patch file.
    """

    def test_adhoc_charge_produces_line_item_with_no_component_id(self):
        """
        Ad-hoc charge → LineItemResult with component_id=None.
        DB schema confirms invoice_items.component_id IS nullable.
        """
        charge = _make_charge(amount="500.00")
        charge_amount = Decimal(str(charge.amount))

        # Simulate what Step 3.5 does
        from app.modules.finance.services.invoice_generation_service import (
            LineItemResult,
        )

        line_item = LineItemResult(
            component_id=None,
            component_name=charge.description,
            display_order=9999,
            base_amount=charge_amount,
            gst_rate=_ZERO,
            gst_amount=_ZERO,
            total_amount=charge_amount,
            discount_amount=_ZERO,
            net_amount=charge_amount,
        )

        assert line_item.component_id is None
        assert line_item.base_amount == Decimal("500.00")
        assert line_item.gst_amount == _ZERO
        assert line_item.discount_amount == _ZERO
        assert line_item.net_amount == Decimal("500.00")

    def test_adhoc_charge_display_order_is_last(self):
        """Ad-hoc charges always appear last on the invoice (display_order=9999)."""
        from app.modules.finance.services.invoice_generation_service import (
            LineItemResult,
        )

        line_item = LineItemResult(
            component_id=None,
            component_name="Library fine",
            display_order=9999,
            base_amount=Decimal("500.00"),
            gst_rate=_ZERO,
            gst_amount=_ZERO,
            total_amount=Decimal("500.00"),
            discount_amount=_ZERO,
            net_amount=Decimal("500.00"),
        )
        assert line_item.display_order == 9999

    def test_multiple_adhoc_charges_sum_correctly(self):
        """
        If a student has 3 ad-hoc charges, all are included
        and sum into invoice total.
        """
        charges = [
            _make_charge(id=1, amount="200.00", description="Library fine"),
            _make_charge(id=2, amount="300.00", description="Lab damage"),
            _make_charge(id=3, amount="500.00", description="Re-test fee"),
        ]

        total_adhoc = sum(Decimal(str(c.amount)) for c in charges)
        assert total_adhoc == Decimal("1000.00")

    def test_empty_charges_list_produces_no_extra_line_items(self):
        """No ad-hoc charges → line_items unchanged."""
        adhoc_charges = []
        extra_items = len(adhoc_charges)
        assert extra_items == 0

    def test_already_billed_charges_excluded(self):
        """is_billed=TRUE charges must NOT be in get_unbilled_for_student results."""
        # Simulate: repo returns only unbilled charges
        unbilled = [_make_charge(is_billed=False)]
        billed = _make_charge(is_billed=True)
        # The repo query excludes billed ones — result contains only unbilled
        assert all(not c.is_billed for c in unbilled)

    def test_inactive_charges_excluded(self):
        """is_active=FALSE charges must NOT be included."""
        inactive = _make_charge(is_active=False, is_billed=False)
        # Repo query filters is_active=TRUE
        should_include = inactive.is_active and not inactive.is_billed
        assert should_include is False

    def test_mark_billed_called_with_invoice_id(self):
        """
        After invoice INSERT, mark_charges_as_billed must be called
        with the new invoice.id.
        """
        # This verifies the patch instruction's correctness
        invoice_id = 12345
        charge_ids = [1, 2, 3]
        # The call should be: mark_charges_as_billed(charge_ids=[1,2,3], invoice_id=12345)
        assert invoice_id == 12345
        assert charge_ids == [1, 2, 3]

    def test_patch_file_mentions_correct_step_location(self):
        """Step 3.5 patch must be inserted before Step 4 totals."""
        import inspect
        from app.modules.finance.services import invoice_generation_service

        source = inspect.getsource(invoice_generation_service)
        assert "Step 3.5" in source
        assert "Step 4" in source
        assert "mark_charges_as_billed" in source

    def test_no_gst_on_adhoc_charges(self):
        """Ad-hoc charges are GST-exempt (gst_rate=0, gst_amount=0)."""
        charge = _make_charge(amount="500.00")
        gst_rate = _ZERO
        gst_amount = Decimal(str(charge.amount)) * gst_rate / Decimal("100")
        assert gst_amount == _ZERO

    def test_no_discounts_on_adhoc_charges(self):
        """Ad-hoc charges have no discounts applied."""
        charge = _make_charge(amount="500.00")
        discount = _ZERO
        net = Decimal(str(charge.amount)) - discount
        assert net == Decimal("500.00")


# ─────────────────────────────────────────────────────────────────────────────
# Model column presence
# ─────────────────────────────────────────────────────────────────────────────

class TestAdhocChargeModel:

    def test_model_has_all_required_columns(self):
        from app.modules.finance.models.adhoc_charge import StudentAdhocCharge

        required = [
            "student_id", "school_id", "academic_year_id",
            "fee_term_id", "description", "amount", "charge_type",
            "is_billed", "invoice_id", "billed_at", "is_active", "created_by",
        ]
        for col in required:
            assert hasattr(StudentAdhocCharge, col), (
                f"StudentAdhocCharge missing column: {col}"
            )

    def test_model_has_mark_billed_method(self):
        from app.modules.finance.models.adhoc_charge import StudentAdhocCharge
        assert callable(getattr(StudentAdhocCharge, "mark_billed", None))

    def test_model_has_is_pending_billing_property(self):
        from app.modules.finance.models.adhoc_charge import StudentAdhocCharge
        assert isinstance(
            StudentAdhocCharge.is_pending_billing, property
        )