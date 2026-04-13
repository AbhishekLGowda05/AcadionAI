"""
GradingScale Schemas — API Contracts (Enterprise-Grade)

Strict validation:
  - Literal enum for scale_type (matching DB CHECK constraint)
  - Decimal precision enforcement
  - Cross-field validation: min_value ≤ max_value
  - extra="forbid" on all input schemas
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator, model_validator

from app.modules.academic.schemas.marks import _validate_marks_decimal

# ── Scale Type (matching DB CHECK constraint) ────────────────────────

ScaleType = Literal["percentage", "gpa", "letter", "custom"]


class GradingScaleCreate(BaseModel):
    """Payload for creating a new grading scale."""

    model_config = ConfigDict(extra="forbid")

    academic_year_id: int | None = Field(default=None)
    name: str = Field(..., min_length=1, max_length=255)
    scale_type: ScaleType | None = Field(default=None)
    min_value: Decimal | None = Field(default=None, ge=0)
    max_value: Decimal | None = Field(default=None, ge=0)
    is_active: bool = Field(default=True)

    @field_validator("min_value")
    @classmethod
    def _validate_min_value(cls, v: Decimal | None) -> Decimal | None:
        return _validate_marks_decimal(v, "min_value")

    @field_validator("max_value")
    @classmethod
    def _validate_max_value(cls, v: Decimal | None) -> Decimal | None:
        return _validate_marks_decimal(v, "max_value")

    @model_validator(mode="after")
    def _validate_range(self) -> "GradingScaleCreate":
        if (self.min_value is None) ^ (self.max_value is None):
            msg = "min_value and max_value must both be provided or both omitted"
            raise ValueError(msg)
        if (
            self.min_value is not None
            and self.max_value is not None
            and self.min_value > self.max_value
        ):
            msg = "min_value must be ≤ max_value"
            raise ValueError(msg)
        return self


class GradingScaleUpdate(BaseModel):
    """Partial update for a grading scale."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=255)
    scale_type: ScaleType | None = Field(default=None)
    min_value: Decimal | None = Field(default=None, ge=0)
    max_value: Decimal | None = Field(default=None, ge=0)
    is_active: bool | None = Field(default=None)

    @field_validator("min_value")
    @classmethod
    def _validate_min_value_u(cls, v: Decimal | None) -> Decimal | None:
        return _validate_marks_decimal(v, "min_value")

    @field_validator("max_value")
    @classmethod
    def _validate_max_value_u(cls, v: Decimal | None) -> Decimal | None:
        return _validate_marks_decimal(v, "max_value")

    @model_validator(mode="after")
    def _validate_range(self) -> "GradingScaleUpdate":
        if (self.min_value is None) ^ (self.max_value is None):
            msg = "min_value and max_value must both be provided or both omitted"
            raise ValueError(msg)
        if (
            self.min_value is not None
            and self.max_value is not None
            and self.min_value > self.max_value
        ):
            msg = "min_value must be ≤ max_value"
            raise ValueError(msg)
        return self


class GradingScaleResponse(BaseModel):
    """Full grading scale representation."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: int
    academic_year_id: int | None
    name: str
    scale_type: str | None
    min_value: Decimal | None
    max_value: Decimal | None
    is_active: bool | None
    created_at: dt.datetime | None

    @field_validator("min_value", "max_value")
    @classmethod
    def _validate_resp_bounds(
        cls, v: Decimal | None, info: ValidationInfo,
    ) -> Decimal | None:
        return _validate_marks_decimal(v, info.field_name or "value")