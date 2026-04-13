"""
GradeDefinition Schemas — API Contracts (Enterprise-Grade)

Strict validation:
  - Decimal precision enforcement for percentages and grade_point
  - Cross-field validation: min_percentage ≤ max_percentage
  - extra="forbid" on all input schemas
  - Grade point bounded (0-10 for Indian education system)
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator, model_validator

from app.modules.academic.schemas.marks import _validate_marks_decimal


class GradeDefinitionCreate(BaseModel):
    """Payload for creating a grade definition within a grading scale."""

    model_config = ConfigDict(extra="forbid")

    scale_id: int = Field(..., description="FK to grading_scales.id")
    academic_year_id: int | None = Field(default=None)
    grade_name: str = Field(..., min_length=1, max_length=20)
    min_percentage: Decimal = Field(..., ge=0, le=100)
    max_percentage: Decimal = Field(..., ge=0, le=100)
    grade_point: Decimal | None = Field(
        default=None, ge=0, le=Decimal("10.00"),
        description="Grade point value (0-10 scale for Indian systems)",
    )
    description: str | None = Field(default=None, max_length=500)
    is_pass: bool = Field(default=True)

    @field_validator("min_percentage")
    @classmethod
    def _validate_min_pct(cls, v: Decimal) -> Decimal:
        result = _validate_marks_decimal(v, "min_percentage")
        assert result is not None  # noqa: S101
        return result

    @field_validator("max_percentage")
    @classmethod
    def _validate_max_pct(cls, v: Decimal) -> Decimal:
        result = _validate_marks_decimal(v, "max_percentage")
        assert result is not None  # noqa: S101
        return result

    @field_validator("grade_point")
    @classmethod
    def _validate_grade_point(cls, v: Decimal | None) -> Decimal | None:
        return _validate_marks_decimal(v, "grade_point")

    @model_validator(mode="after")
    def _validate_percentage_range(self) -> "GradeDefinitionCreate":
        if self.min_percentage > self.max_percentage:
            msg = "min_percentage must be ≤ max_percentage"
            raise ValueError(msg)
        return self


class GradeDefinitionUpdate(BaseModel):
    """Partial update for a grade definition."""

    model_config = ConfigDict(extra="forbid")

    grade_name: str | None = Field(default=None, min_length=1, max_length=20)
    min_percentage: Decimal | None = Field(default=None, ge=0, le=100)
    max_percentage: Decimal | None = Field(default=None, ge=0, le=100)
    grade_point: Decimal | None = Field(
        default=None, ge=0, le=Decimal("10.00"),
    )
    description: str | None = Field(default=None, max_length=500)
    is_pass: bool | None = Field(default=None)

    @field_validator("min_percentage")
    @classmethod
    def _validate_min_pct_u(cls, v: Decimal | None) -> Decimal | None:
        return _validate_marks_decimal(v, "min_percentage")

    @field_validator("max_percentage")
    @classmethod
    def _validate_max_pct_u(cls, v: Decimal | None) -> Decimal | None:
        return _validate_marks_decimal(v, "max_percentage")

    @field_validator("grade_point")
    @classmethod
    def _validate_grade_point_u(cls, v: Decimal | None) -> Decimal | None:
        return _validate_marks_decimal(v, "grade_point")

    @model_validator(mode="after")
    def _validate_percentage_range(self) -> "GradeDefinitionUpdate":
        if (
            self.min_percentage is not None
            and self.max_percentage is not None
            and self.min_percentage > self.max_percentage
        ):
            msg = "min_percentage must be ≤ max_percentage"
            raise ValueError(msg)
        return self


class GradeDefinitionResponse(BaseModel):
    """Full grade definition representation."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: int
    scale_id: int
    academic_year_id: int | None
    grade_name: str
    min_percentage: Decimal
    max_percentage: Decimal
    grade_point: Decimal | None
    description: str | None
    is_pass: bool | None
    created_at: dt.datetime | None

    @field_validator("min_percentage", "max_percentage")
    @classmethod
    def _validate_pct_resp(
        cls, v: Decimal, info: ValidationInfo,
    ) -> Decimal:
        result = _validate_marks_decimal(v, info.field_name or "percentage")
        assert result is not None  # noqa: S101
        return result

    @field_validator("grade_point")
    @classmethod
    def _validate_gp_resp(cls, v: Decimal | None) -> Decimal | None:
        return _validate_marks_decimal(v, "grade_point")