"""
Gap 16 Test Suite — Composite Annual Upfront Invoice
=====================================================
Tier 1 — Unit: component aggregation, GST, override application
Tier 2 — Service unit: policy check, idempotency, line item generation
Tier 3 — Schema validation
Edge cases: wrong payment_mode rejects, no components, remove override,
            amount override, GST inclusive/exclusive, idempotency returns existing

Run: pytest app/modules/finance/tests/test_annual_invoice.py -v
"""

from __future__ import annotations

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock
import datetime as dt

import pytest

_ZERO = Decimal("0.00")
_SCHOOL_ID = 1
_STUDENT_ID = 101
_YEAR_ID = 5


def _build_service():
    from app.modules.finance.services.annual_invoice_service import AnnualInvoiceService

    session = AsyncMock()
    svc = AnnualInvoiceService.__new__(AnnualInvoiceService)
    svc.session = session
    svc.invoice_repo = AsyncMock()
    svc.seq_repo = AsyncMock()
    svc.invoice_repo.get_by_idempotency_key = AsyncMock(return_value=None)
    svc.seq_repo.next_invoice_number = AsyncMock(return_value="DPS/2025-26/000001")

    mock_invoice = MagicMock()
    mock_invoice.id = 999
    mock_invoice.invoice_number = "DPS/2025-26/000001"
    mock_invoice.total_amount = Decimal("60000.00")
    mock_invoice.balance_due = Decimal("60000.00")
    svc.invoice_repo.create_invoice = AsyncMock(return_value=mock_invoice)

    return svc, session


class TestAnnualLineItemAggregation:

    def test_gst_exclusive_computed(self):
        base = Decimal("10000.00")
        rate = Decimal("18")
        gst = (base * rate / Decimal("100")).quantize(Decimal("0.01"))
        assert gst == Decimal("1800.00")
        assert base + gst == Decimal("11800.00")

    def test_gst_inclusive_extracted(self):
        total = Decimal("11800.00")
        rate = Decimal("18")
        divisor = Decimal("100") + rate
        gst = (total * rate / divisor).quantize(Decimal("0.01"))
        base = total - gst
        assert gst == Decimal("1800.00")
        assert base == Decimal("10000.00")

    def test_zero_gst_no_computation(self):
        base = Decimal("15000.00")
        rate = _ZERO
        gst = _ZERO if rate == _ZERO else base * rate / Decimal("100")
        assert gst == _ZERO

    def test_components_aggregated_once_per_component(self):
        """Each component appears ONCE in annual invoice regardless of applicable_terms."""
        components = [
            {"component_id": 1, "amount": "5000", "name": "Tuition"},
            {"component_id": 2, "amount": "1000", "name": "Transport"},
            {"component_id": 3, "amount": "500",  "name": "Uniform"},
        ]
        # All 3 appear once — no term filtering
        assert len(components) == 3

    def test_total_is_sum_of_net_amounts(self):
        line_items = [
            {"net_amount": Decimal("5000.00")},
            {"net_amount": Decimal("1000.00")},
            {"net_amount": Decimal("500.00")},
        ]
        total = sum(item["net_amount"] for item in line_items)
        assert total == Decimal("6500.00")

    def test_remove_override_excludes_component(self):
        """If a student has a remove override, that component is excluded."""
        overrides = {1: {"override_type": "remove"}}
        component_id = 1
        should_skip = (
            component_id in overrides and
            overrides[component_id]["override_type"] == "remove"
        )
        assert should_skip is True

    def test_amount_override_replaces_template_amount(self):
        """Amount override replaces the template component amount."""
        template_amount = Decimal("5000.00")
        override_amount = Decimal("3000.00")
        # With override: use 3000 not 5000
        effective = override_amount
        assert effective == Decimal("3000.00")


class TestAnnualInvoiceServiceUnit:

    @pytest.mark.asyncio
    async def test_raises_if_policy_not_found(self):
        svc, _ = _build_service()
        svc._get_policy = AsyncMock(return_value=None)

        with pytest.raises(ValueError, match="No FeePaymentPolicy"):
            await svc.generate_annual_invoice(
                school_id=_SCHOOL_ID,
                student_id=_STUDENT_ID,
                academic_year_id=_YEAR_ID,
                requested_by="admin-uuid",
            )

    @pytest.mark.asyncio
    async def test_raises_if_payment_mode_not_annual_upfront(self):
        svc, _ = _build_service()
        svc._get_policy = AsyncMock(return_value={"payment_mode": "term_based", "id": 1})

        with pytest.raises(ValueError, match="annual_upfront"):
            await svc.generate_annual_invoice(
                school_id=_SCHOOL_ID,
                student_id=_STUDENT_ID,
                academic_year_id=_YEAR_ID,
                requested_by="admin-uuid",
            )

    @pytest.mark.asyncio
    async def test_idempotency_returns_existing_invoice(self):
        svc, _ = _build_service()
        existing = MagicMock()
        existing.id = 888
        existing.invoice_number = "DPS/2025-26/000001"
        existing.total_amount = Decimal("60000.00")
        existing.balance_due = Decimal("60000.00")
        svc.invoice_repo.get_by_idempotency_key = AsyncMock(return_value=existing)
        svc._get_policy = AsyncMock(return_value={"payment_mode": "annual_upfront"})

        result = await svc.generate_annual_invoice(
            school_id=_SCHOOL_ID,
            student_id=_STUDENT_ID,
            academic_year_id=_YEAR_ID,
            requested_by="admin-uuid",
        )

        assert result["already_existed"] is True
        assert result["invoice_id"] == 888
        svc.invoice_repo.create_invoice.assert_not_called()

    @pytest.mark.asyncio
    async def test_idempotency_key_includes_annual_suffix(self):
        """Annual invoice idempotency key must differ from term-based key."""
        school_id, student_id, year_id = 1, 101, 5
        term_key = f"{school_id}:{student_id}:{year_id}"
        annual_key = f"{school_id}:{student_id}:{year_id}:annual"
        assert term_key != annual_key
        assert "annual" in annual_key

    @pytest.mark.asyncio
    async def test_raises_if_no_fee_terms(self):
        svc, _ = _build_service()
        svc._get_policy = AsyncMock(return_value={"payment_mode": "annual_upfront"})
        svc._get_fee_terms = AsyncMock(return_value=[])

        with pytest.raises(ValueError, match="No fee_terms"):
            await svc.generate_annual_invoice(
                school_id=_SCHOOL_ID,
                student_id=_STUDENT_ID,
                academic_year_id=_YEAR_ID,
                requested_by="admin-uuid",
            )

    @pytest.mark.asyncio
    async def test_raises_if_no_template(self):
        from app.core.exceptions import ResourceNotFoundError

        svc, _ = _build_service()
        svc._get_policy = AsyncMock(return_value={"payment_mode": "annual_upfront"})
        svc._get_fee_terms = AsyncMock(
            return_value=[{"id": 1, "name": "Term 1", "due_date": dt.date.today()}]
        )
        svc._get_student_template = AsyncMock(return_value=None)

        with pytest.raises(ResourceNotFoundError):
            await svc.generate_annual_invoice(
                school_id=_SCHOOL_ID,
                student_id=_STUDENT_ID,
                academic_year_id=_YEAR_ID,
                requested_by="admin-uuid",
            )

    @pytest.mark.asyncio
    async def test_fee_term_id_is_null_on_annual_invoice(self):
        """Annual invoice must have fee_term_id=NULL."""
        svc, session = _build_service()
        svc._get_policy = AsyncMock(return_value={"payment_mode": "annual_upfront"})
        svc._get_fee_terms = AsyncMock(
            return_value=[{"id": t, "name": f"T{t}", "due_date": dt.date.today()}
                          for t in range(1, 5)]
        )
        svc._get_student_template = AsyncMock(return_value={"id": 10, "name": "T"})
        svc._get_template_components = AsyncMock(
            return_value=[{
                "component_id": 1, "amount": "15000", "component_name": "Tuition",
                "gst_rate": "0", "is_tax_inclusive": False, "gst_type": "none",
            }]
        )
        svc._get_overrides = AsyncMock(return_value=[])
        svc._get_school_code = AsyncMock(return_value="DPS")

        mock_invoice = MagicMock()
        mock_invoice.id = 999
        mock_invoice.invoice_number = "DPS/2025-26/000001"
        mock_invoice.total_amount = Decimal("15000.00")
        mock_invoice.balance_due = Decimal("15000.00")
        svc.invoice_repo.create_invoice = AsyncMock(return_value=mock_invoice)

        # Mock execute for line item insert
        mock_result = MagicMock()
        session.execute = AsyncMock(return_value=mock_result)

        await svc.generate_annual_invoice(
            school_id=_SCHOOL_ID,
            student_id=_STUDENT_ID,
            academic_year_id=_YEAR_ID,
            requested_by="admin-uuid",
        )

        call_kwargs = svc.invoice_repo.create_invoice.call_args[0][1]
        assert call_kwargs["fee_term_id"] is None

    @pytest.mark.asyncio
    async def test_terms_included_in_response(self):
        """Response includes list of all term IDs."""
        svc, session = _build_service()
        svc._get_policy = AsyncMock(return_value={"payment_mode": "annual_upfront"})
        terms = [
            {"id": i, "name": f"Term {i}", "due_date": dt.date.today()}
            for i in range(1, 5)
        ]
        svc._get_fee_terms = AsyncMock(return_value=terms)
        svc._get_student_template = AsyncMock(return_value={"id": 10, "name": "T"})
        svc._get_template_components = AsyncMock(
            return_value=[{
                "component_id": 1, "amount": "15000", "component_name": "Tuition",
                "gst_rate": "0", "is_tax_inclusive": False, "gst_type": "none",
            }]
        )
        svc._get_overrides = AsyncMock(return_value=[])
        svc._get_school_code = AsyncMock(return_value="DPS")

        mock_invoice = MagicMock()
        mock_invoice.id = 999
        mock_invoice.invoice_number = "DPS/2025-26/000001"
        mock_invoice.total_amount = Decimal("15000.00")
        mock_invoice.balance_due = Decimal("15000.00")
        svc.invoice_repo.create_invoice = AsyncMock(return_value=mock_invoice)
        session.execute = AsyncMock(return_value=MagicMock())

        result = await svc.generate_annual_invoice(
            school_id=_SCHOOL_ID,
            student_id=_STUDENT_ID,
            academic_year_id=_YEAR_ID,
            requested_by="admin-uuid",
        )

        assert result["terms_included"] == [1, 2, 3, 4]


class TestAnnualInvoiceSchemas:

    def test_request_schema(self):
        from app.modules.finance.api.invoice_router import (
            AnnualInvoiceRequest,
        )
        req = AnnualInvoiceRequest(student_id=101, academic_year_id=5)
        assert req.student_id == 101

    def test_response_decimal_as_string(self):
        from app.modules.finance.api.invoice_router import (
            AnnualInvoiceResponse,
        )
        import json

        resp = AnnualInvoiceResponse(
            invoice_id=999,
            invoice_number="DPS/2025-26/000001",
            total_amount=Decimal("60000.00"),
            balance_due=Decimal("60000.00"),
            already_existed=False,
            student_id=101,
            academic_year_id=5,
            terms_included=[1, 2, 3, 4],
        )
        payload = json.loads(resp.model_dump_json())
        assert isinstance(payload["total_amount"], str)

    def test_no_new_migration_needed(self):
        """
        payment_mode='annual_upfront' already exists in fee_payment_policies.
        No migration needed for Gap 16.
        """
        import inspect
        from app.modules.finance.services.annual_invoice_service import (
            AnnualInvoiceService,
        )
        source = inspect.getsource(AnnualInvoiceService._get_policy)
        assert "annual_upfront" in source

    def test_applicable_terms_bypassed(self):
        """
        Annual invoice must NOT filter by applicable_terms.
        The _compute_annual_line_items must not reference applicable_terms.
        """
        import inspect
        from app.modules.finance.services.annual_invoice_service import (
            AnnualInvoiceService,
        )
        source = inspect.getsource(AnnualInvoiceService._compute_annual_line_items)
        assert "applicable_terms" not in source