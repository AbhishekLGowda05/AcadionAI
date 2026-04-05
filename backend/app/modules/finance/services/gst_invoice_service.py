"""
Finance Module — GST Invoice Service (Gap 11)
==============================================
Gap 11: GST-Compliant Invoice Format

Builds the structured Tax Invoice response required for GST-registered schools.

A GST Tax Invoice must show:
    - School GSTIN, registered name, place of supply
    - School PAN
    - Per-line HSN/SAC code
    - CGST + SGST split (intra-state) OR IGST (inter-state)
    - Total taxable value, total CGST, total SGST, total IGST

School GST data source:
    schools.configuration JSONB keys:
        'gstin'              — e.g. "29AAAAA0000A1Z5"
        'pan'                — e.g. "AAAAA0000A"
        'gst_registered_name' — e.g. "Delhi Public School Trust"
        'place_of_supply'    — e.g. "Karnataka" (State name or state code)

Real DB columns used (confirmed from database.txt):
    invoice_items: id, invoice_id, component_id, description, amount,
                   component_name_snapshot,
                   + Gap 11 additions: hsn_sac_code, gst_type,
                     cgst_amount, sgst_amount, igst_amount

    invoices: id, school_id, student_id, invoice_number, total_amount,
              amount_paid, status, academic_year_id, fee_term_id

GST applicability:
    If school has no GSTIN configured → return non_gst_invoice flag.
    If invoice has no GST line items → total tax = 0.
    Always returns the structured response — consumers decide how to render.

Invariants:
    - school_id always from JWT
    - All amounts Decimal, never float
    - Read-only service — no DB writes, no commit
"""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import TYPE_CHECKING, Any

from sqlalchemy import text

from app.core.exceptions import ResourceNotFoundError
from app.core.logging import get_logger

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = get_logger(__name__)

_ZERO = Decimal("0.00")
_TWO_DP = Decimal("0.01")


class GSTInvoiceService:
    """
    Read-only service: assembles the GST Tax Invoice data structure.
    No DB writes. No commit.
    """

    def __init__(self, session: "AsyncSession") -> None:
        self.session = session

    async def get_tax_invoice(
        self,
        invoice_id: int,
        school_id: int,
    ) -> dict:
        """
        Build the complete GST Tax Invoice data for an invoice.

        Returns a dict with:
            school_gst_info:  GSTIN, PAN, registered name, place of supply
            invoice_header:   invoice_number, date, student info
            line_items:       per-line taxable value, HSN, CGST, SGST, IGST
            totals:           subtotal, total_cgst, total_sgst, total_igst,
                              total_tax, grand_total
            is_gst_applicable: False if school has no GSTIN
            gst_type_used:    'cgst_sgst' | 'igst' | 'mixed' | 'none'

        Raises:
            ResourceNotFoundError: Invoice not found in this school.
        """
        # ── Load invoice header ───────────────────────────────────────────────
        invoice = await self._load_invoice(invoice_id, school_id)
        if invoice is None:
            raise ResourceNotFoundError("Invoice", str(invoice_id))

        # ── Load school GST configuration ─────────────────────────────────────
        school_gst = await self._load_school_gst_info(school_id)

        # ── Load invoice line items with GST columns ──────────────────────────
        items = await self._load_invoice_items(invoice_id)

        # ── Build per-line GST breakdown ──────────────────────────────────────
        line_items = self._build_line_items(items)

        # ── Compute totals ────────────────────────────────────────────────────
        totals = self._compute_totals(line_items)

        # ── Determine GST type used across the invoice ────────────────────────
        gst_types_used = {
            item["gst_type"]
            for item in line_items
            if item["gst_type"] and item["gst_type"] != "none"
        }
        if len(gst_types_used) == 0:
            gst_type_used = "none"
        elif len(gst_types_used) == 1:
            gst_type_used = gst_types_used.pop()
        else:
            gst_type_used = "mixed"   # unusual but possible

        is_gst_applicable = bool(school_gst.get("gstin"))

        return {
            "invoice_id": invoice_id,
            "school_id": school_id,
            "is_gst_applicable": is_gst_applicable,
            "gst_type_used": gst_type_used,
            "school_gst_info": school_gst,
            "invoice_header": {
                "invoice_number": invoice["invoice_number"],
                "invoice_date": str(invoice["created_at"].date())
                    if invoice.get("created_at") else None,
                "student_id": invoice["student_id"],
                "academic_year_id": invoice["academic_year_id"],
                "fee_term_id": invoice["fee_term_id"],
                "status": invoice["status"],
                "total_amount": Decimal(str(invoice["total_amount"])),
                "amount_paid": Decimal(str(invoice["amount_paid"] or "0")),
                "balance_due": Decimal(str(invoice["balance_due"] or "0")),
            },
            "line_items": line_items,
            "totals": totals,
        }

    # =========================================================================
    # Private helpers
    # =========================================================================

    async def _load_invoice(
        self,
        invoice_id: int,
        school_id: int,
    ) -> dict | None:
        result = await self.session.execute(
            text(
                """
                SELECT
                    id,
                    school_id,
                    student_id,
                    invoice_number,
                    academic_year_id,
                    fee_term_id,
                    total_amount,
                    amount_paid,
                    balance_due,
                    status,
                    created_at
                FROM invoices
                WHERE id        = :invoice_id
                  AND school_id = :school_id
                """
            ),
            {"invoice_id": invoice_id, "school_id": school_id},
        )
        row = result.mappings().one_or_none()
        return dict(row) if row else None

    async def _load_school_gst_info(self, school_id: int) -> dict:
        """
        Extracts GST fields from schools.configuration JSONB.
        Returns empty strings for missing fields (non-GST school).
        """
        result = await self.session.execute(
            text(
                """
                SELECT
                    configuration->>'gstin'               AS gstin,
                    configuration->>'pan'                 AS pan,
                    configuration->>'gst_registered_name' AS gst_registered_name,
                    configuration->>'place_of_supply'     AS place_of_supply,
                    name                                  AS school_name
                FROM schools
                WHERE school_id = :school_id
                """
            ),
            {"school_id": school_id},
        )
        row = result.mappings().one_or_none()
        if row is None:
            return {}
        return {
            "gstin": row["gstin"] or "",
            "pan": row["pan"] or "",
            "gst_registered_name": row["gst_registered_name"] or row["school_name"] or "",
            "place_of_supply": row["place_of_supply"] or "",
            "school_name": row["school_name"] or "",
        }

    async def _load_invoice_items(self, invoice_id: int) -> list[dict]:
        """
        Load all invoice items with GST columns.
        Falls back gracefully if Gap 11 columns are NULL (pre-migration invoices).
        """
        result = await self.session.execute(
            text(
                """
                SELECT
                    id,
                    component_id,
                    description,
                    amount,
                    component_name_snapshot,
                    COALESCE(hsn_sac_code, '')           AS hsn_sac_code,
                    COALESCE(gst_type,    'none')         AS gst_type,
                    COALESCE(cgst_amount, 0.00)           AS cgst_amount,
                    COALESCE(sgst_amount, 0.00)           AS sgst_amount,
                    COALESCE(igst_amount, 0.00)           AS igst_amount
                FROM invoice_items
                WHERE invoice_id = :invoice_id
                ORDER BY id ASC
                """
            ),
            {"invoice_id": invoice_id},
        )
        return [dict(row) for row in result.mappings().all()]

    def _build_line_items(self, raw_items: list[dict]) -> list[dict]:
        """
        Transform raw DB rows into structured GST line items.

        For each line:
            taxable_value = amount - cgst_amount - sgst_amount - igst_amount
            (i.e. the base amount before tax, for GST-inclusive items)
        """
        result = []
        for item in raw_items:
            amount = Decimal(str(item["amount"]))
            cgst = Decimal(str(item["cgst_amount"]))
            sgst = Decimal(str(item["sgst_amount"]))
            igst = Decimal(str(item["igst_amount"]))
            total_tax = cgst + sgst + igst

            # Taxable value (pre-tax base)
            taxable_value = (amount - total_tax).quantize(
                _TWO_DP, rounding=ROUND_HALF_UP
            )

            result.append({
                "item_id": item["id"],
                "component_id": item["component_id"],
                "description": item["description"] or item["component_name_snapshot"] or "",
                "hsn_sac_code": item["hsn_sac_code"],
                "gst_type": item["gst_type"],
                "taxable_value": taxable_value,
                "cgst_amount": cgst,
                "sgst_amount": sgst,
                "igst_amount": igst,
                "total_tax": total_tax,
                "line_total": amount,
            })
        return result

    def _compute_totals(self, line_items: list[dict]) -> dict:
        """Aggregate totals across all line items."""
        total_taxable = sum(
            item["taxable_value"] for item in line_items
        )
        total_cgst = sum(item["cgst_amount"] for item in line_items)
        total_sgst = sum(item["sgst_amount"] for item in line_items)
        total_igst = sum(item["igst_amount"] for item in line_items)
        total_tax = total_cgst + total_sgst + total_igst
        grand_total = sum(item["line_total"] for item in line_items)

        return {
            "total_taxable_value": total_taxable.quantize(_TWO_DP),
            "total_cgst": total_cgst.quantize(_TWO_DP),
            "total_sgst": total_sgst.quantize(_TWO_DP),
            "total_igst": total_igst.quantize(_TWO_DP),
            "total_tax": total_tax.quantize(_TWO_DP),
            "grand_total": grand_total.quantize(_TWO_DP),
        }