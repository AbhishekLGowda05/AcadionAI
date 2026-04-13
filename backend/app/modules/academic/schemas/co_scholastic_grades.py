"""
CoScholasticGrade Schemas — API Contracts (Enterprise-Grade)

Strict validation:
  - extra="forbid" on all input schemas
  - String length constraints on grade and remarks
  - Bounded bulk entry sizes
"""

from __future__ import annotations

import datetime as dt
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class CoScholasticGradeCreate(BaseModel):
    """Payload for creating a co-scholastic grade entry."""

    model_config = ConfigDict(extra="forbid")

    student_id: int = Field(...)
    academic_year_id: int = Field(...)
    exam_id: int | None = Field(default=None)
    co_scholastic_area_id: int = Field(...)
    grade_obtained: str | None = Field(default=None, max_length=10)
    remarks: str | None = Field(default=None, max_length=1000)
    assessed_by: UUID | None = Field(default=None)


class CoScholasticGradeUpdate(BaseModel):
    """Partial update for a co-scholastic grade entry."""

    model_config = ConfigDict(extra="forbid")

    grade_obtained: str | None = Field(default=None, max_length=10)
    remarks: str | None = Field(default=None, max_length=1000)
    assessed_by: UUID | None = Field(default=None)


class CoScholasticGradeResponse(BaseModel):
    """Full co-scholastic grade representation."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: int
    student_id: int
    academic_year_id: int
    exam_id: int | None
    co_scholastic_area_id: int
    grade_obtained: str | None
    remarks: str | None
    assessed_by: UUID | None
    assessed_at: dt.datetime | None


class CoScholasticGradeBulkEntry(BaseModel):
    """Single entry in a bulk co-scholastic grade submission."""

    model_config = ConfigDict(extra="forbid")

    student_id: int = Field(...)
    co_scholastic_area_id: int = Field(...)
    grade_obtained: str | None = Field(default=None, max_length=10)
    remarks: str | None = Field(default=None, max_length=1000)


class CoScholasticGradeBulkCreate(BaseModel):
    """Payload for bulk co-scholastic grade submission."""

    model_config = ConfigDict(extra="forbid")

    academic_year_id: int = Field(...)
    exam_id: int | None = Field(default=None)
    assessed_by: UUID | None = Field(default=None)
    grades: list[CoScholasticGradeBulkEntry] = Field(
        ..., min_length=1, max_length=500,
    )

    @model_validator(mode="after")
    def _no_duplicate_grades(self) -> "CoScholasticGradeBulkCreate":
        seen: set[tuple[int, int]] = set()
        for row in self.grades:
            key = (row.student_id, row.co_scholastic_area_id)
            if key in seen:
                msg = (
                    "Duplicate co-scholastic grade for the same "
                    f"student_id={row.student_id}, "
                    f"co_scholastic_area_id={row.co_scholastic_area_id}"
                )
                raise ValueError(msg)
            seen.add(key)
        return self