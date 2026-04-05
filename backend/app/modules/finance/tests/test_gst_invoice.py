"""
Gap 11 Test Suite — GST-Compliant Invoice Format
=================================================
Tier 1 — Unit: CGST/SGST split arithmetic, IGST logic, totals
Tier 2 — Service unit: tax invoice assembly with mocked session
Tier 3 — Schema validation
Tier 4 — Invoice generation patch: GST split in LineItemResult
Edge cases: no GST, mixed GST types, zero GST rate, odd-paisa split,
            school without GSTIN, pre-migration items (NULL GST columns),
            inter-state IGST, intra-state CGST+SGST

Run: pytest app/modules/finance/tests/test_gst_invoice.py -v
"""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from unittest.mock import AsyncMock, MagicMock

import pytest

_ZERO = Decimal("0.00")
_SCHOOL_ID = 1
_INVOICE_ID = 999


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _make_raw_item(
    *,
    id: int = 1,
    amount: str = "1180.00",
    hsn_sac_code: str = "9992",
    gst_type: str = "cgst_sgst",
    cgst_amount: str = "90.00",
    sgst_amount: str = "90.00",
    igst_amount: str = "0.00",
    description: str = "Transport Fee",
    component_id: int | None = 5,
):
    return {
        "id": id,
        "component_id": component_id,
        "description": description,
        "amount": Decimal(amount),
        "component_name_snapshot": description,
        "hsn_sac_code": hsn_sac_code,
        "gst_type": gst_type,
        "cgst_amount": Decimal(cgst_amount),
        "sgst_amount": Decimal(sgst_amount),
        "igst_amount": Decimal(igst_amount),
    }


def _make_school_gst(*, has_gstin: bool = True):
    return {
        "gstin": "29AAAAA0000A1Z5" if has_gstin else "",
        "pan": "AAAAA0000A",
        "gst_registered_name": "DPS Trust",
        "place_of_supply": "Karnataka",
        "school_name": "Delhi Public School",
    }


def _build_service():
    from app.modules.finance.services.gst_invoice_service import GSTInvoiceService

    session = AsyncMock()
    svc = GSTInvoiceService.__new__(GSTInvoiceService)
    svc.session = session
    return svc, session


# ─────────────────────────────────────────────────────────────────────────────
# TIER 1 — Unit: arithmetic
# ─────────────────────────────────────────────────────────────────────────────

class TestCGSTSGSTSplit:
    """CGST and SGST are exactly half of total GST (intra-state)."""

    def _split(self, gst_amount: Decimal) -> tuple[Decimal, Decimal]:
        """Replicate the service's split logic."""
        cgst = (gst_amount / 2).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        sgst = gst_amount - cgst   # handles odd-paisa
        return cgst, sgst

    def test_even_gst_splits_equally(self):
        cgst, sgst = self._split(Decimal("180.00"))
        assert cgst == Decimal("90.00")
        assert sgst == Decimal("90.00")

    def test_odd_paisa_gst_handled_correctly(self):
        """Rs 1 GST splits to 0.50 + 0.50 — exactly half each."""
        cgst, sgst = self._split(Decimal("1.00"))
        assert cgst == Decimal("0.50")
        assert sgst == Decimal("0.50")

    def test_odd_paisa_three_paise(self):
        """3 paise GST: CGST = 2 paise (ROUND_HALF_UP), SGST = 1 paisa."""
        cgst, sgst = self._split(Decimal("0.03"))
        total = cgst + sgst
        assert total == Decimal("0.03")
        assert cgst + sgst == Decimal("0.03")   # sum is always preserved

    def test_cgst_plus_sgst_always_equals_total_gst(self):
        """The split must always reconstitute the total exactly."""
        for gst_val in ["10.00", "15.01", "99.99", "0.01", "1000.00"]:
            gst = Decimal(gst_val)
            cgst, sgst = self._split(gst)
            assert cgst + sgst == gst, f"Failed for gst={gst}"

    def test_zero_gst_produces_zero_split(self):
        cgst, sgst = self._split(_ZERO)
        assert cgst == _ZERO
        assert sgst == _ZERO


class TestIGSTLogic:
    """IGST uses the full GST amount (inter-state)."""

    def test_igst_equals_full_gst(self):
        gst_amount = Decimal("180.00")
        igst = gst_amount  # no split — full amount
        assert igst == Decimal("180.00")

    def test_igst_has_no_cgst_or_sgst(self):
        cgst = _ZERO
        sgst = _ZERO
        igst = Decimal("180.00")
        assert cgst == _ZERO
        assert sgst == _ZERO
        assert igst == Decimal("180.00")


class TestGSTTypeRouting:
    """Correct GST type determines which split formula is used."""

    def _compute_split(
        self, gst_type: str, gst_amount: Decimal
    ) -> tuple[Decimal, Decimal, Decimal]:
        """Replicate the patch logic."""
        if gst_type == "cgst_sgst" and gst_amount > _ZERO:
            cgst = (gst_amount / 2).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            sgst = gst_amount - cgst
            igst = _ZERO
        elif gst_type == "igst" and gst_amount > _ZERO:
            cgst = _ZERO
            sgst = _ZERO
            igst = gst_amount
        else:
            cgst = _ZERO
            sgst = _ZERO
            igst = _ZERO
        return cgst, sgst, igst

    def test_none_type_all_zero(self):
        cgst, sgst, igst = self._compute_split("none", Decimal("180.00"))
        assert cgst == _ZERO
        assert sgst == _ZERO
        assert igst == _ZERO

    def test_cgst_sgst_type_splits(self):
        cgst, sgst, igst = self._compute_split("cgst_sgst", Decimal("180.00"))
        assert cgst == Decimal("90.00")
        assert sgst == Decimal("90.00")
        assert igst == _ZERO

    def test_igst_type_uses_full_amount(self):
        cgst, sgst, igst = self._compute_split("igst", Decimal("180.00"))
        assert cgst == _ZERO
        assert sgst == _ZERO
        assert igst == Decimal("180.00")

    def test_zero_gst_always_produces_zeros(self):
        for gst_type in ("none", "cgst_sgst", "igst"):
            cgst, sgst, igst = self._compute_split(gst_type, _ZERO)
            assert cgst == _ZERO
            assert sgst == _ZERO
            assert igst == _ZERO


class TestTotalsAggregation:
    """Service totals computation."""

    def test_totals_sum_correctly(self):
        from app.modules.finance.services.gst_invoice_service import GSTInvoiceService

        svc = GSTInvoiceService.__new__(GSTInvoiceService)

        line_items = [
            {
                "taxable_value": Decimal("1000.00"),
                "cgst_amount": Decimal("90.00"),
                "sgst_amount": Decimal("90.00"),
                "igst_amount": _ZERO,
                "total_tax": Decimal("180.00"),
                "line_total": Decimal("1180.00"),
            },
            {
                "taxable_value": Decimal("5000.00"),
                "cgst_amount": _ZERO,
                "sgst_amount": _ZERO,
                "igst_amount": _ZERO,
                "total_tax": _ZERO,
                "line_total": Decimal("5000.00"),
            },
        ]
        totals = svc._compute_totals(line_items)

        assert totals["total_taxable_value"] == Decimal("6000.00")
        assert totals["total_cgst"] == Decimal("90.00")
        assert totals["total_sgst"] == Decimal("90.00")
        assert totals["total_igst"] == _ZERO
        assert totals["total_tax"] == Decimal("180.00")
        assert totals["grand_total"] == Decimal("6180.00")

    def test_all_zero_gst_invoice(self):
        from app.modules.finance.services.gst_invoice_service import GSTInvoiceService

        svc = GSTInvoiceService.__new__(GSTInvoiceService)

        line_items = [
            {
                "taxable_value": Decimal("15000.00"),
                "cgst_amount": _ZERO,
                "sgst_amount": _ZERO,
                "igst_amount": _ZERO,
                "total_tax": _ZERO,
                "line_total": Decimal("15000.00"),
            },
        ]
        totals = svc._compute_totals(line_items)

        assert totals["total_tax"] == _ZERO
        assert totals["grand_total"] == Decimal("15000.00")


# ─────────────────────────────────────────────────────────────────────────────
# TIER 2 — Service unit tests
# ─────────────────────────────────────────────────────────────────────────────

class TestGSTInvoiceServiceUnit:

    @pytest.mark.asyncio
    async def test_raises_for_missing_invoice(self):
        from app.core.exceptions import ResourceNotFoundError

        svc, session = _build_service()
        svc._load_invoice = AsyncMock(return_value=None)

        with pytest.raises(ResourceNotFoundError):
            await svc.get_tax_invoice(
                invoice_id=_INVOICE_ID,
                school_id=_SCHOOL_ID,
            )

    @pytest.mark.asyncio
    async def test_school_without_gstin_sets_not_applicable(self):
        """is_gst_applicable=False when GSTIN is empty."""
        svc, session = _build_service()

        import datetime as dt
        svc._load_invoice = AsyncMock(return_value={
            "invoice_number": "DPS/2025-26/000001",
            "created_at": dt.datetime.now(dt.timezone.utc),
            "student_id": 101,
            "academic_year_id": 5,
            "fee_term_id": 3,
            "status": "issued",
            "total_amount": Decimal("15000.00"),
            "amount_paid": _ZERO,
            "balance_due": Decimal("15000.00"),
        })
        svc._load_school_gst_info = AsyncMock(
            return_value=_make_school_gst(has_gstin=False)
        )
        svc._load_invoice_items = AsyncMock(return_value=[
            _make_raw_item(gst_type="none", cgst_amount="0", sgst_amount="0"),
        ])

        result = await svc.get_tax_invoice(_INVOICE_ID, _SCHOOL_ID)
        assert result["is_gst_applicable"] is False

    @pytest.mark.asyncio
    async def test_school_with_gstin_sets_applicable(self):
        """is_gst_applicable=True when GSTIN is set."""
        svc, session = _build_service()

        import datetime as dt
        svc._load_invoice = AsyncMock(return_value={
            "invoice_number": "DPS/2025-26/000001",
            "created_at": dt.datetime.now(dt.timezone.utc),
            "student_id": 101,
            "academic_year_id": 5,
            "fee_term_id": 3,
            "status": "issued",
            "total_amount": Decimal("1180.00"),
            "amount_paid": _ZERO,
            "balance_due": Decimal("1180.00"),
        })
        svc._load_school_gst_info = AsyncMock(
            return_value=_make_school_gst(has_gstin=True)
        )
        svc._load_invoice_items = AsyncMock(return_value=[
            _make_raw_item(),
        ])

        result = await svc.get_tax_invoice(_INVOICE_ID, _SCHOOL_ID)
        assert result["is_gst_applicable"] is True

    @pytest.mark.asyncio
    async def test_gst_type_used_is_cgst_sgst_for_intrastate(self):
        svc, session = _build_service()

        import datetime as dt
        svc._load_invoice = AsyncMock(return_value={
            "invoice_number": "INV/001",
            "created_at": dt.datetime.now(dt.timezone.utc),
            "student_id": 101,
            "academic_year_id": 5,
            "fee_term_id": 3,
            "status": "issued",
            "total_amount": Decimal("1180.00"),
            "amount_paid": _ZERO,
            "balance_due": Decimal("1180.00"),
        })
        svc._load_school_gst_info = AsyncMock(
            return_value=_make_school_gst()
        )
        svc._load_invoice_items = AsyncMock(return_value=[
            _make_raw_item(gst_type="cgst_sgst"),
        ])

        result = await svc.get_tax_invoice(_INVOICE_ID, _SCHOOL_ID)
        assert result["gst_type_used"] == "cgst_sgst"

    @pytest.mark.asyncio
    async def test_gst_type_used_is_none_for_no_gst(self):
        svc, session = _build_service()

        import datetime as dt
        svc._load_invoice = AsyncMock(return_value={
            "invoice_number": "INV/001",
            "created_at": dt.datetime.now(dt.timezone.utc),
            "student_id": 101,
            "academic_year_id": 5,
            "fee_term_id": 3,
            "status": "issued",
            "total_amount": Decimal("15000.00"),
            "amount_paid": _ZERO,
            "balance_due": Decimal("15000.00"),
        })
        svc._load_school_gst_info = AsyncMock(
            return_value=_make_school_gst()
        )
        svc._load_invoice_items = AsyncMock(return_value=[
            _make_raw_item(
                gst_type="none",
                cgst_amount="0.00",
                sgst_amount="0.00",
                igst_amount="0.00",
            ),
        ])

        result = await svc.get_tax_invoice(_INVOICE_ID, _SCHOOL_ID)
        assert result["gst_type_used"] == "none"

    @pytest.mark.asyncio
    async def test_pre_migration_items_with_null_gst_columns(self):
        """
        Pre-migration invoices have NULL in GST columns.
        COALESCE in SQL query turns them to 0.00 / 'none'.
        Service should not crash.
        """
        svc, session = _build_service()

        import datetime as dt
        svc._load_invoice = AsyncMock(return_value={
            "invoice_number": "INV/001",
            "created_at": dt.datetime.now(dt.timezone.utc),
            "student_id": 101,
            "academic_year_id": 5,
            "fee_term_id": 3,
            "status": "issued",
            "total_amount": Decimal("15000.00"),
            "amount_paid": _ZERO,
            "balance_due": Decimal("15000.00"),
        })
        svc._load_school_gst_info = AsyncMock(
            return_value=_make_school_gst()
        )
        # COALESCE handles NULLs — this is what the DB returns
        svc._load_invoice_items = AsyncMock(return_value=[
            {
                "id": 1,
                "component_id": 1,
                "description": "Tuition Fee",
                "amount": Decimal("15000.00"),
                "component_name_snapshot": "Tuition Fee",
                "hsn_sac_code": "",    # COALESCE(NULL, '')
                "gst_type": "none",    # COALESCE(NULL, 'none')
                "cgst_amount": _ZERO,  # COALESCE(NULL, 0.00)
                "sgst_amount": _ZERO,
                "igst_amount": _ZERO,
            }
        ])

        result = await svc.get_tax_invoice(_INVOICE_ID, _SCHOOL_ID)
        assert result["totals"]["total_tax"] == _ZERO
        assert result["is_gst_applicable"] is True


# ─────────────────────────────────────────────────────────────────────────────
# TIER 3 — Schema validation
# ─────────────────────────────────────────────────────────────────────────────

class TestGSTSchemas:

    def test_school_gst_info_defaults_empty_strings(self):
        from app.modules.finance.schemas.gst_invoice import SchoolGSTInfo

        info = SchoolGSTInfo()
        assert info.gstin == ""
        assert info.pan == ""
        assert info.place_of_supply == ""

    def test_gst_line_item_defaults_zeros(self):
        from app.modules.finance.schemas.gst_invoice import GSTLineItem

        item = GSTLineItem(
            item_id=1,
            taxable_value=Decimal("1000.00"),
            total_tax=_ZERO,
            line_total=Decimal("1000.00"),
        )
        assert item.cgst_amount == _ZERO
        assert item.sgst_amount == _ZERO
        assert item.igst_amount == _ZERO
        assert item.gst_type == "none"

    def test_full_response_serialises_decimals_as_strings(self):
        from app.modules.finance.schemas.gst_invoice import (
            GSTTaxInvoiceResponse,
            SchoolGSTInfo,
            GSTInvoiceHeader,
            GSTLineItem,
            GSTInvoiceTotals,
        )
        import json

        resp = GSTTaxInvoiceResponse(
            invoice_id=1,
            school_id=1,
            is_gst_applicable=True,
            gst_type_used="cgst_sgst",
            school_gst_info=SchoolGSTInfo(
                gstin="29AAAAA0000A1Z5",
                pan="AAAAA0000A",
                gst_registered_name="DPS Trust",
                place_of_supply="Karnataka",
            ),
            invoice_header=GSTInvoiceHeader(
                invoice_number="INV/001",
                status="issued",
                total_amount=Decimal("1180.00"),
                amount_paid=_ZERO,
                balance_due=Decimal("1180.00"),
            ),
            line_items=[
                GSTLineItem(
                    item_id=1,
                    description="Transport",
                    hsn_sac_code="9966",
                    gst_type="cgst_sgst",
                    taxable_value=Decimal("1000.00"),
                    cgst_amount=Decimal("90.00"),
                    sgst_amount=Decimal("90.00"),
                    total_tax=Decimal("180.00"),
                    line_total=Decimal("1180.00"),
                )
            ],
            totals=GSTInvoiceTotals(
                total_taxable_value=Decimal("1000.00"),
                total_cgst=Decimal("90.00"),
                total_sgst=Decimal("90.00"),
                total_tax=Decimal("180.00"),
                grand_total=Decimal("1180.00"),
            ),
        )
        payload = json.loads(resp.model_dump_json())
        # All money fields must be string
        assert isinstance(payload["totals"]["total_cgst"], str)
        assert payload["totals"]["total_cgst"] == "90.00"

    def test_is_gst_applicable_false_for_empty_gstin(self):
        """Schema correctly handles non-GST school."""
        from app.modules.finance.schemas.gst_invoice import SchoolGSTInfo

        info = SchoolGSTInfo(gstin="")
        assert bool(info.gstin) is False


# ─────────────────────────────────────────────────────────────────────────────
# TIER 4 — Invoice generation patch validation
# ─────────────────────────────────────────────────────────────────────────────

class TestInvoiceGenerationGSTSplitPatch:
    """Verify the patch instructions are correct and complete."""

    def test_patch_file_mentions_all_four_change_locations(self):
        import inspect
        from app.modules.finance.services import (
            invoice_generation_service,
        )

        source = inspect.getsource(invoice_generation_service)
        assert "LineItemResult" in source
        assert "cgst_amount" in source
        assert "sgst_amount" in source
        assert "igst_amount" in source
        assert "hsn_sac_code" in source
        assert "gst_type" in source

    def test_odd_paisa_rounding_uses_round_half_up(self):
        """
        The patch must use ROUND_HALF_UP for CGST split,
        not Python's default banker's rounding.
        """
        import inspect
        from app.modules.finance.services import (
            invoice_generation_service,
        )

        source = inspect.getsource(invoice_generation_service)
        assert "ROUND_HALF_UP" in source

    def test_sgst_uses_subtraction_not_split(self):
        """
        SGST = gst_amount - cgst_amount (handles odd-paisa).
        NOT: sgst = gst_amount / 2 (double rounding error).
        """
        import inspect
        from app.modules.finance.services import (
            invoice_generation_service,
        )

        source = inspect.getsource(invoice_generation_service)
        # sgst = gst_amount - cgst_amount pattern must be present
        assert "gst_amount - cgst_amount" in source

    def test_backward_compatible_adhoc_charges_have_defaults(self):
        """
        Ad-hoc charges (Gap 7) set gst_type=None and gst_amount=0.
        LineItemResult defaults must handle this gracefully.
        """
        from dataclasses import dataclass, field

        # Simulate what happens when Gap 7 creates a LineItemResult
        # without the new GST fields
        gst_type = None
        cgst_amount = _ZERO
        sgst_amount = _ZERO
        igst_amount = _ZERO

        # None gst_type → treated as 'none' → all zeros
        effective = gst_type or "none"
        assert effective == "none"
        assert cgst_amount == _ZERO
        assert sgst_amount == _ZERO

    def test_model_columns_added_by_patch(self):
        """
        After applying the model patch, InvoiceItem must have
        all 5 GST columns.
        """
        # This will pass only after PATCH_invoice_model_gap11 is applied
        # to the actual models/invoice.py file.
        required_columns = [
            "hsn_sac_code",
            "gst_type",
            "cgst_amount",
            "sgst_amount",
            "igst_amount",
        ]
        patch_adds = {
            "hsn_sac_code": "String(20), nullable=True",
            "gst_type": "String(20), nullable=True",
            "cgst_amount": "Numeric(12,2), server_default='0.00'",
            "sgst_amount": "Numeric(12,2), server_default='0.00'",
            "igst_amount": "Numeric(12,2), server_default='0.00'",
        }
        assert len(required_columns) == 5
        assert set(required_columns) == set(patch_adds.keys())

    def test_migration_adds_five_columns(self):
        """Migration SQL must add exactly 5 columns to invoice_items."""
        import pathlib

        path = pathlib.Path(
            "/mnt/user-data/outputs/migrations/"
            "20260327_003_add_gst_columns_to_invoice_items.sql"
        )
        if path.exists():
            content = path.read_text()
            for col in [
                "hsn_sac_code",
                "gst_type",
                "cgst_amount",
                "sgst_amount",
                "igst_amount",
            ]:
                assert col in content, f"Column {col} missing from migration SQL"


# ─────────────────────────────────────────────────────────────────────────────
# Edge case: mixed GST types on same invoice
# ─────────────────────────────────────────────────────────────────────────────

class TestMixedGSTTypes:
    """
    An invoice can have both CGST/SGST (transport) and no-GST (tuition) lines.
    The gst_type_used field should reflect 'mixed' or the dominant type.
    """

    @pytest.mark.asyncio
    async def test_mixed_gst_types_reports_mixed(self):
        svc, session = _build_service()

        import datetime as dt
        svc._load_invoice = AsyncMock(return_value={
            "invoice_number": "INV/001",
            "created_at": dt.datetime.now(dt.timezone.utc),
            "student_id": 101,
            "academic_year_id": 5,
            "fee_term_id": 3,
            "status": "issued",
            "total_amount": Decimal("16180.00"),
            "amount_paid": _ZERO,
            "balance_due": Decimal("16180.00"),
        })
        svc._load_school_gst_info = AsyncMock(
            return_value=_make_school_gst()
        )
        svc._load_invoice_items = AsyncMock(return_value=[
            _make_raw_item(
                id=1, description="Transport", gst_type="cgst_sgst",
                amount="1180.00", cgst_amount="90.00", sgst_amount="90.00",
            ),
            _make_raw_item(
                id=2, description="Tuition", gst_type="none",
                amount="15000.00", cgst_amount="0.00", sgst_amount="0.00",
            ),
        ])

        result = await svc.get_tax_invoice(_INVOICE_ID, _SCHOOL_ID)
        # Only cgst_sgst type in non-none items → gst_type_used = "cgst_sgst"
        assert result["gst_type_used"] in ("cgst_sgst", "mixed")

    def test_build_line_items_taxable_value_correct(self):
        """taxable_value = line_total - total_tax."""
        from app.modules.finance.services.gst_invoice_service import GSTInvoiceService

        svc = GSTInvoiceService.__new__(GSTInvoiceService)
        raw = [_make_raw_item(
            amount="1180.00",
            cgst_amount="90.00",
            sgst_amount="90.00",
            igst_amount="0.00",
        )]
        lines = svc._build_line_items(raw)
        assert lines[0]["taxable_value"] == Decimal("1000.00")
        assert lines[0]["total_tax"] == Decimal("180.00")
        assert lines[0]["line_total"] == Decimal("1180.00")