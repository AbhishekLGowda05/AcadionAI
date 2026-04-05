"""
Finance Module — Fee Structure Clone Schemas (Gap 4)
=====================================================

FeeCloneRequest    — Body for POST /fee-structure/clone-year
FeeCloneResult     — Detailed result of clone operation
FeeCloneWarning    — Non-fatal issue (e.g. no matching class in target year)
"""

from __future__ import annotations

from decimal import Decimal
from typing import Annotated

from pydantic import Field, field_validator, model_validator

from app.modules.finance.schemas.base import BaseSchema


class FeeCloneRequest(BaseSchema):
    """
    Body for POST /fee-structure/clone-year

    Clones the complete fee structure (templates, template components, fee terms,
    and class-to-template assignments) from one academic year to another.

    Fee components are NOT cloned — they are school-level and already shared
    across all years.

    FeePaymentPolicy is NOT cloned — admin must create it fresh for the new
    year because late fee rules, partial payment settings, and payment mode
    may change year-to-year.
    """
    source_academic_year_id: int = Field(
        ...,
        description="Academic year to clone FROM (must exist and belong to this school).",
    )
    target_academic_year_id: int = Field(
        ...,
        description=(
            "Academic year to clone INTO (must exist and belong to this school). "
            "Must be different from source_academic_year_id."
        ),
    )
    price_increase_pct: Decimal = Field(
        default=Decimal("0.00"),
        ge=Decimal("-50.00"),
        le=Decimal("100.00"),
        description=(
            "Percentage to increase all component amounts. "
            "0 = exact copy. 10 = 10% increase. -10 = 10% decrease. "
            "Amounts are rounded to the nearest rupee after increase."
        ),
    )
    overwrite_existing: bool = Field(
        default=False,
        description=(
            "If True and a template with the same name already exists in the target "
            "year, skip it (do not overwrite). "
            "If False (default), skip existing templates silently."
        ),
    )

    @field_validator("price_increase_pct")
    @classmethod
    def validate_pct(cls, v: Decimal) -> Decimal:
        return v.quantize(Decimal("0.01"))

    @model_validator(mode="after")
    def source_and_target_must_differ(self) -> "FeeCloneRequest":
        if self.source_academic_year_id == self.target_academic_year_id:
            raise ValueError(
                "source_academic_year_id and target_academic_year_id must be different. "
                "Cannot clone a year into itself."
            )
        return self


class FeeCloneWarning(BaseSchema):
    """
    A non-fatal issue encountered during cloning.
    Clone continues — these are informational.
    """
    entity_type: str = Field(
        ...,
        description="e.g. 'ClassAssignment', 'FeeTerm'",
    )
    entity_name: str = Field(
        ...,
        description="Human-readable name of the entity that caused the warning.",
    )
    message: str = Field(
        ...,
        description="Explanation of what was skipped and why.",
    )


class FeeCloneResult(BaseSchema):
    """
    Detailed outcome of the clone operation.

    Returned by POST /fee-structure/clone-year.
    """
    source_academic_year_id: int
    target_academic_year_id: int
    price_increase_pct: Decimal

    # Counts of what was created
    templates_cloned: int = Field(
        ...,
        description="Number of fee_templates created in the target year.",
    )
    template_components_cloned: int = Field(
        ...,
        description="Number of fee_template_components created in the target year.",
    )
    terms_cloned: int = Field(
        ...,
        description="Number of fee_terms created in the target year.",
    )
    class_assignments_cloned: int = Field(
        ...,
        description=(
            "Number of class_fee_structure rows created in the target year. "
            "Less than templates_cloned when some target-year classes don't exist yet."
        ),
    )
    templates_skipped: int = Field(
        default=0,
        description="Templates skipped because they already existed in the target year.",
    )
    terms_skipped: int = Field(
        default=0,
        description="Fee terms skipped because they already existed in the target year.",
    )

    # Non-fatal warnings
    warnings: list[FeeCloneWarning] = Field(
        default_factory=list,
        description=(
            "Non-fatal issues. E.g. a class from the source year has no "
            "matching class in the target year — assignment was skipped."
        ),
    )

    @property
    def total_created(self) -> int:
        return (
            self.templates_cloned
            + self.template_components_cloned
            + self.terms_cloned
            + self.class_assignments_cloned
        )