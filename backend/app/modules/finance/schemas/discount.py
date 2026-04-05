"""
Finance Module — Discount & Override Schemas
=============================================

Covers:
    Discount            — Reusable discount definition (percentage or flat, template or component scope)
    StudentFeeDiscount  — Assigns a discount to a student for an academic year
    StudentFeeOverride  — Per-student component override (remove or amount_override)

Validation rules enforced at schema layer:
    Discount.value         > 0 always.
    Discount.type=percentage → value ≤ 100.
    Discount.component_id required when scope='component', must be NULL when scope='template'.
    StudentFeeOverride.override_amount:
        type='remove'          → must be NULL.
        type='amount_override' → must be set, ≥ 0. (0.00 is valid = ₹0 / full waiver.)
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Literal

from pydantic import Field, field_validator, model_validator

from app.modules.finance.enums import FeeDiscountScope, FeeOverrideType
from app.modules.finance.schemas.base import BaseSchema


# ══════════════════════════════════════════════════════════════════════════════
# Discount
# ══════════════════════════════════════════════════════════════════════════════

class DiscountCreate(BaseSchema):
    """
    Create a reusable discount definition.

    type='percentage' → value is a percentage (e.g. 10 = 10%). Must be ≤ 100.
    type='flat'       → value is a fixed ₹ amount (e.g. 500 = ₹500 off).

    scope='template'  → applied to the invoice total. component_id must be NULL.
    scope='component' → applied to a single component line. component_id required.

    applicable_months: list of calendar month numbers (1=Jan, 12=Dec).
        NULL = active all year.
        e.g. [4,5,6,7] = April–July concession.

    applicable_terms: list of fee_term IDs.
        NULL = all terms.

    max_discount_amount: hard ₹ cap on computed discount. NULL = no cap.
        e.g. percentage=10 but max_discount_amount=500 means maximum ₹500 deducted.
    """
    name: str                              = Field(..., min_length=1, max_length=100)
    description: str | None                = Field(None, max_length=500)
    type: Literal["percentage", "flat"]    = Field(...,
                                                   description="'percentage' = % of base. 'flat' = fixed ₹ amount.")
    value: Decimal                         = Field(..., gt=Decimal("0"),
                                                   description="> 0. Percentage: max 100. Flat: any positive ₹ value.")
    scope: FeeDiscountScope                = Field(FeeDiscountScope.TEMPLATE)
    component_id: int | None               = Field(None,
                                                   description="Required when scope='component'. Must be NULL when scope='template'.")
    applicable_months: list[int] | None    = Field(None,
                                                   description="Month numbers 1–12. NULL = all year. e.g. [4,5,6,7] = Apr–Jul.")
    applicable_terms: list[int] | None     = Field(None,
                                                   description="fee_term IDs. NULL = all terms.")
    max_discount_amount: Decimal | None = Field(None, ge=Decimal("0.00"),
                                                    description="Hard ₹ cap on computed discount. NULL = no cap.")

    @field_validator("applicable_months")
    @classmethod
    def validate_month_numbers(cls, v: list[int] | None) -> list[int] | None:
        if v is not None:
            invalid = [m for m in v if m < 1 or m > 12]
            if invalid:
                raise ValueError(f"Invalid month numbers: {invalid}. Must be 1–12.")
            return sorted(set(v))
        return v

    @field_validator("value", "max_discount_amount")
    @classmethod
    def validate_money_precision(cls, v: Decimal | None) -> Decimal | None:
        if v is None:
            return v
        if v.as_tuple().exponent < -2:
            raise ValueError("Amount supports at most 2 decimal places")
        return v

    @model_validator(mode="after")
    def validate_scope_consistency(self) -> "DiscountCreate":
        if self.scope == FeeDiscountScope.COMPONENT and self.component_id is None:
            raise ValueError("component_id is required when scope='component'")
        if self.scope == FeeDiscountScope.TEMPLATE and self.component_id is not None:
            raise ValueError("component_id must be NULL when scope='template'")
        if self.type == "percentage" and self.value > 100:
            raise ValueError("Percentage discount value cannot exceed 100")
        return self


class DiscountUpdate(BaseSchema):
    """
    PATCH body.
    NOTE: scope and component_id cannot be changed once students are assigned to this discount.
    FeeStructureService raises DiscountLockedError on violation.
    """
    name: str | None                       = Field(None, min_length=1, max_length=100)
    description: str | None                = None
    value: Decimal | None                  = Field(None, gt=Decimal("0"))
    applicable_months: list[int] | None    = None
    applicable_terms: list[int] | None     = None
    max_discount_amount: Decimal | None = Field(None, ge=Decimal("0.00"))
    is_active: bool | None                 = None

    @field_validator("value", "max_discount_amount")
    @classmethod
    def validate_money_precision(cls, v: Decimal | None) -> Decimal | None:
        if v is None:
            return v
        if v.as_tuple().exponent < -2:
            raise ValueError("Amount supports at most 2 decimal places")
        return v


class DiscountResponse(BaseSchema):
    id: int
    school_id: int
    name: str
    description: str | None
    type: str
    value: Decimal
    scope: FeeDiscountScope
    component_id: int | None
    applicable_months: list[int] | None
    applicable_terms: list[int] | None
    max_discount_amount: Decimal | None
    is_active: bool
    created_at: dt.datetime
    # Denormalised — populated via join when scope='component'
    component_name: str | None = Field(None, description="fee_components.name when scope='component'")


# ══════════════════════════════════════════════════════════════════════════════
# StudentFeeDiscount
# ══════════════════════════════════════════════════════════════════════════════

class StudentFeeDiscountCreate(BaseSchema):
    """
    Assign an existing discount to a specific student for an academic year.

    After assignment, the discount is applied automatically during
    invoice generation for that student + year.
    """
    student_id: int
    discount_id: int
    academic_year_id: int
    reason: str | None          = Field(None, max_length=500,
                                        description="e.g. 'Staff child – employee ID attached'")
    valid_from: dt.date | None  = Field(None, description="NULL = effective immediately")
    valid_to: dt.date | None    = Field(None, description="NULL = entire academic year")

    @model_validator(mode="after")
    def validate_validity_range(self) -> "StudentFeeDiscountCreate":
        if self.valid_from and self.valid_to and self.valid_from > self.valid_to:
            raise ValueError("valid_from must be before valid_to")
        return self


class StudentFeeDiscountResponse(BaseSchema):
    id: int
    student_id: int
    discount_id: int
    academic_year_id: int
    reason: str | None
    component_id: int | None
    invoice_id: int | None
    amount_deducted: Decimal | None
    valid_from: dt.date | None
    valid_to: dt.date | None
    created_at: dt.datetime
    # Denormalised
    discount_name: str | None      = None
    discount_type: str | None      = None
    discount_value: Decimal | None = None
    discount_scope: str | None     = None


# ══════════════════════════════════════════════════════════════════════════════
# StudentFeeOverride
# ══════════════════════════════════════════════════════════════════════════════

class StudentFeeOverrideCreate(BaseSchema):
    """
    Create a per-student fee component override for an academic year.

    override_type='remove':
        Exclude this component from ALL invoices for this student this year.
        override_amount MUST be NULL.
        Use case: student doesn't use school transport.

    override_type='amount_override':
        Charge override_amount instead of the template amount.
        override_amount MUST be set. 0.00 is valid (= full waiver without discount record).
        Use case: student in Zone B pays ₹800 instead of template's ₹1,200.

    DB CHECK constraint enforces these rules at the database level too.
    Unique constraint: (student_id, academic_year_id, component_id).
    """
    student_id: int
    academic_year_id: int
    component_id: int
    override_type: FeeOverrideType
    override_amount: Decimal | None = Field(
        None,
        ge=Decimal("0.00"),
        description="Required when type='amount_override'. 0.00 = ₹0 (full waiver). "
                    "NULL when type='remove'.",
    )
    reason: str | None              = Field(None, max_length=500)
    effective_from: dt.date | None  = Field(None, description="NULL = effective today")
    effective_to: dt.date | None    = Field(None, description="NULL = entire academic year")

    @model_validator(mode="after")
    def validate_override_consistency(self) -> "StudentFeeOverrideCreate":
        if self.override_type == FeeOverrideType.REMOVE and self.override_amount is not None:
            raise ValueError("override_amount must be NULL when override_type='remove'")
        if self.override_type == FeeOverrideType.AMOUNT_OVERRIDE and self.override_amount is None:
            raise ValueError("override_amount is required when override_type='amount_override'")
        if self.override_amount is not None and self.override_amount.as_tuple().exponent < -2:
            raise ValueError("override_amount supports at most 2 decimal places")
        if self.effective_from and self.effective_to and self.effective_from > self.effective_to:
            raise ValueError("effective_from must be before effective_to")
        return self


class StudentFeeOverrideUpdate(BaseSchema):
    """
    PATCH body.
    Cannot change override_type or component_id.
    To change those: deactivate (is_active=False) and create a new override.
    """
    is_active: bool | None        = None
    effective_to: dt.date | None  = None
    reason: str | None            = None


class StudentFeeOverrideResponse(BaseSchema):
    id: int
    school_id: int
    student_id: int
    academic_year_id: int
    component_id: int
    override_type: FeeOverrideType
    override_amount: Decimal | None
    reason: str | None
    effective_from: dt.date
    effective_to: dt.date | None
    is_active: bool
    created_at: dt.datetime
    # Denormalised
    component_name: str | None = Field(None, description="fee_components.name")
    component_type: str | None = None
