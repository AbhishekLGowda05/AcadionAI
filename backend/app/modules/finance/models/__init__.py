"""
Finance Module — ORM Models

Import all finance models here so SQLAlchemy's mapper registry
picks them up when the application starts.  The order of imports
matters only for models that reference each other via relationships;
we import in dependency order.

Usage in application startup (events.py or similar)::

    import app.modules.finance.models  # noqa: F401 — registers all models
"""

from app.modules.finance.models.fee_structure import (  # noqa: F401
    ClassFeeAssignment,
    FeeComponent,
    FeePaymentPolicy,
    FeeTemplate,
    FeeTemplateComponent,
    FeeTerm,
)
from app.modules.finance.models.discount import (  # noqa: F401
    Discount,
    StudentFeeDiscount,
    StudentFeeOverride,
)
from app.modules.finance.models.invoice import (  # noqa: F401
    Invoice,
    InvoiceAppliedDiscount,
    InvoiceItem,
    InvoiceNumberSequence,
    InvoicePdfTemplate,
)
from app.modules.finance.models.payment import (  # noqa: F401
    Payment,
    PaymentAllocation,
    ReceiptBookSequence,
)
from app.modules.finance.models.transport_zone import (  # noqa: F401
    StudentTransportFeeZoneLog,
    TransportFeeZone,
)
from app.modules.finance.models.voucher import (  # noqa: F401
    ExpenseCategory,
    ExpenseVoucher,
    VoucherNumberSequence,
)
from app.modules.finance.models.late_fee import FeeLateFeeLog  # noqa: F401
from app.modules.finance.models.tally import TallyLedgerMapping  # noqa: F401

__all__ = [
    # Fee structure
    "FeeComponent",
    "FeeTerm",
    "FeeTemplate",
    "FeeTemplateComponent",
    "ClassFeeAssignment",
    "FeePaymentPolicy",
    # Discounts & overrides
    "Discount",
    "StudentFeeDiscount",
    "StudentFeeOverride",
    # Invoices
    "InvoiceNumberSequence",
    "InvoicePdfTemplate",
    "Invoice",
    "InvoiceItem",
    "InvoiceAppliedDiscount",
    # Payments
    "ReceiptBookSequence",
    "Payment",
    "PaymentAllocation",
    # Transport zones
    "TransportFeeZone",
    "StudentTransportFeeZoneLog",
    # Vouchers
    "ExpenseCategory",
    "VoucherNumberSequence",
    "ExpenseVoucher",
    # Late fees
    "FeeLateFeeLog",
    # Tally
    "TallyLedgerMapping",
]