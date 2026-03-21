"""
Finance Module — Constants
============================
Hard values used across the finance module.

Rules:
- No magic numbers inline in services. Reference these constants.
- GST rates are stored per-component in DB. These are validation
  bounds only — not the authoritative rates.
- R2 key patterns must match exactly what StorageClient expects.
"""

from __future__ import annotations

from decimal import Decimal

# ---------------------------------------------------------------------------
# GST Validation Bounds
# ---------------------------------------------------------------------------

# India: tuition is GST-exempt. Warn if education service > 0%.
GST_EDUCATION_MAX_RATE: Decimal = Decimal("0.00")

# Transport: typically 5% GST in India
GST_TRANSPORT_STANDARD_RATE: Decimal = Decimal("5.00")

# Hard warning threshold: any rate > 18% is almost certainly wrong
GST_WARNING_THRESHOLD: Decimal = Decimal("18.00")

# ---------------------------------------------------------------------------
# Invoice Number
# ---------------------------------------------------------------------------

# Sequence padding width — generate_invoice_number() uses 6 digits
INVOICE_NUMBER_PADDING: int = 6

# Idempotency key format — MUST match InvoiceGenerationService exactly
IDEMPOTENCY_KEY_FORMAT: str = "{school_id}:{student_id}:{fee_term_id}"

# ---------------------------------------------------------------------------
# Receipt Number
# ---------------------------------------------------------------------------

RECEIPT_NUMBER_PADDING: int = 6
RECEIPT_DEFAULT_PREFIX: str = "RCP"

# ---------------------------------------------------------------------------
# Voucher Number
# ---------------------------------------------------------------------------

VOUCHER_NUMBER_PADDING: int = 6
VOUCHER_DEFAULT_PREFIX: str = "EXP"

# ---------------------------------------------------------------------------
# Cloudflare R2 Key Patterns
# (handoff Section 7 Sprint 7 — R2 key patterns for finance PDFs)
# ---------------------------------------------------------------------------

# Invoice PDF: invoices/{school_id}/{year_label}/{term_id}/{invoice_number}.pdf
R2_INVOICE_PDF_PREFIX: str = "invoices"

# Receipt PDF: receipts/{school_id}/{year_label}/{receipt_number}.pdf
R2_RECEIPT_PDF_PREFIX: str = "receipts"

# Voucher PDF: vouchers/{school_id}/{year_label}/{voucher_number}.pdf
R2_VOUCHER_PDF_PREFIX: str = "vouchers"

# Report export: reports/{school_id}/{report_type}/{timestamp}_{hash}.xlsx
R2_REPORT_EXPORT_PREFIX: str = "reports"

# Invoice HTML template: templates/{school_id}/invoice_{component_id_or_default}.html
R2_TEMPLATE_PREFIX: str = "templates"

# Voucher receipt scan: voucher_receipts/{school_id}/{year}/{voucher_id}_{ts}.jpg
R2_VOUCHER_RECEIPT_PREFIX: str = "voucher_receipts"


def r2_invoice_pdf_key(
    school_id: int,
    year_label: str,
    term_id: int,
    invoice_number: str,
) -> str:
    """Build the R2 key for an invoice PDF."""
    return f"{R2_INVOICE_PDF_PREFIX}/{school_id}/{year_label}/{term_id}/{invoice_number}.pdf"


def r2_receipt_pdf_key(
    school_id: int,
    year_label: str,
    receipt_number: str,
) -> str:
    """Build the R2 key for a receipt PDF."""
    return f"{R2_RECEIPT_PDF_PREFIX}/{school_id}/{year_label}/{receipt_number}.pdf"


def r2_voucher_pdf_key(
    school_id: int,
    year_label: str,
    voucher_number: str,
) -> str:
    """Build the R2 key for a voucher PDF."""
    return f"{R2_VOUCHER_PDF_PREFIX}/{school_id}/{year_label}/{voucher_number}.pdf"


def r2_report_key(
    school_id: int,
    report_type: str,
    timestamp: str,
    filters_hash: str,
) -> str:
    """Build the R2 key for a report export."""
    return f"{R2_REPORT_EXPORT_PREFIX}/{school_id}/{report_type}/{timestamp}_{filters_hash}.xlsx"


def r2_voucher_receipt_key(
    school_id: int,
    year_label: str,
    voucher_id: int,
    timestamp: str,
) -> str:
    """Build the R2 key for a voucher receipt image."""
    return f"{R2_VOUCHER_RECEIPT_PREFIX}/{school_id}/{year_label}/{voucher_id}_{timestamp}.jpg"


# ---------------------------------------------------------------------------
# Pagination Defaults
# ---------------------------------------------------------------------------

DEFAULT_PAGE_LIMIT: int = 20
MAX_PAGE_LIMIT: int = 200

# ---------------------------------------------------------------------------
# Late Fee
# ---------------------------------------------------------------------------

# Nightly job runs at 2:00 AM IST (from handoff Section 9 Sprint 6)
LATE_FEE_CRON_HOUR: int = 2
LATE_FEE_CRON_MINUTE: int = 0
LATE_FEE_CRON_JOB_ID: str = "nightly_late_fee_computation"

# ---------------------------------------------------------------------------
# Invoice Status Transitions (allowed)
# ---------------------------------------------------------------------------

# Maps current_status -> set of allowed next statuses
INVOICE_STATUS_TRANSITIONS: dict[str, set[str]] = {
    "draft":    {"issued", "cancelled"},
    "issued":   {"partial", "paid", "overdue", "cancelled"},
    "partial":  {"paid", "overdue", "cancelled"},
    "overdue":  {"partial", "paid", "cancelled"},
    "paid":     set(),       # terminal — no transitions
    "cancelled": set(),      # terminal — no transitions
}