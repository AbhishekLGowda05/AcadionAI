"""
Finance Module — Python Enums
==============================

Mirrors every PostgreSQL ENUM type in the ``public`` schema that belongs
to the finance module.  Values are **lowercase strings** matching the DB
literals exactly — never deviate.

Source of truth: verified against live DB ENUM query (March 2026).

Finance ENUMs present in the DB (14 total):
    class_fee_segment         fee_component_frequency    fee_discount_scope
    fee_gst_type              fee_late_fee_type           fee_override_type
    fee_partial_allocation_method   fee_payment_mode      invoice_status_type
    late_fee_log_status       payment_channel_type        expense_voucher_status
    pdf_template_type         tally_voucher_type

Usage::

    from app.modules.finance.enums import InvoiceStatus, PaymentChannel

    if invoice.status == InvoiceStatus.PAID:
        ...

Rules:
    - .value  == DB ENUM literal (always a lowercase string).
    - Use the enum class in Python comparisons — NEVER raw strings.
    - Pass .value when constructing raw SQL or filter dicts.
    - All names follow UPPER_SNAKE_CASE for constants.
"""

from __future__ import annotations

from enum import Enum


# ─────────────────────────────────────────────────────────────────────────────
# class_fee_segment
# DB values verified: all, boys, girls, hosteller, day_scholar, other
# ─────────────────────────────────────────────────────────────────────────────

class ClassFeeSegment(str, Enum):
    """Student segment used to select a fee template for a class."""
    ALL         = "all"
    BOYS        = "boys"
    GIRLS       = "girls"
    HOSTELLER   = "hosteller"
    DAY_SCHOLAR = "day_scholar"
    OTHER       = "other"


# ─────────────────────────────────────────────────────────────────────────────
# fee_component_frequency
# DB values verified: per_term, annual, one_time
# ─────────────────────────────────────────────────────────────────────────────

class FeeComponentFrequency(str, Enum):
    """How often a fee component is charged."""
    PER_TERM = "per_term"   # Every billing term
    ANNUAL   = "annual"     # Once per year — term 1 only
    ONE_TIME = "one_time"   # Once ever per student (e.g. admission fee)


# ─────────────────────────────────────────────────────────────────────────────
# fee_discount_scope
# DB values verified: template, component
# ─────────────────────────────────────────────────────────────────────────────

class FeeDiscountScope(str, Enum):
    """Where a discount is applied on an invoice."""
    TEMPLATE  = "template"   # Applied to the invoice total
    COMPONENT = "component"  # Applied to a single component line only


# ─────────────────────────────────────────────────────────────────────────────
# fee_gst_type
# DB values verified: none, cgst_sgst, igst
# ─────────────────────────────────────────────────────────────────────────────

class FeeGstType(str, Enum):
    """GST classification for a fee component."""
    NONE      = "none"       # GST exempt (standard for tuition in India)
    CGST_SGST = "cgst_sgst"  # Intra-state: CGST + SGST at half-rate each
    IGST      = "igst"       # Inter-state: single IGST at full rate


# ─────────────────────────────────────────────────────────────────────────────
# fee_late_fee_type
# DB values: flat_per_day, pct_per_month, none
# ─────────────────────────────────────────────────────────────────────────────

class FeeLaFeeType(str, Enum):
    """Method for computing late fees on overdue invoices."""
    FLAT_PER_DAY  = "flat_per_day"   # Fixed ₹ amount per overdue day
    PCT_PER_MONTH = "pct_per_month"  # % of outstanding per month
    NONE          = "none"           # No late fee charged


# ─────────────────────────────────────────────────────────────────────────────
# fee_override_type
# DB values: remove, amount_override
# ─────────────────────────────────────────────────────────────────────────────

class FeeOverrideType(str, Enum):
    """Type of per-student fee component override."""
    REMOVE          = "remove"          # Exclude component from all invoices this year
    AMOUNT_OVERRIDE = "amount_override" # Charge a custom amount instead of template amount


# ─────────────────────────────────────────────────────────────────────────────
# fee_partial_allocation_method
# DB values: school_choice, fifo_priority, pro_rata
# ─────────────────────────────────────────────────────────────────────────────

class FeePartialAllocationMethod(str, Enum):
    """How a partial payment is split across invoice components."""
    SCHOOL_CHOICE = "school_choice"  # Accountant manually specifies component split
    FIFO_PRIORITY = "fifo_priority"  # Oldest / highest-priority component settled first
    PRO_RATA      = "pro_rata"       # Proportional to each component's amount


# ─────────────────────────────────────────────────────────────────────────────
# fee_payment_mode
# DB values: term_based, annual_upfront, flexible
# ─────────────────────────────────────────────────────────────────────────────

class FeePaymentMode(str, Enum):
    """School-level fee collection mode for an academic year."""
    TERM_BASED     = "term_based"      # Fees due each billing term
    ANNUAL_UPFRONT = "annual_upfront"  # Full-year fees due at the start
    FLEXIBLE       = "flexible"        # School-defined flexible schedule


# ─────────────────────────────────────────────────────────────────────────────
# invoice_status_type
# DB values: draft, issued, partial, paid, overdue, cancelled
# ─────────────────────────────────────────────────────────────────────────────

class InvoiceStatus(str, Enum):
    """Invoice lifecycle status."""
    DRAFT     = "draft"      # Generated; not yet communicated to parent
    ISSUED    = "issued"     # Sent to parent; awaiting payment
    PARTIAL   = "partial"    # Partially paid; balance_due > 0
    PAID      = "paid"       # Fully settled; balance_due == 0
    OVERDUE   = "overdue"    # Past due_date; not fully paid
    CANCELLED = "cancelled"  # Cancelled; no payment expected

    @property
    def is_terminal(self) -> bool:
        """True when the invoice can no longer be modified."""
        return self in (InvoiceStatus.PAID, InvoiceStatus.CANCELLED)

    @property
    def is_outstanding(self) -> bool:
        """True when the invoice has an outstanding balance."""
        return self in (InvoiceStatus.ISSUED, InvoiceStatus.PARTIAL, InvoiceStatus.OVERDUE)


# ─────────────────────────────────────────────────────────────────────────────
# late_fee_log_status
# DB values: pending, applied, waived
# ─────────────────────────────────────────────────────────────────────────────

class LateFeeLogStatus(str, Enum):
    """Status of a late fee computation entry."""
    PENDING = "pending"  # Computed; awaiting accountant action
    APPLIED = "applied"  # Applied to invoice; total_amount updated
    WAIVED  = "waived"   # Waived; invoice total unchanged

    @property
    def is_terminal(self) -> bool:
        return self in (LateFeeLogStatus.APPLIED, LateFeeLogStatus.WAIVED)


# ─────────────────────────────────────────────────────────────────────────────
# payment_channel_type
# DB values: online_razorpay, cash_at_school, neft_rtgs, cheque_at_school,
#            dd_at_school, upi_at_school, card_at_school, other_offline
# ─────────────────────────────────────────────────────────────────────────────

class PaymentChannel(str, Enum):
    """Granular channel through which a payment was recorded."""
    ONLINE_RAZORPAY  = "online_razorpay"   # Parent paid via Razorpay checkout
    CASH_AT_SCHOOL   = "cash_at_school"    # Cash handed to accountant at school
    NEFT_RTGS        = "neft_rtgs"         # Bank transfer (NEFT / RTGS)
    CHEQUE_AT_SCHOOL = "cheque_at_school"  # Cheque deposited at school
    DD_AT_SCHOOL     = "dd_at_school"      # Demand draft at school
    UPI_AT_SCHOOL    = "upi_at_school"     # UPI at school (not online)
    CARD_AT_SCHOOL   = "card_at_school"    # Card swipe at school PoS
    OTHER_OFFLINE    = "other_offline"     # Any other manually recorded method


# ─────────────────────────────────────────────────────────────────────────────
# expense_voucher_status
# DB values verified: pending, approved, rejected
# ─────────────────────────────────────────────────────────────────────────────

class ExpenseVoucherStatus(str, Enum):
    """Expense voucher approval lifecycle."""
    PENDING  = "pending"   # Created; awaiting principal review
    APPROVED = "approved"  # Principal approved
    REJECTED = "rejected"  # Principal rejected

    @property
    def is_terminal(self) -> bool:
        return self in (ExpenseVoucherStatus.APPROVED, ExpenseVoucherStatus.REJECTED)


# ─────────────────────────────────────────────────────────────────────────────
# pdf_template_type
# DB values: invoice, receipt, voucher
# ─────────────────────────────────────────────────────────────────────────────

class PdfTemplateType(str, Enum):
    """PDF template classification."""
    INVOICE = "invoice"  # Fee invoice / demand note
    RECEIPT = "receipt"  # Payment receipt
    VOUCHER = "voucher"  # Expense voucher with signature lines


# ─────────────────────────────────────────────────────────────────────────────
# tally_voucher_type
# DB values: receipt, payment, contra, journal
# ─────────────────────────────────────────────────────────────────────────────

class TallyVoucherType(str, Enum):
    """Tally accounting voucher classification for export."""
    RECEIPT = "receipt"  # Income receipt  (Dr: cash/bank, Cr: income ledger)
    PAYMENT = "payment"  # Expense payment (Dr: expense ledger, Cr: cash/bank)
    CONTRA  = "contra"   # Inter-account transfer
    JOURNAL = "journal"  # Adjustments, write-offs, corrections


# ─────────────────────────────────────────────────────────────────────────────
# Public re-exports
# ─────────────────────────────────────────────────────────────────────────────

__all__ = [
    "ClassFeeSegment",
    "FeeComponentFrequency",
    "FeeDiscountScope",
    "FeeGstType",
    "FeeLaFeeType",
    "FeeOverrideType",
    "FeePartialAllocationMethod",
    "FeePaymentMode",
    "InvoiceStatus",
    "LateFeeLogStatus",
    "PaymentChannel",
    "ExpenseVoucherStatus",
    "PdfTemplateType",
    "TallyVoucherType",
]