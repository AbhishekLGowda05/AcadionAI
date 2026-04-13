"""
ExamSubjectScope Schemas — API Contracts (Enterprise-Grade)

Records which subjects are expected for marks entry in a given exam for
a given class. Auto-populated when an exam is created. Teachers see this
as their pre-populated marks entry checklist.

Strict validation:
  - Decimal precision enforcement for max_marks_override
  - max_marks_override > 0 when provided
  - extra="forbid" on all input schemas

Aligned with:
  - Model:  app.modules.academic.models.exam_subject_scope.ExamSubjectScope
  - Table:  exam_subject_scope
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.modules.academic.schemas.marks import _validate_marks_decimal


# ======================================================================
# Create
# ======================================================================

class ExamSubjectScopeCreate(BaseModel):
    """Payload for manually adding a subject to an exam's scope."""

    model_config = ConfigDict(extra="forbid")

    exam_id: int = Field(..., description="FK to exams.id")
    class_id: int = Field(..., description="FK to classes.class_id")
    subject_id: int = Field(..., description="FK to subjects.subject_id")
    academic_year_id: int = Field(..., description="FK to academic_years.id")
    max_marks_override: Decimal | None = Field(
        default=None, gt=0, le=Decimal("9999.99"),
        description="Override max_marks for this specific exam+class+subject. "
                    "NULL = use component or exam defaults",
    )
    is_active: bool = Field(default=True)

    @field_validator("max_marks_override")
    @classmethod
    def _validate_override(cls, v: Decimal | None) -> Decimal | None:
        return _validate_marks_decimal(v, "max_marks_override")


# ======================================================================
# Update
# ======================================================================

class ExamSubjectScopeUpdate(BaseModel):
    """Partial update for an exam subject scope entry."""

    model_config = ConfigDict(extra="forbid")

    max_marks_override: Decimal | None = Field(
        default=None, gt=0, le=Decimal("9999.99"),
    )
    is_active: bool | None = Field(default=None)

    @field_validator("max_marks_override")
    @classmethod
    def _validate_override(cls, v: Decimal | None) -> Decimal | None:
        return _validate_marks_decimal(v, "max_marks_override")


# ======================================================================
# Response
# ======================================================================

class ExamSubjectScopeResponse(BaseModel):
    """Full representation of an exam subject scope entry."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: int
    academic_year_id: int
    exam_id: int
    class_id: int
    subject_id: int
    max_marks_override: Decimal | None
    is_active: bool
    created_at: dt.datetime

    @field_validator("max_marks_override")
    @classmethod
    def _validate_resp_override(cls, v: Decimal | None) -> Decimal | None:
        return _validate_marks_decimal(v, "max_marks_override")


# ======================================================================
# Teacher-Facing: Marks Entry Checklist
# ======================================================================

class ExamSubjectScopeWithNames(BaseModel):
    """Enriched scope entry for teacher UI — includes human-readable names."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    exam_id: int
    class_id: int
    subject_id: int
    max_marks_override: Decimal | None
    is_active: bool
    # Populated via joins in the service layer
    subject_name: str | None = None
    class_name: str | None = None
    exam_name: str | None = None

    @field_validator("max_marks_override")
    @classmethod
    def _validate_names_override(cls, v: Decimal | None) -> Decimal | None:
        return _validate_marks_decimal(v, "max_marks_override")


class ExamScopeClassResponse(BaseModel):
    """All subjects scoped for a specific class in an exam."""

    model_config = ConfigDict(from_attributes=True)

    exam_id: int
    class_id: int
    class_name: str | None = None
    subjects: list[ExamSubjectScopeWithNames] = Field(default_factory=list)
