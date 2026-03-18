"""
Finance Module — Schemas Package
==================================

Barrel export for all finance Pydantic schemas.

Import from here in routers and services::

    from app.modules.finance.schemas import (
        InvoiceResponse,
        PaginatedResponse,
        FeeCollectionReportFilter,
    )

Files in this package:
    base.py             BaseSchema + PaginatedResponse
    fee_structure.py    FeeComponent, FeeTerm, FeeTemplate, ClassFeeAssignment,
                        FeeTemplateComponent, FeePaymentPolicy
    discount.py         Discount, StudentFeeDiscount, StudentFeeOverride
    invoice.py          Invoice (generate, bulk, list, detail, cancel)
    payment.py          Offline payment, Razorpay flow, allocations
    transport_zone.py   TransportFeeZone, zone log
    voucher.py          ExpenseCategory, ExpenseVoucher
    late_fee.py         LateFeeLog
    tally.py            TallyLedgerMapping
    reports.py          All 8 report filter + response shapes
"""

from __future__ import annotations

# ── Base ─────────────────────────────────────────────────────────────────────
from app.modules.finance.schemas.base import (
    BaseSchema,
    PaginatedResponse,
)

# ── Fee Structure ─────────────────────────────────────────────────────────────
from app.modules.finance.schemas.fee_structure import (
    FeeComponentCreate,
    FeeComponentUpdate,
    FeeComponentResponse,
    FeeTermCreate,
    FeeTermUpdate,
    FeeTermResponse,
    FeeTemplateComponentCreate,
    FeeTemplateComponentUpdate,
    FeeTemplateComponentResponse,
    FeeTemplateCreate,
    FeeTemplateUpdate,
    FeeTemplateResponse,
    ClassFeeAssignmentCreate,
    ClassFeeAssignmentUpdate,
    ClassFeeAssignmentResponse,
    FeePaymentPolicyCreate,
    FeePaymentPolicyUpdate,
    FeePaymentPolicyResponse,
)

# ── Discounts & Overrides ────────────────────────────────────────────────────
from app.modules.finance.schemas.discount import (
    DiscountCreate,
    DiscountUpdate,
    DiscountResponse,
    StudentFeeDiscountCreate,
    StudentFeeDiscountResponse,
    StudentFeeOverrideCreate,
    StudentFeeOverrideUpdate,
    StudentFeeOverrideResponse,
)

# ── Invoices ─────────────────────────────────────────────────────────────────
from app.modules.finance.schemas.invoice import (
    InvoiceGenerateRequest,
    BulkInvoiceGenerateRequest,
    InvoiceGenerationError,
    BulkInvoiceGenerateResponse,
    InvoiceItemResponse,
    InvoiceAppliedDiscountResponse,
    InvoiceResponse,
    InvoiceListResponse,
    InvoiceCancelRequest,
)

# ── Payments ─────────────────────────────────────────────────────────────────
from app.modules.finance.schemas.payment import (
    OfflinePaymentCreate,
    ComponentAllocation,
    PartialPaymentAllocateRequest,
    RazorpayOrderCreateRequest,
    RazorpayOrderResponse,
    RazorpayPaymentConfirmRequest,
    RazorpayPaymentConfirmResponse,
    PaymentAllocationResponse,
    PaymentResponse,
    ReceiptBookSequenceResponse,
)

# ── Transport Zones ──────────────────────────────────────────────────────────
from app.modules.finance.schemas.transport_zone import (
    TransportFeeZoneCreate,
    TransportFeeZoneUpdate,
    TransportFeeZoneResponse,
    AssignStopToZoneRequest,
    StudentTransportFeeZoneLogResponse,
)

# ── Vouchers ─────────────────────────────────────────────────────────────────
from app.modules.finance.schemas.voucher import (
    ExpenseCategoryCreate,
    ExpenseCategoryUpdate,
    ExpenseCategoryResponse,
    VoucherNumberSequenceResponse,
    ExpenseVoucherCreate,
    ExpenseVoucherApproveRequest,
    ExpenseVoucherResponse,
)

# ── Late Fees ────────────────────────────────────────────────────────────────
from app.modules.finance.schemas.late_fee import (
    LateFeeLogResponse,
    LateFeeWaiveRequest,
)

# ── Tally ─────────────────────────────────────────────────────────────────────
from app.modules.finance.schemas.tally import (
    TallyLedgerMappingCreate,
    TallyLedgerMappingUpdate,
    TallyLedgerMappingResponse,
)

# ── Reports ──────────────────────────────────────────────────────────────────
from app.modules.finance.schemas.reports import (
    # Fee Collection
    FeeCollectionReportFilter,
    FeeCollectionSummary,
    FeeCollectionReportRow,
    # Outstanding
    OutstandingReportFilter,
    OutstandingSummary,
    OutstandingReportRow,
    # Student Summary
    StudentFeeSummaryFilter,
    StudentFeeSummaryResponse,
    # Demand Summary
    DemandSummaryFilter,
    DemandSummaryRow,
    DemandSummaryResponse,
    # Concession
    ConcessionReportFilter,
    ConcessionSummary,
    ConcessionReportRow,
    # Tally Export
    TallyExportFilter,
    TallyExportRow,
    TallyExportSummary,
    # Expense Voucher
    ExpenseVoucherReportFilter,
    ExpenseVoucherSummary,
    # Late Fee
    LateFeeReportFilter,
    LateFeeSummary,
)


__all__ = [
    # Base
    "BaseSchema",
    "PaginatedResponse",
    # Fee structure
    "FeeComponentCreate", "FeeComponentUpdate", "FeeComponentResponse",
    "FeeTermCreate", "FeeTermUpdate", "FeeTermResponse",
    "FeeTemplateComponentCreate", "FeeTemplateComponentUpdate", "FeeTemplateComponentResponse",
    "FeeTemplateCreate", "FeeTemplateUpdate", "FeeTemplateResponse",
    "ClassFeeAssignmentCreate", "ClassFeeAssignmentUpdate", "ClassFeeAssignmentResponse",
    "FeePaymentPolicyCreate", "FeePaymentPolicyUpdate", "FeePaymentPolicyResponse",
    # Discounts
    "DiscountCreate", "DiscountUpdate", "DiscountResponse",
    "StudentFeeDiscountCreate", "StudentFeeDiscountResponse",
    "StudentFeeOverrideCreate", "StudentFeeOverrideUpdate", "StudentFeeOverrideResponse",
    # Invoices
    "InvoiceGenerateRequest", "BulkInvoiceGenerateRequest",
    "InvoiceGenerationError", "BulkInvoiceGenerateResponse",
    "InvoiceItemResponse", "InvoiceAppliedDiscountResponse",
    "InvoiceResponse", "InvoiceListResponse", "InvoiceCancelRequest",
    # Payments
    "OfflinePaymentCreate", "ComponentAllocation", "PartialPaymentAllocateRequest",
    "RazorpayOrderCreateRequest", "RazorpayOrderResponse",
    "RazorpayPaymentConfirmRequest", "RazorpayPaymentConfirmResponse",
    "PaymentAllocationResponse", "PaymentResponse", "ReceiptBookSequenceResponse",
    # Transport zones
    "TransportFeeZoneCreate", "TransportFeeZoneUpdate", "TransportFeeZoneResponse",
    "AssignStopToZoneRequest", "StudentTransportFeeZoneLogResponse",
    # Vouchers
    "ExpenseCategoryCreate", "ExpenseCategoryUpdate", "ExpenseCategoryResponse",
    "VoucherNumberSequenceResponse",
    "ExpenseVoucherCreate", "ExpenseVoucherApproveRequest", "ExpenseVoucherResponse",
    # Late fees
    "LateFeeLogResponse", "LateFeeWaiveRequest",
    # Tally
    "TallyLedgerMappingCreate", "TallyLedgerMappingUpdate", "TallyLedgerMappingResponse",
    # Reports
    "FeeCollectionReportFilter", "FeeCollectionSummary", "FeeCollectionReportRow",
    "OutstandingReportFilter", "OutstandingSummary", "OutstandingReportRow",
    "StudentFeeSummaryFilter", "StudentFeeSummaryResponse",
    "DemandSummaryFilter", "DemandSummaryRow", "DemandSummaryResponse",
    "ConcessionReportFilter", "ConcessionSummary", "ConcessionReportRow",
    "TallyExportFilter", "TallyExportRow", "TallyExportSummary",
    "ExpenseVoucherReportFilter", "ExpenseVoucherSummary",
    "LateFeeReportFilter", "LateFeeSummary",
]