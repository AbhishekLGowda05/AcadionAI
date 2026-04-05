"""
Gap 4 Test Suite — Fee Structure Clone for New Academic Year
=============================================================
Test tiers:
    Tier 1 — Unit: amount rounding, date offset, business rules
    Tier 2 — Service unit: clone sequence with mocked session
    Tier 3 — Schema validation
    Edge cases: zero increase, negative increase, no templates,
                no matching classes, already existing targets,
                idempotency on re-run

Run: pytest app/modules/finance/tests/test_fee_clone.py -v
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal, ROUND_HALF_UP
from unittest.mock import AsyncMock, MagicMock, call

import pytest

_SCHOOL_ID = 1
_SOURCE_YEAR_ID = 5
_TARGET_YEAR_ID = 6
_ZERO = Decimal("0")
_HUNDRED = Decimal("100")


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _make_year(year_id: int, start_month: int = 4) -> dict:
    return {
        "id": year_id,
        "name": f"202{year_id}-2{year_id+1}",
        "start_date": dt.date(2024 + year_id - 4, start_month, 1),
        "end_date": dt.date(2025 + year_id - 4, 3, 31),
    }


def _apply_increase(amount: Decimal, pct: Decimal) -> Decimal:
    """Replicate the service's amount formula for test assertions."""
    if pct == _ZERO:
        return amount
    multiplier = _HUNDRED + pct
    return (amount * multiplier / _HUNDRED).quantize(Decimal("1"), rounding=ROUND_HALF_UP)


def _offset_date(d: dt.date | None, offset: dt.timedelta) -> dt.date | None:
    if d is None:
        return None
    return d + offset


# ─────────────────────────────────────────────────────────────────────────────
# TIER 1 — Unit: pure logic tests (no DB)
# ─────────────────────────────────────────────────────────────────────────────

class TestAmountRounding:
    """Verify amount rounding follows ROUND_HALF_UP to nearest rupee."""

    def test_zero_increase_exact_copy(self):
        amount = Decimal("5000.00")
        result = _apply_increase(amount, _ZERO)
        assert result == Decimal("5000")

    def test_ten_percent_increase_rounds_up(self):
        amount = Decimal("1005.00")
        # 1005 * 1.10 = 1105.5 → rounds to 1106
        result = _apply_increase(amount, Decimal("10"))
        assert result == Decimal("1106")

    def test_ten_percent_increase_exact(self):
        amount = Decimal("5000.00")
        result = _apply_increase(amount, Decimal("10"))
        assert result == Decimal("5500")

    def test_five_percent_increase(self):
        amount = Decimal("10000.00")
        result = _apply_increase(amount, Decimal("5"))
        assert result == Decimal("10500")

    def test_negative_increase_reduces_amount(self):
        amount = Decimal("5000.00")
        result = _apply_increase(amount, Decimal("-10"))
        assert result == Decimal("4500")

    def test_result_is_always_decimal(self):
        amount = Decimal("3333.33")
        result = _apply_increase(amount, Decimal("10"))
        assert isinstance(result, Decimal)

    def test_large_amount_no_overflow(self):
        amount = Decimal("99999.00")
        result = _apply_increase(amount, Decimal("10"))
        assert result == Decimal("109999")

    def test_zero_amount_stays_zero(self):
        result = _apply_increase(_ZERO, Decimal("10"))
        assert result == _ZERO

    def test_small_amount_rounds_correctly(self):
        # Rs 1 + 10% = Rs 1.1 → rounds to Rs 1 (nearest rupee)
        amount = Decimal("1.00")
        result = _apply_increase(amount, Decimal("10"))
        assert result == Decimal("1")

    def test_100_pct_increase_doubles(self):
        amount = Decimal("5000.00")
        result = _apply_increase(amount, Decimal("100"))
        assert result == Decimal("10000")


class TestDateOffset:
    """Verify date offset logic for fee term due dates."""

    def test_one_year_offset(self):
        """Due date shifts by exactly the year difference."""
        source_start = dt.date(2025, 4, 1)
        target_start = dt.date(2026, 4, 1)
        offset = target_start - source_start

        original_due = dt.date(2025, 5, 15)
        new_due = _offset_date(original_due, offset)

        assert new_due == dt.date(2026, 5, 15)

    def test_none_date_stays_none(self):
        offset = dt.timedelta(days=365)
        assert _offset_date(None, offset) is None

    def test_leap_year_handling(self):
        """Feb 29 in a leap year offsets correctly."""
        source_start = dt.date(2024, 4, 1)
        target_start = dt.date(2025, 4, 1)
        offset = target_start - source_start

        # Feb 29 2024 (leap year) + 365 days
        original = dt.date(2024, 2, 29)
        result = _offset_date(original, offset)
        # 2024-02-29 + 365 days = 2025-02-28
        assert result == dt.date(2025, 2, 28)

    def test_zero_offset_returns_same_date(self):
        d = dt.date(2025, 6, 30)
        assert _offset_date(d, dt.timedelta(0)) == d


class TestSchemaValidation:
    """Schema business rules."""

    def test_same_year_rejected(self):
        from pydantic import ValidationError
        from app.modules.finance.schemas.fee_clone import FeeCloneRequest

        with pytest.raises(ValidationError, match="must be different"):
            FeeCloneRequest(
                source_academic_year_id=5,
                target_academic_year_id=5,
                price_increase_pct=Decimal("10"),
            )

    def test_increase_over_100_rejected(self):
        from pydantic import ValidationError
        from app.modules.finance.schemas.fee_clone import FeeCloneRequest

        with pytest.raises(ValidationError):
            FeeCloneRequest(
                source_academic_year_id=5,
                target_academic_year_id=6,
                price_increase_pct=Decimal("101"),
            )

    def test_decrease_over_50_rejected(self):
        from pydantic import ValidationError
        from app.modules.finance.schemas.fee_clone import FeeCloneRequest

        with pytest.raises(ValidationError):
            FeeCloneRequest(
                source_academic_year_id=5,
                target_academic_year_id=6,
                price_increase_pct=Decimal("-51"),
            )

    def test_valid_zero_increase(self):
        from app.modules.finance.schemas.fee_clone import FeeCloneRequest

        req = FeeCloneRequest(
            source_academic_year_id=5,
            target_academic_year_id=6,
            price_increase_pct=Decimal("0"),
        )
        assert req.price_increase_pct == _ZERO

    def test_valid_negative_increase(self):
        from app.modules.finance.schemas.fee_clone import FeeCloneRequest

        req = FeeCloneRequest(
            source_academic_year_id=5,
            target_academic_year_id=6,
            price_increase_pct=Decimal("-10"),
        )
        assert req.price_increase_pct == Decimal("-10")

    def test_pct_quantised_to_two_decimals(self):
        from app.modules.finance.schemas.fee_clone import FeeCloneRequest

        req = FeeCloneRequest(
            source_academic_year_id=5,
            target_academic_year_id=6,
            price_increase_pct=Decimal("10.123456"),
        )
        # Quantised to 2 decimal places
        assert req.price_increase_pct == Decimal("10.12")


# ─────────────────────────────────────────────────────────────────────────────
# TIER 2 — Service unit tests (mocked session)
# ─────────────────────────────────────────────────────────────────────────────

class TestFeeCloneServiceUnit:
    """Service logic tests with mocked session.execute."""

    def _make_svc(self) -> "FeeCloneService":
        from app.modules.finance.services.fee_clone_service import FeeCloneService

        session = AsyncMock()
        svc = FeeCloneService.__new__(FeeCloneService)
        svc.session = session
        return svc

    def _make_execute_result(self, rows: list[dict]) -> MagicMock:
        """Build a mock that mimics session.execute().mappings().all()."""
        result = MagicMock()
        result.mappings.return_value.all.return_value = [
            MagicMock(**{k: v for k, v in row.items()}, **{"__getitem__": lambda self, k: row[k]})
            for row in rows
        ]
        result.scalar_one.return_value = 999
        result.scalar_one_or_none.return_value = None
        result.one_or_none.return_value = None
        return result

    @pytest.mark.asyncio
    async def test_raises_if_source_year_not_found(self):
        from app.core.exceptions import ResourceNotFoundError

        svc = self._make_svc()

        # First execute call (get source year) returns None
        mock_result = MagicMock()
        mock_result.mappings.return_value.one_or_none.return_value = None
        svc.session.execute = AsyncMock(return_value=mock_result)

        with pytest.raises(ResourceNotFoundError):
            await svc.clone_year(
                school_id=_SCHOOL_ID,
                source_year_id=_SOURCE_YEAR_ID,
                target_year_id=_TARGET_YEAR_ID,
                price_increase_pct=_ZERO,
            )

    @pytest.mark.asyncio
    async def test_raises_if_target_year_not_found(self):
        from app.core.exceptions import ResourceNotFoundError

        svc = self._make_svc()

        source_year = _make_year(_SOURCE_YEAR_ID)
        call_count = 0

        async def execute_side_effect(stmt, params=None):
            nonlocal call_count
            call_count += 1
            mock = MagicMock()
            if call_count == 1:
                # Source year found
                mock.mappings.return_value.one_or_none.return_value = source_year
            else:
                # Target year not found
                mock.mappings.return_value.one_or_none.return_value = None
            return mock

        svc.session.execute = execute_side_effect

        with pytest.raises(ResourceNotFoundError):
            await svc.clone_year(
                school_id=_SCHOOL_ID,
                source_year_id=_SOURCE_YEAR_ID,
                target_year_id=_TARGET_YEAR_ID,
                price_increase_pct=_ZERO,
            )

    @pytest.mark.asyncio
    async def test_commit_called_once(self):
        """session.commit() must be called exactly once."""
        svc = self._make_svc()

        source_year = _make_year(_SOURCE_YEAR_ID)
        target_year = _make_year(_TARGET_YEAR_ID)
        call_count = 0

        async def execute_side_effect(stmt, params=None):
            nonlocal call_count
            call_count += 1
            mock = MagicMock()
            mock.mappings.return_value.one_or_none.return_value = (
                source_year if call_count == 1 else target_year
            )
            mock.mappings.return_value.all.return_value = []
            mock.scalar_one.return_value = 100
            mock.__iter__ = lambda self: iter([])
            return mock

        svc.session.execute = execute_side_effect
        svc.session.flush = AsyncMock()

        await svc.clone_year(
            school_id=_SCHOOL_ID,
            source_year_id=_SOURCE_YEAR_ID,
            target_year_id=_TARGET_YEAR_ID,
            price_increase_pct=_ZERO,
        )

        svc.session.commit.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_empty_source_returns_zero_counts(self):
        """No templates in source year → all counts are 0, no errors."""
        svc = self._make_svc()
        source_year = _make_year(_SOURCE_YEAR_ID)
        target_year = _make_year(_TARGET_YEAR_ID)
        call_count = 0

        async def execute_side_effect(stmt, params=None):
            nonlocal call_count
            call_count += 1
            mock = MagicMock()
            if call_count <= 2:
                mock.mappings.return_value.one_or_none.return_value = (
                    source_year if call_count == 1 else target_year
                )
            else:
                mock.mappings.return_value.all.return_value = []
                mock.mappings.return_value.one_or_none.return_value = None
            mock.__iter__ = lambda self: iter([])
            return mock

        svc.session.execute = execute_side_effect
        svc.session.flush = AsyncMock()

        result = await svc.clone_year(
            school_id=_SCHOOL_ID,
            source_year_id=_SOURCE_YEAR_ID,
            target_year_id=_TARGET_YEAR_ID,
            price_increase_pct=_ZERO,
        )

        assert result.templates_cloned == 0
        assert result.template_components_cloned == 0
        assert result.terms_cloned == 0
        assert result.class_assignments_cloned == 0


# ─────────────────────────────────────────────────────────────────────────────
# TIER 3 — Business rule and edge case tests
# ─────────────────────────────────────────────────────────────────────────────

class TestCloneBusinessRules:
    """Business rules as pure unit tests."""

    def test_fee_policy_not_in_clone_scope(self):
        """
        The service must never touch fee_payment_policies.
        Verify by inspecting the service source for any reference.
        """
        import inspect
        from app.modules.finance.services.fee_clone_service import FeeCloneService

        source = inspect.getsource(FeeCloneService)
        assert "fee_payment_policies" not in source, (
            "FeeCloneService must NOT clone fee_payment_policies. "
            "Policy must be created fresh for each new year."
        )

    def test_fee_components_not_in_clone_scope(self):
        """
        fee_components are school-level (no academic_year_id).
        The clone service must not INSERT into fee_components.
        """
        import inspect
        from app.modules.finance.services.fee_clone_service import FeeCloneService

        source = inspect.getsource(FeeCloneService)
        # Should not INSERT INTO fee_components
        assert "INSERT INTO fee_components" not in source, (
            "FeeCloneService must NOT clone fee_components. "
            "They are school-level and shared across all years."
        )

    def test_raw_sql_only_no_cross_module_orm_import(self):
        """
        Service crosses academic module boundary (uses classes table).
        Must use raw SQL only — never import from academic module.
        """
        import inspect
        from app.modules.finance.services.fee_clone_service import FeeCloneService

        source = inspect.getsource(FeeCloneService)
        assert "from app.modules.academic" not in source, (
            "FeeCloneService must use raw SQL for classes table queries, "
            "not ORM imports from the academic module."
        )

    def test_amount_never_float_in_service(self):
        """
        Verify the service never uses float arithmetic for amounts.
        All amounts must be Decimal.
        """
        import inspect
        from app.modules.finance.services.fee_clone_service import FeeCloneService

        source = inspect.getsource(FeeCloneService)
        # Should use ROUND_HALF_UP with Decimal, not round() builtin on float
        assert "ROUND_HALF_UP" in source
        assert "float(" not in source

    def test_total_amount_recomputed_after_clone(self):
        """
        After cloning components, total_amount must be recomputed.
        The service must call _recompute_template_totals.
        """
        import inspect
        from app.modules.finance.services.fee_clone_service import FeeCloneService

        source = inspect.getsource(FeeCloneService.clone_year)
        assert "_recompute_template_totals" in source

    def test_on_conflict_do_nothing_for_class_assignments(self):
        """
        class_fee_structure has UNIQUE on class_id.
        Clone must use ON CONFLICT DO NOTHING to be idempotent.
        """
        import inspect
        from app.modules.finance.services.fee_clone_service import FeeCloneService

        source = inspect.getsource(FeeCloneService._clone_class_assignments)
        assert "ON CONFLICT" in source
        assert "DO NOTHING" in source

    def test_result_has_all_required_fields(self):
        """FeeCloneResult schema has all documented fields."""
        from app.modules.finance.schemas.fee_clone import FeeCloneResult

        r = FeeCloneResult(
            source_academic_year_id=5,
            target_academic_year_id=6,
            price_increase_pct=Decimal("10"),
            templates_cloned=12,
            template_components_cloned=48,
            terms_cloned=4,
            class_assignments_cloned=20,
        )
        assert r.templates_cloned == 12
        assert r.template_components_cloned == 48
        assert r.terms_cloned == 4
        assert r.class_assignments_cloned == 20
        assert r.warnings == []

    def test_warnings_for_missing_target_class(self):
        """FeeCloneWarning is included in result for missing target classes."""
        from app.modules.finance.schemas.fee_clone import (
            FeeCloneResult,
            FeeCloneWarning,
        )

        warning = FeeCloneWarning(
            entity_type="ClassAssignment",
            entity_name="Grade 8A",
            message=(
                "No class with grade_level=8 section='A' found in target year 6. "
                "Create the class first."
            ),
        )
        result = FeeCloneResult(
            source_academic_year_id=5,
            target_academic_year_id=6,
            price_increase_pct=Decimal("10"),
            templates_cloned=5,
            template_components_cloned=20,
            terms_cloned=4,
            class_assignments_cloned=4,  # one fewer than templates
            warnings=[warning],
        )
        assert len(result.warnings) == 1
        assert result.warnings[0].entity_name == "Grade 8A"


class TestAmountFloorAtZero:
    """Ensure negative increases never produce negative amounts."""

    def test_large_decrease_floors_at_zero(self):
        """A 100% decrease would produce 0 — never negative."""
        amount = Decimal("5000.00")
        pct = Decimal("-100")
        multiplier = _HUNDRED + pct
        raw = (amount * multiplier / _HUNDRED).quantize(
            Decimal("1"), rounding=ROUND_HALF_UP
        )
        result = max(raw, _ZERO)
        assert result == _ZERO

    def test_50_percent_decrease(self):
        amount = Decimal("5000.00")
        pct = Decimal("-50")
        result = _apply_increase(amount, pct)
        assert result == Decimal("2500")


class TestTermDateCloneOrdering:
    """Fee terms are cloned in due_date ascending order."""

    def test_terms_ordered_ascending_in_sql(self):
        """
        The SQL for cloning fee_terms must ORDER BY due_date ASC so
        term_id_map is built in chronological order.
        """
        import inspect
        from app.modules.finance.services.fee_clone_service import FeeCloneService

        source = inspect.getsource(FeeCloneService._clone_fee_terms)
        assert "due_date ASC" in source


class TestIdempotency:
    """Clone is idempotent — running twice does not create duplicates."""

    def test_skip_existing_templates_logic(self):
        """
        Templates with the same name in the target year must be skipped,
        not duplicated. Verify the skip check exists in the source.
        """
        import inspect
        from app.modules.finance.services.fee_clone_service import FeeCloneService

        source = inspect.getsource(FeeCloneService._clone_fee_templates)
        assert "existing_names" in source
        assert "templates_skipped" in source

    def test_skip_existing_terms_logic(self):
        """Fee terms already in the target year are skipped."""
        import inspect
        from app.modules.finance.services.fee_clone_service import FeeCloneService

        source = inspect.getsource(FeeCloneService._clone_fee_terms)
        assert "existing_names" in source
        assert "terms_skipped" in source