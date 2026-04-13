"""
ExamType Schemas — API Contracts (Enterprise-Grade)

Enhanced with term_number, sequence_order, and assessment_category
to support the Academic Engine's assessment plan system.

Strict validation:
  - Literal enum for assessment_category (matching DB enum)
  - Decimal precision enforcement for weightage (0-100, 2dp)
  - Constrained term_number (1 or 2)
  - Constrained sequence_order (1-20)
  - extra="forbid" on all input schemas
  - code is NOT NULL in DB — required in Create
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator

from app.modules.academic.schemas.marks import _validate_marks_decimal


# ── Assessment Category (matching DB enum) ───────────────────────────

AssessmentCategory = Literal[
    "formative", "summative", "unit_test", "practical", "other",
]


# ======================================================================
# Create
# ======================================================================

class ExamTypeCreate(BaseModel):
    """Payload for creating a new exam type."""

    model_config = ConfigDict(extra="forbid")

    type_name: str = Field(..., min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=2000)
    code: str = Field(
        ..., min_length=1, max_length=50,
        description="Unique exam type code (e.g. 'FA1', 'SA2'). Required by DB.",
    )
    weightage: Decimal | None = Field(
        default=None, ge=0, le=100,
        description="Percentage weightage toward annual total (0-100)",
    )
    term_number: int | None = Field(
        default=None, ge=1, le=2,
        description="Which academic term: 1 = first half, 2 = second half. NULL = not term-specific",
    )
    sequence_order: int | None = Field(
        default=None, ge=1, le=20,
        description="Order within the year: FA1=1, FA2=2, SA1=3, FA3=4, FA4=5, SA2=6",
    )
    assessment_category: AssessmentCategory = Field(
        default="formative",
        description="Type classification: formative, summative, unit_test, practical, other",
    )
    is_active: bool = Field(default=True)

    @field_validator("weightage")
    @classmethod
    def _validate_weightage(cls, v: Decimal | None) -> Decimal | None:
        return _validate_marks_decimal(v, "weightage")


# ======================================================================
# Update
# ======================================================================

class ExamTypeUpdate(BaseModel):
    """Partial update payload for an exam type."""

    model_config = ConfigDict(extra="forbid")

    type_name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=2000)
    code: str | None = Field(default=None, min_length=1, max_length=50)
    weightage: Decimal | None = Field(
        default=None, ge=0, le=100,
    )
    term_number: int | None = Field(default=None, ge=1, le=2)
    sequence_order: int | None = Field(default=None, ge=1, le=20)
    assessment_category: AssessmentCategory | None = Field(default=None)
    is_active: bool | None = Field(default=None)

    @field_validator("weightage")
    @classmethod
    def _validate_weightage(cls, v: Decimal | None) -> Decimal | None:
        return _validate_marks_decimal(v, "weightage")


# ======================================================================
# Response
# ======================================================================

class ExamTypeResponse(BaseModel):
    """Full exam type representation."""

    model_config = ConfigDict(from_attributes=True)

    exam_type_id: int
    school_id: int
    type_name: str
    description: str | None
    code: str | None
    weightage: Decimal | None
    term_number: int | None
    sequence_order: int | None
    assessment_category: str
    is_active: bool | None
    created_at: dt.datetime | None

    @field_validator("weightage")
    @classmethod
    def _validate_weightage_resp(
        cls, v: Decimal | None, info: ValidationInfo,
    ) -> Decimal | None:
        return _validate_marks_decimal(v, info.field_name or "weightage")