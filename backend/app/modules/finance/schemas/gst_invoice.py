"""
Finance Module — GST Invoice Schemas (Gap 11)
=============================================

SchoolGSTInfo          — GSTIN, PAN, registered name, place of supply
GSTLineItem            — Per-line HSN, taxable value, CGST, SGST, IGST
GSTInvoiceTotals       — Aggregated tax totals across invoice
GSTTaxInvoiceResponse  — Full Tax Invoice response for GET /invoices/{id}/tax-invoice

These schemas are read-only (no Create/Update variants).
They represent the Tax Invoice view of an existing invoice.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from pydantic import Field

from app.modules.finance.schemas.base import BaseSchema


class SchoolGSTInfo(BaseSchema):
    """GST registration info from schools.configuration JSONB."""
    gstin: str = Field(
        default="",
        description=(
            "GST Identification Number. Empty string if school is not GST-registered."
        ),
    )
    pan: str = Field(
        default="",
        description="School PAN number.",
    )
    gst_registered_name: str = Field(
        default="",
        description="Legal entity name as registered with GST authorities.",
    )
    place_of_supply: str = Field(
        default="",
        description=(
            "State name or 2-digit state code. "
            "Determines CGST+SGST (intra-state) vs IGST (inter-state)."
        ),
    )
    school_name: str = Field(default="")


class GSTLineItem(BaseSchema):
    """
    One line item in the GST Tax Invoice.

    For non-GST items (gst_type='none'):
        cgst_amount = sgst_amount = igst_amount = total_tax = 0.00
        taxable_value = line_total
    """
    item_id: int
    component_id: int | None = None
    description: str = ""
    hsn_sac_code: str = Field(
        default="",
        description=(
            "HSN (goods) or SAC (services) code. "
            "Required for GST-compliant Tax Invoice. "
            "Empty for non-GST components."
        ),
    )
    gst_type: str = Field(
        default="none",
        description="none | cgst_sgst | igst",
    )
    taxable_value: Decimal = Field(
        ...,
        description="Pre-tax base amount for this line.",
    )
    cgst_amount: Decimal = Field(
        default=Decimal("0.00"),
        description="Central GST — half of total GST for intra-state.",
    )
    sgst_amount: Decimal = Field(
        default=Decimal("0.00"),
        description="State GST — half of total GST for intra-state.",
    )
    igst_amount: Decimal = Field(
        default=Decimal("0.00"),
        description="Integrated GST — full GST for inter-state.",
    )
    total_tax: Decimal = Field(
        ...,
        description="Total GST on this line = cgst + sgst + igst.",
    )
    line_total: Decimal = Field(
        ...,
        description="Taxable value + total tax.",
    )


class GSTInvoiceTotals(BaseSchema):
    """Aggregated totals for the entire invoice."""
    total_taxable_value: Decimal = Field(
        ...,
        description="Sum of pre-tax amounts across all lines.",
    )
    total_cgst: Decimal = Field(default=Decimal("0.00"))
    total_sgst: Decimal = Field(default=Decimal("0.00"))
    total_igst: Decimal = Field(default=Decimal("0.00"))
    total_tax: Decimal = Field(
        ...,
        description="total_cgst + total_sgst + total_igst.",
    )
    grand_total: Decimal = Field(
        ...,
        description="Sum of all line_total values. Should equal invoice.total_amount.",
    )


class GSTInvoiceHeader(BaseSchema):
    """Invoice-level metadata for the Tax Invoice header."""
    invoice_number: str
    invoice_date: str | None = None
    student_id: int | None = None
    academic_year_id: int | None = None
    fee_term_id: int | None = None
    status: str
    total_amount: Decimal
    amount_paid: Decimal = Decimal("0.00")
    balance_due: Decimal = Decimal("0.00")


class GSTTaxInvoiceResponse(BaseSchema):
    """
    Full Tax Invoice response.

    Returned by GET /invoices/{invoice_id}/tax-invoice.

    Frontend uses this to render a GST-compliant Tax Invoice PDF or display.
    When is_gst_applicable=False, render as a plain fee receipt instead.
    """
    invoice_id: int
    school_id: int
    is_gst_applicable: bool = Field(
        ...,
        description=(
            "True when school has a GSTIN configured. "
            "False for non-GST-registered schools — render as plain receipt."
        ),
    )
    gst_type_used: str = Field(
        ...,
        description="Dominant GST type: 'cgst_sgst' | 'igst' | 'mixed' | 'none'.",
    )
    school_gst_info: SchoolGSTInfo
    invoice_header: GSTInvoiceHeader
    line_items: list[GSTLineItem]
    totals: GSTInvoiceTotals
