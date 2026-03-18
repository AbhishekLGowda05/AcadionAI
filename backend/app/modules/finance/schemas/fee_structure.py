"""
Finance Module — Fee Structure Schemas
=======================================

Covers:
    FeeComponent            — Atomic fee item definitions
    FeeTerm                 — Billing periods within an academic year
    FeeTemplate             — Named collections of fee components
    FeeTemplateComponent    — Junction: template ↔ component with per-line config
    ClassFeeAssignment      — Maps template → class + student segment
    FeePaymentPolicy        — School-level collection configuration (late fees, partials)

Monetary field rules (enforced at schema layer, mirroring DB NUMERIC(12,2)):
    - max_digits=12, decimal_places=2   — matches DB column precision exactly
    - ge=Decimal("0.00") for amounts    — no negative fees
    - le=Decimal("28.00") for gst_rate  — max Indian GST slab
    - gt=Decimal("0") NOT enforced here for amounts — 0.00 is valid (e.g. zero-rate transport)
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Annotated

from pydantic import Field, field_validator, model_validator

from app.modules.finance.enums import (
    ClassFeeSegment,
    FeeComponentFrequency,
    FeeDiscountScope,
    FeeGstType,
    FeeLaFeeType,
    FeePartialAllocationMethod,
    FeePaymentMode,
)
from app.modules.finance.schemas.base import BaseSchema


# ─────────────────────────────────────────────────────────────────────────────
# Annotated type aliases for monetary / rate fields
# max_digits and decimal_places mirror DB NUMERIC(12,2) and NUMERIC(5,2).
# ─────────────────────────────────────────────────────────────────────────────

MoneyAmount = Annotated[
    Decimal,
    Field(ge=Decimal("0.00"), max_digits=12, decimal_places=2),
]

GstRate = Annotated[
    Decimal,
    Field(ge=Decimal("0.00"), le=Decimal("28.00"), max_digits=5, decimal_places=2),
]

PercentField = Annotated[
    Decimal,
    Field(ge=Decimal("0.00"), le=Decimal("100.00"), max_digits=5, decimal_places=2),
]


# ══════════════════════════════════════════════════════════════════════════════
# FeeComponent
# ══════════════════════════════════════════════════════════════════════════════

class FeeComponentCreate(BaseSchema):
    """
    Create a new fee component for the school.

    is_zone_priced=True is only valid for transport-type components.
    Enforcement is in FeeStructureService (raises ComponentTypeMismatchError
    if is_zone_priced=True and component_type != 'transport').
    """
    name: str                         = Field(..., min_length=1, max_length=100,
                                              description="e.g. 'Tuition Fee', 'Transport Fee', 'Uniform Fee (Boys)'")
    description: str | None           = Field(None, max_length=500)
    component_type: str               = Field("tuition",
                                              description="tuition | transport | uniform | library | lab | other")
    gst_rate: GstRate                 = Field(Decimal("0.00"),
                                              description="GST %. 0=exempt (typical for tuition). 5/12/18/28 for taxable.")
    gst_type: FeeGstType              = Field(FeeGstType.NONE)
    frequency: FeeComponentFrequency  = Field(FeeComponentFrequency.PER_TERM)
    is_mandatory: bool                = Field(True)
    is_recurring: bool                = Field(True)
    is_refundable: bool               = Field(False)
    is_tally_reportable: bool         = Field(True,
                                              description="False = exclude from Tally export (e.g. internal uniform sales)")
    tally_ledger_name: str | None     = Field(None, max_length=100,
                                              description="Exact Tally ledger name. e.g. 'Tuition Fee Income'")
    display_order: int                = Field(0, ge=0,
                                              description="Invoice line order. Lower = appears first.")
    is_zone_priced: bool              = Field(False,
                                              description="True = invoice engine resolves amount from transport zone. "
                                                          "Only valid when component_type='transport'.")
    hsn_sac_code: str | None          = Field(None, max_length=20,
                                              description="HSN/SAC code for GST invoice compliance")


class FeeComponentUpdate(BaseSchema):
    """PATCH body — all fields optional. Provided fields overwrite existing values."""
    name: str | None                          = Field(None, min_length=1, max_length=100)
    description: str | None                   = None
    component_type: str | None                = None
    gst_rate: GstRate | None                  = None
    gst_type: FeeGstType | None               = None
    frequency: FeeComponentFrequency | None   = None
    is_mandatory: bool | None                 = None
    is_recurring: bool | None                 = None
    is_refundable: bool | None                = None
    is_tally_reportable: bool | None          = None
    tally_ledger_name: str | None             = None
    display_order: int | None                 = Field(None, ge=0)
    is_active: bool | None                    = None
    hsn_sac_code: str | None                  = None
    # NOTE: is_zone_priced cannot be changed once invoices exist for this component.
    # FeeStructureService raises ComponentTypeMismatchError on violation.


class FeeComponentResponse(BaseSchema):
    id: int
    school_id: int
    name: str
    description: str | None
    component_type: str
    gst_rate: Decimal
    gst_type: FeeGstType
    frequency: FeeComponentFrequency
    is_mandatory: bool
    is_recurring: bool
    is_refundable: bool
    is_active: bool
    is_tally_reportable: bool
    tally_ledger_name: str | None
    display_order: int
    is_zone_priced: bool
    base_amount: Decimal
    hsn_sac_code: str | None
    created_at: dt.datetime
    updated_at: dt.datetime


# ══════════════════════════════════════════════════════════════════════════════
# FeeTerm
# ══════════════════════════════════════════════════════════════════════════════

class FeeTermCreate(BaseSchema):
    """
    Create a billing period for an academic year.

    term_number=1 is the first term — annual-frequency components only
    appear on invoices for term_number=1.
    """
    academic_year_id: int
    name: str              = Field(..., min_length=1, max_length=50,
                                   description="e.g. 'Term 1', 'Q2', 'Half Year'")
    due_date: dt.date      = Field(..., description="Payment due date for this term")
    start_date: dt.date | None = None
    end_date: dt.date | None   = None
    term_number: int       = Field(1, ge=1,
                                   description="Ordering within year. 1 = first term. "
                                               "Annual components apply to term_number=1 only.")
    grace_days: int        = Field(0, ge=0,
                                   description="Days after due_date before late fees apply.")

    @model_validator(mode="after")
    def validate_dates(self) -> "FeeTermCreate":
        if self.start_date and self.end_date and self.start_date > self.end_date:
            raise ValueError("start_date must be before end_date")
        return self


class FeeTermUpdate(BaseSchema):
    name: str | None           = Field(None, min_length=1, max_length=50)
    due_date: dt.date | None   = None
    start_date: dt.date | None = None
    end_date: dt.date | None   = None
    term_number: int | None    = Field(None, ge=1)
    grace_days: int | None     = Field(None, ge=0)
    is_active: bool | None     = None


class FeeTermResponse(BaseSchema):
    id: int
    school_id: int
    academic_year_id: int
    name: str
    due_date: dt.date
    start_date: dt.date | None
    end_date: dt.date | None
    term_number: int
    is_active: bool
    grace_days: int
    created_at: dt.datetime


# ══════════════════════════════════════════════════════════════════════════════
# FeeTemplateComponent  (nested in FeeTemplate Create / Response)
# ══════════════════════════════════════════════════════════════════════════════

class FeeTemplateComponentCreate(BaseSchema):
    """
    One component line inside a fee template.

    applicable_terms: list of fee_term IDs this line is charged in.
        NULL = all terms.
        [term_1_id] = annual component (e.g. uniform — term 1 only).

    gst_rate_override: overrides the component-level GST rate for this
        template only. NULL = use component.gst_rate.

    is_tax_inclusive: True = the 'amount' already includes GST.
        The invoice engine back-calculates: base = amount / (1 + rate/100).
    """
    component_id: int
    amount: MoneyAmount                   = Field(...,
                                                  description="Rupee amount for this component in this template.")
    gst_rate_override: GstRate | None     = Field(None,
                                                  description="Override component GST rate. NULL = use component default.")
    is_tax_inclusive: bool                = Field(False,
                                                  description="True = amount includes GST. Engine back-calculates base.")
    applicable_terms: list[int] | None    = Field(None,
                                                  description="fee_term IDs to apply this line. "
                                                              "NULL = all terms. [term1_id] = annual (term 1 only).")
    display_order: int                    = Field(0, ge=0)


class FeeTemplateComponentUpdate(BaseSchema):
    amount: MoneyAmount | None            = None
    gst_rate_override: GstRate | None     = None
    is_tax_inclusive: bool | None         = None
    applicable_terms: list[int] | None    = None
    display_order: int | None             = Field(None, ge=0)


class FeeTemplateComponentResponse(BaseSchema):
    id: int
    template_id: int
    component_id: int
    amount: Decimal
    gst_rate_override: Decimal | None
    is_tax_inclusive: bool
    applicable_terms: list[int] | None
    display_order: int
    # Denormalised from fee_components for display — populated via join
    component_name: str | None       = Field(None, description="fee_components.name")
    component_type: str | None       = None
    frequency: str | None            = None
    is_zone_priced: bool             = False
    component_gst_rate: Decimal | None = Field(None, description="fee_components.gst_rate — base rate before override")


# ══════════════════════════════════════════════════════════════════════════════
# FeeTemplate
# ══════════════════════════════════════════════════════════════════════════════

class FeeTemplateCreate(BaseSchema):
    """
    Create a fee template.

    Optionally include component lines (components=[...]) to set them up
    in one request. They can also be added later via the template-component endpoint.
    """
    academic_year_id: int
    name: str               = Field(..., min_length=1, max_length=100,
                                    description="e.g. 'Class 5 Boys 2025-26', 'High School Day Scholar'")
    description: str | None = Field(None, max_length=500)
    currency: str           = Field("INR", min_length=3, max_length=3)
    components: list[FeeTemplateComponentCreate] = Field(
        default_factory=list,
        description="Optional. Component lines to create with this template. "
                    "Can be added later via PATCH /fee-templates/{id}/components.",
    )


class FeeTemplateUpdate(BaseSchema):
    name: str | None         = Field(None, min_length=1, max_length=100)
    description: str | None  = None
    is_active: bool | None   = None


class FeeTemplateResponse(BaseSchema):
    id: int
    school_id: int
    academic_year_id: int
    name: str
    description: str | None
    currency: str
    total_amount: Decimal
    is_active: bool
    is_tax_inclusive: bool
    tax_percentage: Decimal
    created_at: dt.datetime
    updated_at: dt.datetime
    components: list[FeeTemplateComponentResponse] = Field(
        default_factory=list,
        description="All component lines ordered by display_order.",
    )


# ══════════════════════════════════════════════════════════════════════════════
# ClassFeeAssignment
# ══════════════════════════════════════════════════════════════════════════════

class ClassFeeAssignmentCreate(BaseSchema):
    """
    Assign a fee template to a class for a specific student segment.

    Unique constraint: (class_id, segment, academic_year_id).
    FeeStructureService raises TemplateConflictError if a duplicate exists.

    Segment resolution in InvoiceGenerationService:
        specific segment (boys/girls) > 'all' fallback.
    """
    class_id: int
    template_id: int
    academic_year_id: int
    segment: ClassFeeSegment = Field(ClassFeeSegment.ALL,
                                     description="Student segment this template applies to.")


class ClassFeeAssignmentUpdate(BaseSchema):
    template_id: int | None         = None
    segment: ClassFeeSegment | None = None
    is_active: bool | None          = None


class ClassFeeAssignmentResponse(BaseSchema):
    id: int
    school_id: int
    class_id: int
    template_id: int
    academic_year_id: int
    segment: ClassFeeSegment
    is_active: bool
    created_at: dt.datetime
    updated_at: dt.datetime
    # Denormalised for display — populated via join
    template_name: str | None  = Field(None, description="fee_templates.name")
    class_name: str | None     = Field(None, description="e.g. 'Grade 5 - A'")


# ══════════════════════════════════════════════════════════════════════════════
# FeePaymentPolicy
# ══════════════════════════════════════════════════════════════════════════════

class FeePaymentPolicyCreate(BaseSchema):
    """
    Create the payment policy for a school + academic year.

    UNIQUE: one row per (school_id, academic_year_id).
    IMMUTABLE: FeeStructureService raises PolicyLockedError on any update
    attempt once issued invoices exist for that school+year.

    Both allow_partial_payment and partial payment sub-fields apply only
    when the school has explicitly enabled partial payments.
    """
    academic_year_id: int

    # Mode
    payment_mode: FeePaymentMode = Field(FeePaymentMode.TERM_BASED)

    # Partial payment configuration
    allow_partial_payment: bool               = Field(False)
    partial_requires_approval: bool           = Field(True)
    min_partial_payment_pct: PercentField | None = Field(
        None,
        description="Minimum % of invoice total per payment. NULL = any amount. Must be > 0 if set.",
    )
    partial_allocation_method: FeePartialAllocationMethod = Field(
        FeePartialAllocationMethod.SCHOOL_CHOICE
    )

    # Late fee configuration
    late_fee_type: FeeLaFeeType   = Field(FeeLaFeeType.FLAT_PER_DAY)
    late_fee_value: MoneyAmount    = Field(Decimal("0.00"),
                                           description="₹/day (flat_per_day) or % of outstanding/month (pct_per_month).")
    late_fee_grace_days: int       = Field(0, ge=0,
                                           description="Days after due_date before late fees start accruing.")
    late_fee_max_cap: MoneyAmount | None = Field(None,
                                                  description="Hard ₹ cap on total late fee per invoice. NULL = no cap.")

    @field_validator("min_partial_payment_pct")
    @classmethod
    def pct_must_be_positive(cls, v: Decimal | None) -> Decimal | None:
        if v is not None and v <= 0:
            raise ValueError("min_partial_payment_pct must be > 0 when set")
        return v

    @model_validator(mode="after")
    def check_partial_consistency(self) -> "FeePaymentPolicyCreate":
        if self.min_partial_payment_pct is not None and not self.allow_partial_payment:
            raise ValueError(
                "min_partial_payment_pct cannot be set when allow_partial_payment is False"
            )
        return self


class FeePaymentPolicyUpdate(BaseSchema):
    """
    PATCH body.
    FeeStructureService raises PolicyLockedError if issued invoices exist.
    """
    payment_mode: FeePaymentMode | None                   = None
    allow_partial_payment: bool | None                    = None
    partial_requires_approval: bool | None                = None
    min_partial_payment_pct: PercentField | None          = None
    partial_allocation_method: FeePartialAllocationMethod | None = None
    late_fee_type: FeeLaFeeType | None                    = None
    late_fee_value: MoneyAmount | None                    = None
    late_fee_grace_days: int | None                       = Field(None, ge=0)
    late_fee_max_cap: MoneyAmount | None                  = None
    is_active: bool | None                                = None


class FeePaymentPolicyResponse(BaseSchema):
    id: int
    school_id: int
    academic_year_id: int
    payment_mode: FeePaymentMode
    allow_partial_payment: bool
    partial_requires_approval: bool
    min_partial_payment_pct: Decimal | None
    partial_allocation_method: FeePartialAllocationMethod
    late_fee_type: FeeLaFeeType
    late_fee_value: Decimal
    late_fee_grace_days: int
    late_fee_max_cap: Decimal | None
    is_active: bool
    created_at: dt.datetime
    updated_at: dt.datetime