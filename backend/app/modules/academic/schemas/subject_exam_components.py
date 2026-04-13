"""
SubjectExamComponent Schemas — API Contracts (Enterprise-Grade)

Defines the sub-components (Theory, Practical, Internal, etc.) that make up
a subject for a given exam type and grade range.

Strict validation:
  - Literal enums for component_type and aggregation_strategy
  - Decimal precision enforcement for max_marks, min_passing_marks, weightage
  - Cross-field validators: grade_level_min ≤ max, passing_marks ≤ max_marks
  - Weightage sum validation in bulk create
  - extra="forbid" on all input schemas

Aligned with:
  - Model:  app.modules.academic.models.subject_exam_components.SubjectExamComponent
  - Table:  subject_exam_components
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator, model_validator

from app.modules.academic.schemas.marks import _validate_marks_decimal


# ── Enums as Literals (matching DB enums) ────────────────────────────

ComponentType = Literal[
    "theory", "practical", "internal", "project",
    "oral", "portfolio", "activity", "other",
]

AggregationStrategy = Literal["SUM", "WEIGHTED", "BEST_OF", "AVERAGE", "FORMULA"]


# ======================================================================
# Create
# ======================================================================

class SubjectExamComponentCreate(BaseModel):
    """Payload for creating a subject exam component."""

    model_config = ConfigDict(extra="forbid")

    subject_id: int = Field(..., description="FK to subjects.subject_id")
    exam_type_id: int | None = Field(
        default=None,
        description="FK to exam_types. NULL = applies to ALL exam types for this subject",
    )
    component_name: str = Field(
        ..., min_length=1, max_length=100,
        description="e.g. 'Theory', 'Practical', 'Internal Assessment', 'Oral'",
    )
    component_type: ComponentType = Field(
        default="theory",
        description="Categorization of the component",
    )
    max_marks: Decimal = Field(
        ..., gt=0, le=Decimal("9999.99"),
        description="Maximum marks for this component",
    )
    min_passing_marks: Decimal | None = Field(
        default=None, ge=0, le=Decimal("9999.99"),
        description="Min marks to pass this component independently. NULL = no separate pass requirement",
    )
    weightage: Decimal | None = Field(
        default=None, ge=0, le=100,
        description="Weightage percentage for aggregation (0-100)",
    )
    calculation_type: AggregationStrategy = Field(
        default="SUM",
        description="How this component's marks contribute to the total",
    )
    grade_level_min: int = Field(
        default=1, ge=-2, le=12,
        description="Min grade level this component applies to (-2=Nursery to 12)",
    )
    grade_level_max: int = Field(
        default=12, ge=-2, le=12,
        description="Max grade level this component applies to (-2=Nursery to 12)",
    )
    display_order: int = Field(
        default=0, ge=0, le=100,
        description="Display order within the subject row on a report card",
    )
    is_external_examiner: bool = Field(
        default=False,
        description="Whether an external CBSE examiner is involved (Class 12 practicals)",
    )
    is_mandatory: bool = Field(
        default=True,
        description="Whether this component is mandatory for marks entry",
    )
    is_active: bool = Field(default=True)

    @field_validator("max_marks")
    @classmethod
    def _validate_max_marks(cls, v: Decimal) -> Decimal:
        result = _validate_marks_decimal(v, "max_marks")
        assert result is not None  # noqa: S101
        return result

    @field_validator("min_passing_marks")
    @classmethod
    def _validate_min_passing(cls, v: Decimal | None) -> Decimal | None:
        return _validate_marks_decimal(v, "min_passing_marks")

    @field_validator("weightage")
    @classmethod
    def _validate_weightage(cls, v: Decimal | None) -> Decimal | None:
        return _validate_marks_decimal(v, "weightage")

    @model_validator(mode="after")
    def _validate_ranges(self) -> "SubjectExamComponentCreate":
        if self.grade_level_min > self.grade_level_max:
            msg = "grade_level_min must be ≤ grade_level_max"
            raise ValueError(msg)
        if (
            self.min_passing_marks is not None
            and self.min_passing_marks > self.max_marks
        ):
            msg = "min_passing_marks must be ≤ max_marks"
            raise ValueError(msg)
        return self


# ======================================================================
# Update
# ======================================================================

class SubjectExamComponentUpdate(BaseModel):
    """Partial update payload for a subject exam component."""

    model_config = ConfigDict(extra="forbid")

    component_name: str | None = Field(default=None, min_length=1, max_length=100)
    component_type: ComponentType | None = Field(default=None)
    max_marks: Decimal | None = Field(default=None, gt=0, le=Decimal("9999.99"))
    min_passing_marks: Decimal | None = Field(default=None, ge=0, le=Decimal("9999.99"))
    weightage: Decimal | None = Field(default=None, ge=0, le=100)
    calculation_type: AggregationStrategy | None = Field(default=None)
    grade_level_min: int | None = Field(default=None, ge=-2, le=12)
    grade_level_max: int | None = Field(default=None, ge=-2, le=12)
    display_order: int | None = Field(default=None, ge=0, le=100)
    is_external_examiner: bool | None = Field(default=None)
    is_mandatory: bool | None = Field(default=None)
    is_active: bool | None = Field(default=None)

    @field_validator("max_marks")
    @classmethod
    def _validate_max_marks(cls, v: Decimal | None) -> Decimal | None:
        return _validate_marks_decimal(v, "max_marks")

    @field_validator("min_passing_marks")
    @classmethod
    def _validate_min_passing(cls, v: Decimal | None) -> Decimal | None:
        return _validate_marks_decimal(v, "min_passing_marks")

    @field_validator("weightage")
    @classmethod
    def _validate_weightage(cls, v: Decimal | None) -> Decimal | None:
        return _validate_marks_decimal(v, "weightage")

    @model_validator(mode="after")
    def _validate_partial_ranges(self) -> "SubjectExamComponentUpdate":
        if (
            self.grade_level_min is not None
            and self.grade_level_max is not None
            and self.grade_level_min > self.grade_level_max
        ):
            msg = "grade_level_min must be ≤ grade_level_max"
            raise ValueError(msg)
        if (
            self.min_passing_marks is not None
            and self.max_marks is not None
            and self.min_passing_marks > self.max_marks
        ):
            msg = "min_passing_marks must be ≤ max_marks"
            raise ValueError(msg)
        return self


# ======================================================================
# Response
# ======================================================================

class SubjectExamComponentResponse(BaseModel):
    """Full representation of a subject exam component."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: int
    subject_id: int
    exam_type_id: int | None
    component_name: str
    component_type: str
    max_marks: Decimal
    min_passing_marks: Decimal | None
    weightage: Decimal | None
    calculation_type: str
    grade_level_min: int
    grade_level_max: int
    display_order: int
    is_external_examiner: bool
    is_mandatory: bool
    is_active: bool
    created_at: dt.datetime | None
    updated_at: dt.datetime | None

    @field_validator("max_marks", "min_passing_marks", "weightage")
    @classmethod
    def _validate_resp_decimals(
        cls, v: Decimal | None, info: ValidationInfo,
    ) -> Decimal | None:
        return _validate_marks_decimal(v, info.field_name or "decimal")


# ======================================================================
# Bulk Create
# ======================================================================

class SubjectExamComponentBulkCreate(BaseModel):
    """Payload for creating multiple components at once (e.g. Theory + Practical for a subject).

    Validates that total weightage across components does not exceed 100
    when WEIGHTED aggregation is used.
    """

    model_config = ConfigDict(extra="forbid")

    components: list[SubjectExamComponentCreate] = Field(
        ..., min_length=1, max_length=20,
        description="List of components to create for a subject",
    )

    @model_validator(mode="after")
    def _validate_total_weightage(self) -> "SubjectExamComponentBulkCreate":
        """Ensure total weightage does not exceed 100 for weighted components."""
        seen_names: set[str] = set()
        for c in self.components:
            name_key = c.component_name.strip().casefold()
            if name_key in seen_names:
                msg = f"Duplicate component_name {c.component_name!r} in bulk create"
                raise ValueError(msg)
            seen_names.add(name_key)
        weighted_components = [
            c for c in self.components
            if c.calculation_type == "WEIGHTED" and c.weightage is not None
        ]
        if weighted_components:
            total = sum(c.weightage for c in weighted_components)  # type: ignore[union-attr]
            if total > Decimal("100"):
                msg = f"Total weightage of WEIGHTED components ({total}) exceeds 100"
                raise ValueError(msg)
        return self
