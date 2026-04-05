"""
Exam Schemas — API Contracts
"""

from __future__ import annotations

import datetime as dt
from uuid import UUID  # noqa: TCH003

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ExamCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    academic_year_id: int = Field(..., description="FK to academic_years.id")
    exam_type_id: int | None = Field(default=None)
    exam_name: str = Field(..., min_length=1, max_length=255)
    start_date: dt.date
    end_date: dt.date
    is_active: bool = Field(default=True)
    is_published: bool = Field(default=False)
    total_marks: float | None = Field(default=None, ge=0)
    passing_marks: float | None = Field(default=None, ge=0)
    class_ids: list[int] | None = Field(
        default=None,
        max_length=500,
        description="Optional list of class IDs to map on creation",
    )

    @model_validator(mode="after")
    def _check_dates(self) -> "ExamCreate":
        if self.end_date < self.start_date:
            msg = "end_date must be >= start_date"
            raise ValueError(msg)
        return self


class ExamUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    exam_type_id: int | None = Field(default=None)
    exam_name: str | None = Field(default=None, min_length=1, max_length=255)
    start_date: dt.date | None = Field(default=None)
    end_date: dt.date | None = Field(default=None)
    is_active: bool | None = Field(default=None)
    total_marks: float | None = Field(default=None, ge=0)
    passing_marks: float | None = Field(default=None, ge=0)
    is_published: bool | None = Field(default=None)


class ExamResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: int
    academic_year_id: int
    exam_type_id: int | None
    exam_name: str
    start_date: dt.date
    end_date: dt.date
    is_active: bool | None
    is_published: bool | None
    total_marks: float | None
    passing_marks: float | None
    created_at: dt.datetime | None
    updated_at: dt.datetime | None


# ======================================================================
# KPI / Analytics
# ======================================================================

class ExamKPIResponse(BaseModel):
    """High-level exam KPIs for a school/academic year."""

    model_config = ConfigDict(from_attributes=True)

    total_exams: int
    draft_count: int
    published_count: int
    completed_count: int
    avg_pass_rate: float | None = None


class MarksStatusResponse(BaseModel):
    """Marks entry completion status for an exam + class."""

    model_config = ConfigDict(from_attributes=True)

    exam_id: int
    class_id: int
    expected_count: int
    entered_count: int
    completion_percentage: float


class RanklistEntryResponse(BaseModel):
    """Single entry in a class ranklist."""

    model_config = ConfigDict(from_attributes=True)

    rank: int
    student_id: int
    full_name: str
    total_marks_obtained: float
    total_max_marks: float
    percentage: float