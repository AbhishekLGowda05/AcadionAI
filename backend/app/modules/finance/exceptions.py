"""
Finance Module — Domain Exceptions
====================================
All finance-specific exceptions extend AcadionAIException (the platform
base) from app.core.exceptions.

HTTP status codes are set at the exception level so the global error
handler in ErrorHandlingMiddleware maps them correctly without any
logic in routers.

Naming convention: <Noun><Verb>Error — describes what went wrong.
"""

from __future__ import annotations

from app.core.exceptions import AcadionAIException


# ---------------------------------------------------------------------------
# Fee Structure Exceptions
# ---------------------------------------------------------------------------

class ComponentTypeMismatchError(AcadionAIException):
    """
    Raised when is_zone_priced=True is set on a FeeComponent whose
    component_type is not 'transport'.

    FeeStructureService Rule 3 (handoff Section 9, Sprint 3):
      is_zone_priced=True requires component_type == 'transport'.
    """
    status_code = 400

    def __init__(self, component_id: int, actual_type: str) -> None:
        super().__init__(
            f"Component {component_id} has component_type='{actual_type}'. "
            f"is_zone_priced=True is only allowed for transport components."
        )


class PolicyLockedError(AcadionAIException):
    """
    Raised when attempting to modify a FeePaymentPolicy that is locked
    because issued/partial/paid invoices already exist for that
    school+year combination.

    FeeStructureService Rule 4 (handoff Section 9, Sprint 3):
      FeePaymentPolicy is immutable once any issued invoice exists.
    """
    status_code = 409

    def __init__(self, school_id: int, academic_year_id: int) -> None:
        super().__init__(
            f"FeePaymentPolicy for school_id={school_id}, "
            f"academic_year_id={academic_year_id} cannot be modified "
            f"because issued invoices already exist for this school+year. "
            f"Create a new policy for the next academic year instead."
        )


class TemplateHasIssuedInvoicesError(AcadionAIException):
    """
    Raised when a ClassFeeAssignment is created but an issued invoice
    already exists for the same class+year+segment.

    FeeStructureService Rule 2 (handoff Section 9, Sprint 3).
    The service must block this to prevent double-billing.
    """
    status_code = 409

    def __init__(self, class_id: int, segment: str, academic_year_id: int) -> None:
        super().__init__(
            f"Cannot create ClassFeeAssignment for class_id={class_id}, "
            f"segment='{segment}', academic_year_id={academic_year_id}: "
            f"issued invoices already exist for this combination. "
            f"Cancel those invoices before reassigning the fee template."
        )


class AnnualComponentMissingTermsError(AcadionAIException):
    """
    Raised when an annual-frequency component is added to a template
    without setting applicable_terms.

    This prevents the risk of annual components being billed every term
    (double-billing). The warning from handoff Section 17 risk flag:
    ANNUAL COMPONENT DOUBLE-BILLING.
    """
    status_code = 400

    def __init__(self, component_name: str) -> None:
        super().__init__(
            f"Component '{component_name}' has frequency='annual' but "
            f"applicable_terms is not set. Annual components must specify "
            f"applicable_terms (e.g., [1]) to prevent double-billing across terms."
        )


class NoFeeTemplateForStudentError(AcadionAIException):
    """
    Raised (only as a logged warning in bulk generation) when no template
    is found for a student during invoice generation.
    In single-student generation it becomes a service error.
    """
    status_code = 422

    def __init__(self, student_id: int, class_id: int, segment: str) -> None:
        super().__init__(
            f"No active fee template found for student_id={student_id} "
            f"in class_id={class_id} with segment='{segment}'. "
            f"Assign a ClassFeeAssignment before generating invoices."
        )


class NoPolicyForYearError(AcadionAIException):
    """
    Raised when invoice generation is attempted but no FeePaymentPolicy
    exists for the school+year.
    """
    status_code = 422

    def __init__(self, school_id: int, academic_year_id: int) -> None:
        super().__init__(
            f"No FeePaymentPolicy configured for school_id={school_id}, "
            f"academic_year_id={academic_year_id}. "
            f"Create a payment policy before generating invoices."
        )


class NoSchoolCodeError(AcadionAIException):
    """
    Raised when the school has no school_code set, which is required
    by the generate_invoice_number() DB function.

    Risk flag from handoff Section 17: SCHOOL_CODE MUST EXIST BEFORE FIRST INVOICE.
    """
    status_code = 422

    def __init__(self, school_id: int) -> None:
        super().__init__(
            f"School school_id={school_id} has no school_code set. "
            f"Set a school_code (e.g., 'DPS') before generating invoices. "
            f"The invoice number sequence requires this value."
        )


# ---------------------------------------------------------------------------
# Invoice Exceptions
# ---------------------------------------------------------------------------

class InvoiceTerminalError(AcadionAIException):
    """
    Raised when attempting to mutate a terminal invoice (paid/cancelled).
    Rule 5 from handoff Section 10: Never mutate terminal records.
    """
    status_code = 409

    def __init__(self, invoice_id: int, current_status: str) -> None:
        super().__init__(
            f"Invoice {invoice_id} has status='{current_status}' and cannot "
            f"be modified. Terminal invoices (paid/cancelled) are immutable "
            f"for legal compliance. Cancel and re-issue if correction is needed."
        )


class InvoiceGenerationError(AcadionAIException):
    """
    Raised during bulk invoice generation when a single student fails.
    Wraps the original error with student context. The bulk job continues
    with the next student via savepoint rollback.
    """
    status_code = 422

    def __init__(
        self,
        student_id: int,
        fee_term_id: int,
        reason: str,
    ) -> None:
        self.student_id = student_id
        self.fee_term_id = fee_term_id
        super().__init__(
            f"Invoice generation failed for student_id={student_id}, "
            f"fee_term_id={fee_term_id}: {reason}"
        )


class NegativeLineItemError(AcadionAIException):
    """
    Raised when a component's discount_amount exceeds its total_amount,
    which would produce a negative net_amount line item.
    Assert from invoice engine Step 3: net_amount >= 0.
    """
    status_code = 422

    def __init__(self, component_name: str, total: str, discount: str) -> None:
        super().__init__(
            f"Discount exceeds component amount for '{component_name}': "
            f"total={total}, discount={discount}. "
            f"Reduce the discount or remove this component."
        )


class NegativeInvoiceTotalError(AcadionAIException):
    """
    Raised when total discounts exceed invoice subtotal.
    Assert from invoice engine Step 4: total_amount >= 0.
    """
    status_code = 422

    def __init__(self, student_id: int, total: str, discounts: str) -> None:
        super().__init__(
            f"Invoice total is negative for student_id={student_id}: "
            f"subtotal={total}, total_discounts={discounts}. "
            f"Review discount configuration."
        )


# ---------------------------------------------------------------------------
# Payment Exceptions
# ---------------------------------------------------------------------------

class PaymentOverAllocationError(AcadionAIException):
    """
    Raised when allocating more than the unallocated balance of a payment.
    """
    status_code = 422

    def __init__(
        self,
        payment_id: int,
        requested: str,
        available: str,
    ) -> None:
        super().__init__(
            f"Payment {payment_id} cannot be allocated for {requested}: "
            f"only {available} is unallocated. "
            f"Record a new payment or reduce the allocation amount."
        )


class PaymentAmountMismatchError(AcadionAIException):
    """
    Raised when Razorpay reports a different amount than expected.
    Do NOT auto-record — requires human review.
    (Handoff Section 17: WEBHOOK AMOUNT MISMATCH)
    """
    status_code = 422

    def __init__(
        self,
        invoice_id: int,
        expected_paise: int,
        received_paise: int,
    ) -> None:
        super().__init__(
            f"Amount mismatch for invoice {invoice_id}: "
            f"expected {expected_paise} paise, "
            f"Razorpay sent {received_paise} paise. "
            f"Payment NOT recorded — requires manual review."
        )


class PaymentSignatureInvalidError(AcadionAIException):
    """
    Raised when Razorpay HMAC-SHA256 signature verification fails.
    """
    status_code = 400

    def __init__(self) -> None:
        super().__init__(
            "Razorpay payment signature is invalid. "
            "The request may have been tampered with."
        )


# ---------------------------------------------------------------------------
# Tally Exceptions
# ---------------------------------------------------------------------------

class TallyMappingMissingError(AcadionAIException):
    """
    Raised by TallyExportService when a component has no ledger mapping.
    Resolution order: component-specific → school-default → raise this.
    """
    status_code = 422

    def __init__(
        self,
        school_id: int,
        component_id: int | None,
        voucher_type: str,
    ) -> None:
        super().__init__(
            f"No Tally ledger mapping found for school_id={school_id}, "
            f"component_id={component_id}, voucher_type='{voucher_type}'. "
            f"Configure a ledger mapping in the Tally settings before exporting."
        )