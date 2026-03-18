"""
Finance Module — Report Schemas
================================

Design philosophy (from architecture decisions):
    Filter schemas  — Query params accepted by each GET report endpoint.
    Summary shapes  — Lightweight aggregate response rows, NOT raw entity lists.
                      Reports are aggregates, not entity dumps.
                      Keeps API fast and avoids over-engineering.

Reports covered (8 total):
    1. fee_collection    — Payments received, filterable by term/component/channel/date
    2. outstanding       — Students with unpaid balances
    3. student_summary   — Full year fee position for one student (uses v_student_fee_summary)
    4. demand_summary    — Expected vs collected per term / component / class
    5. concession        — All discounts granted during the year
    6. tally_export      — Tally-compatible rows for the accountant (always xlsx)
    7. expense_voucher   — All expense vouchers with status
    8. late_fee          — Late fee log with applied / waived / pending breakdown

Pagination:
    List-type reports (fee_collection, outstanding, concession, late_fee, expense_voucher)
    use PaginatedResponse[RowSchema] with {total, limit, offset, items}.
    Summary reports (demand_summary, student_summary) return a single object or a flat list.

Export:
    export_format='json'  → typed response rows (default).
    export_format='xlsx'  → file download (routers set Content-Disposition header).
    export_format='csv'   → file download.
    Tally export default is 'xlsx'.

All filter fields are Optional with sensible defaults.
Monetary response fields are Decimal (serialised as str via BaseSchema).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import Field, model_validator

from app.modules.finance.enums import (
    ExpenseVoucherStatus,
    InvoiceStatus,
    LateFeeLogStatus,
    PaymentChannel,
    TallyVoucherType,
)
from app.modules.finance.schemas.base import BaseSchema


# ─────────────────────────────────────────────────────────────────────────────
# Shared type alias
# ─────────────────────────────────────────────────────────────────────────────

ExportFormat = Literal["json", "xlsx", "csv"]

MoneyDecimal = Annotated[
    Decimal,
    Field(ge=Decimal("0.00"), max_digits=12, decimal_places=2),
]


# ══════════════════════════════════════════════════════════════════════════════
# 1. Fee Collection Report
# ══════════════════════════════════════════════════════════════════════════════

class FeeCollectionReportFilter(BaseSchema):
    """
    Filters for the fee collection report.
    Returns PaginatedResponse[FeeCollectionReportRow] when export_format='json'.
    Returns xlsx/csv file download otherwise.
    """
    academic_year_id: int
    fee_term_id: int | None                = None
    component_id: int | None               = None
    class_id: int | None                   = None
    grade_level: int | None                = Field(None, ge=1, le=12)
    payment_channel: PaymentChannel | None = None
    date_from: dt.date | None              = None
    date_to: dt.date | None                = None
    tally_only: bool                       = Field(
        False,
        description="True = restrict to is_tally_reportable=True components only.",
    )
    export_format: ExportFormat            = "json"

    @model_validator(mode="after")
    def validate_date_range(self) -> "FeeCollectionReportFilter":
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise ValueError("date_from must be before date_to")
        return self


class FeeCollectionSummary(BaseSchema):
    """
    Lightweight aggregate header for the fee collection report.
    Returned alongside the paginated rows as a summary block.
    """
    total_collected: Decimal
    total_discount: Decimal
    total_gst: Decimal
    transaction_count: int
    date_from: dt.date | None
    date_to: dt.date | None


class FeeCollectionReportRow(BaseSchema):
    """One payment transaction row in the fee collection report."""
    payment_date: dt.date
    receipt_number: str | None
    student_name: str
    admission_number: str | None
    class_name: str
    component_name: str
    base_amount: Decimal
    gst_amount: Decimal
    discount_amount: Decimal
    net_amount: Decimal
    payment_channel: str | None
    method: str
    reference_number: str | None
    invoice_number: str
    tally_ledger: str | None
    is_tally_reportable: bool


# ══════════════════════════════════════════════════════════════════════════════
# 2. Outstanding Balance Report
# ══════════════════════════════════════════════════════════════════════════════

class OutstandingReportFilter(BaseSchema):
    academic_year_id: int
    fee_term_id: int | None       = None
    class_id: int | None          = None
    grade_level: int | None       = Field(None, ge=1, le=12)
    min_balance: Decimal | None   = Field(
        None, ge=Decimal("0"),
        max_digits=12, decimal_places=2,
        description="Only include students with balance_due >= this amount.",
    )
    status: InvoiceStatus | None  = None
    export_format: ExportFormat   = "json"


class OutstandingSummary(BaseSchema):
    """Aggregate header for the outstanding balance report."""
    total_outstanding: Decimal
    total_overdue: Decimal
    student_count: int
    invoice_count: int


class OutstandingReportRow(BaseSchema):
    """One overdue invoice in the outstanding balance report."""
    student_id: int
    student_name: str
    admission_number: str | None
    class_name: str
    invoice_number: str
    invoice_status: str
    issue_date: dt.date
    due_date: dt.date
    total_amount: Decimal
    amount_paid: Decimal
    balance_due: Decimal
    days_overdue: int
    late_fee_applied: Decimal
    fee_term_name: str | None


# ══════════════════════════════════════════════════════════════════════════════
# 3. Student Fee Summary  (single student, full year)
# ══════════════════════════════════════════════════════════════════════════════

class StudentFeeSummaryFilter(BaseSchema):
    """Filter for the student fee summary. student_id is a path param, not here."""
    academic_year_id: int


class StudentFeeSummaryResponse(BaseSchema):
    """
    Full-year fee position for a single student.
    Maps directly to v_student_fee_summary DB view.
    """
    student_id: int
    student_name: str | None
    admission_number: str | None
    class_name: str | None
    academic_year_id: int
    academic_year_name: str | None
    # Aggregates
    total_invoiced: Decimal    = Field(description="Sum of all invoice total_amounts this year")
    total_paid: Decimal        = Field(description="Sum of all payments recorded this year")
    total_outstanding: Decimal = Field(description="total_invoiced − total_paid")
    total_discount: Decimal    = Field(description="Sum of all discounts applied")
    total_late_fee: Decimal    = Field(description="Sum of late_fee_applied across all invoices")
    # Counts
    invoice_count: int
    paid_invoice_count: int
    overdue_invoice_count: int
    partial_invoice_count: int


# ══════════════════════════════════════════════════════════════════════════════
# 4. Demand Summary Report
# ══════════════════════════════════════════════════════════════════════════════

class DemandSummaryFilter(BaseSchema):
    academic_year_id: int
    fee_term_id: int | None   = None
    class_id: int | None      = None
    grade_level: int | None   = Field(None, ge=1, le=12)
    component_id: int | None  = None
    export_format: ExportFormat = "json"


class DemandSummaryRow(BaseSchema):
    """
    Expected vs collected for one (term × component × class) combination.
    The complete demand picture for the school.
    """
    fee_term_name: str
    component_name: str
    class_name: str | None
    grade_level: int | None
    student_count: int
    total_demand: Decimal      = Field(description="Sum of invoice total_amounts for this group")
    total_collected: Decimal   = Field(description="Sum of amount_paid for invoices in this group")
    total_outstanding: Decimal = Field(description="total_demand − total_collected")
    collection_pct: Decimal    = Field(description="(total_collected / total_demand) × 100. 0 if demand=0.")


class DemandSummaryResponse(BaseSchema):
    """Top-level demand summary with school-wide totals and per-group breakdown."""
    academic_year_id: int
    total_demand: Decimal
    total_collected: Decimal
    total_outstanding: Decimal
    overall_collection_pct: Decimal
    rows: list[DemandSummaryRow]


# ══════════════════════════════════════════════════════════════════════════════
# 5. Concession / Discount Report
# ══════════════════════════════════════════════════════════════════════════════

class ConcessionReportFilter(BaseSchema):
    academic_year_id: int
    discount_id: int | None                              = None
    component_id: int | None                             = None
    class_id: int | None                                 = None
    discount_type: Literal["percentage", "flat"] | None  = None
    export_format: ExportFormat                          = "json"


class ConcessionSummary(BaseSchema):
    """Aggregate totals for the concession report."""
    total_amount_deducted: Decimal
    beneficiary_count: int
    discount_type_breakdown: dict[str, Decimal] = Field(
        default_factory=dict,
        description="{'percentage': 12500.00, 'flat': 5000.00}",
    )


class ConcessionReportRow(BaseSchema):
    """One assigned discount row in the concession report."""
    student_name: str
    admission_number: str | None
    class_name: str
    discount_name: str
    discount_type: str
    discount_value: Decimal
    scope: str
    component_name: str | None
    amount_deducted: Decimal | None
    invoice_number: str | None
    academic_year_name: str | None
    approved_by_name: str | None


# ══════════════════════════════════════════════════════════════════════════════
# 6. Tally Export
# ══════════════════════════════════════════════════════════════════════════════

class TallyExportFilter(BaseSchema):
    """
    Filters for the Tally-compatible export.
    Default export_format is 'xlsx' — accountants always want an Excel file.
    """
    academic_year_id: int
    voucher_type: TallyVoucherType | None  = None
    date_from: dt.date | None              = None
    date_to: dt.date | None                = None
    component_id: int | None               = None
    export_format: ExportFormat            = "xlsx"

    @model_validator(mode="after")
    def validate_date_range(self) -> "TallyExportFilter":
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise ValueError("date_from must be before date_to")
        return self


class TallyExportRow(BaseSchema):
    """
    One Tally-compatible row.
    Maps to v_invoice_component_breakdown view output.
    Columns match the standard Tally receipt/payment import format.
    """
    date: dt.date
    voucher_number: str
    party_name: str            = Field(description="Student name — used as Tally party in receipt vouchers")
    tally_ledger_debit: str | None
    tally_ledger_credit: str | None
    debit_amount: Decimal
    credit_amount: Decimal
    narration: str | None
    payment_mode: str | None
    reference: str | None


class TallyExportSummary(BaseSchema):
    """Summary block for the Tally export."""
    total_rows: int
    total_debit: Decimal
    total_credit: Decimal
    date_from: dt.date | None
    date_to: dt.date | None


# ══════════════════════════════════════════════════════════════════════════════
# 7. Expense Voucher Report
# ══════════════════════════════════════════════════════════════════════════════

class ExpenseVoucherReportFilter(BaseSchema):
    academic_year_id: int
    category_id: int | None                   = None
    status: ExpenseVoucherStatus | None        = None
    date_from: dt.date | None                  = None
    date_to: dt.date | None                    = None
    payment_method: str | None                 = None
    tally_only: bool                           = False
    export_format: ExportFormat                = "json"

    @model_validator(mode="after")
    def validate_date_range(self) -> "ExpenseVoucherReportFilter":
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise ValueError("date_from must be before date_to")
        return self


class ExpenseVoucherSummary(BaseSchema):
    """Aggregate totals for the expense voucher report."""
    total_amount: Decimal
    voucher_count: int
    pending_count: int
    approved_count: int
    rejected_count: int
    category_breakdown: dict[str, Decimal] = Field(
        default_factory=dict,
        description="{'Transport': 5000.00, 'Administration': 1200.00}",
    )


# ══════════════════════════════════════════════════════════════════════════════
# 8. Late Fee Report
# ══════════════════════════════════════════════════════════════════════════════

class LateFeeReportFilter(BaseSchema):
    academic_year_id: int
    status: LateFeeLogStatus | None   = None
    fee_term_id: int | None           = None
    class_id: int | None              = None
    date_from: dt.date | None         = None
    date_to: dt.date | None           = None
    export_format: ExportFormat       = "json"

    @model_validator(mode="after")
    def validate_date_range(self) -> "LateFeeReportFilter":
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise ValueError("date_from must be before date_to")
        return self


class LateFeeSummary(BaseSchema):
    """Aggregate totals for the late fee report."""
    total_computed: Decimal
    total_applied: Decimal
    total_waived: Decimal
    pending_count: int
    applied_count: int
    waived_count: int