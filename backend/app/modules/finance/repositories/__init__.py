"""
Finance Module — Repositories

Sprint 2 deliverable: all 9 repository files.

Import from here in services:
    from app.modules.finance.repositories import (
        FeeComponentRepository,
        FeeTermRepository,
        FeeTemplateRepository,
        FeeTemplateComponentRepository,
        ClassFeeAssignmentRepository,
        FeePaymentPolicyRepository,
        DiscountRepository,
        StudentFeeDiscountRepository,
        StudentFeeOverrideRepository,
        InvoiceNumberSequenceRepository,
        InvoicePdfTemplateRepository,
        InvoiceRepository,
        InvoiceItemRepository,
        InvoiceAppliedDiscountRepository,
        ReceiptBookSequenceRepository,
        PaymentRepository,
        PaymentAllocationRepository,
        TransportFeeZoneRepository,
        StudentTransportFeeZoneLogRepository,
        ExpenseCategoryRepository,
        VoucherNumberSequenceRepository,
        ExpenseVoucherRepository,
        FeeLateFeeLogRepository,
        TallyLedgerMappingRepository,
        ReportRepository,
    )
"""

from app.modules.finance.repositories.credit_repo import (    # Gap 1
    StudentCreditLedgerRepository,
)
from app.modules.finance.repositories.discount_repo import (
    DiscountRepository,
    StudentFeeDiscountRepository,
    StudentFeeOverrideRepository,
)
from app.modules.finance.repositories.fee_structure_repo import (
    ClassFeeAssignmentRepository,
    FeeComponentRepository,
    FeePaymentPolicyRepository,
    FeeTemplateComponentRepository,
    FeeTemplateRepository,
    FeeTermRepository,
)
from app.modules.finance.repositories.invoice_repo import (
    InvoiceAppliedDiscountRepository,
    InvoiceItemRepository,
    InvoiceNumberSequenceRepository,
    InvoicePdfTemplateRepository,
    InvoiceRepository,
)
from app.modules.finance.repositories.late_fee_repo import (
    FeeLateFeeLogRepository,
)
from app.modules.finance.repositories.payment_repo import (
    PaymentAllocationRepository,
    PaymentRepository,
    ReceiptBookSequenceRepository,
)
from app.modules.finance.repositories.report_repo import ReportRepository
from app.modules.finance.repositories.tally_repo import TallyLedgerMappingRepository
from app.modules.finance.repositories.transport_zone_repo import (
    StudentTransportFeeZoneLogRepository,
    TransportFeeZoneRepository,
)
from app.modules.finance.repositories.voucher_repo import (
    ExpenseCategoryRepository,
    ExpenseVoucherRepository,
    VoucherNumberSequenceRepository,
)
from app.modules.finance.repositories.fee_certificate_repo import (
        FeeCertificateRepository,
        FeeCertificateSequenceRepository,
)

__all__ = [
    # Fee structure
    "FeeComponentRepository",
    "FeeTermRepository",
    "FeeTemplateRepository",
    "FeeTemplateComponentRepository",
    "ClassFeeAssignmentRepository",
    "FeePaymentPolicyRepository",
    # Discounts & overrides
    "DiscountRepository",
    "StudentFeeDiscountRepository",
    "StudentFeeOverrideRepository",
    # Invoices
    "InvoiceNumberSequenceRepository",
    "InvoicePdfTemplateRepository",
    "InvoiceRepository",
    "InvoiceItemRepository",
    "InvoiceAppliedDiscountRepository",
    # Payments
    "ReceiptBookSequenceRepository",
    "PaymentRepository",
    "PaymentAllocationRepository",
    # Transport zones
    "TransportFeeZoneRepository",
    "StudentTransportFeeZoneLogRepository",
    # Vouchers
    "ExpenseCategoryRepository",
    "VoucherNumberSequenceRepository",
    "ExpenseVoucherRepository",
    # Late fees
    "FeeLateFeeLogRepository",
    # Tally
    "TallyLedgerMappingRepository",
    # Reports (read-only, no BaseRepository)
    "ReportRepository",
    # Credit Ledger (Gap 1)
    "StudentCreditLedgerRepository",
    # Fee Certificate (Gap 3)
    "FeeCertificateRepository",
    "FeeCertificateSequenceRepository",
]