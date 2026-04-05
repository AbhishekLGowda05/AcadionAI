"""
CoScholasticGrade Schemas — API Contracts
"""

from __future__ import annotations

import datetime as dt
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class CoScholasticGradeCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    student_id: int = Field(...)
    academic_year_id: int = Field(...)
    exam_id: int | None = Field(default=None)
    co_scholastic_area_id: int = Field(...)
    grade_obtained: str | None = Field(default=None, max_length=10)
    remarks: str | None = Field(default=None, max_length=1000)
    assessed_by: UUID | None = Field(default=None)


class CoScholasticGradeUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    grade_obtained: str | None = Field(default=None, max_length=10)
    remarks: str | None = Field(default=None, max_length=1000)
    assessed_by: UUID | None = Field(default=None)


class CoScholasticGradeResponse(BaseModel):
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
    model_config = ConfigDict(extra="forbid")

    student_id: int = Field(...)
    co_scholastic_area_id: int = Field(...)
    grade_obtained: str | None = Field(default=None, max_length=10)
    remarks: str | None = Field(default=None, max_length=1000)


class CoScholasticGradeBulkCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    academic_year_id: int = Field(...)
    exam_id: int | None = Field(default=None)
    assessed_by: UUID | None = Field(default=None)
    grades: list[CoScholasticGradeBulkEntry] = Field(
        ..., min_length=1, max_length=500,
    )