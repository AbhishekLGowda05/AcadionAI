"""
Exam Schemas — API Contracts (Enterprise-Grade)

Strict validation for exam lifecycle:
  - Date range validation (end_date >= start_date)
  - Decimal precision for marks fields
  - extra="forbid" on all input schemas
  - Proper constraints on analytics fields
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from uuid import UUID  # noqa: TCH003

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator, model_validator

from app.modules.academic.schemas.marks import _validate_marks_decimal


class ExamCreate(BaseModel):
    """Payload for creating a new exam."""

    model_config = ConfigDict(extra="forbid")

    academic_year_id: int = Field(..., description="FK to academic_years.id")
    exam_type_id: int | None = Field(default=None)
    exam_name: str = Field(..., min_length=1, max_length=255)
    start_date: dt.date
    end_date: dt.date
    is_active: bool = Field(default=True)
    is_published: bool = Field(default=False)
    total_marks: Decimal | None = Field(default=None, ge=0, le=Decimal("9999.99"))
    passing_marks: Decimal | None = Field(default=None, ge=0, le=Decimal("9999.99"))
    class_ids: list[int] | None = Field(
        default=None,
        max_length=500,
        description="Optional list of class IDs to map on creation",
    )

    @field_validator("total_marks")
    @classmethod
    def _validate_total_marks(cls, v: Decimal | None) -> Decimal | None:
        return _validate_marks_decimal(v, "total_marks")

    @field_validator("passing_marks")
    @classmethod
    def _validate_passing_marks(cls, v: Decimal | None) -> Decimal | None:
        return _validate_marks_decimal(v, "passing_marks")

    @model_validator(mode="after")
    def _check_dates_and_marks(self) -> "ExamCreate":
        if self.end_date < self.start_date:
            msg = "end_date must be ≥ start_date"
            raise ValueError(msg)
        if (
            self.passing_marks is not None
            and self.total_marks is not None
            and self.passing_marks > self.total_marks
        ):
            msg = "passing_marks must be ≤ total_marks"
            raise ValueError(msg)
        return self


class ExamUpdate(BaseModel):
    """Partial update for an exam."""

    model_config = ConfigDict(extra="forbid")

    exam_type_id: int | None = Field(default=None)
    exam_name: str | None = Field(default=None, min_length=1, max_length=255)
    start_date: dt.date | None = Field(default=None)
    end_date: dt.date | None = Field(default=None)
    is_active: bool | None = Field(default=None)
    total_marks: Decimal | None = Field(default=None, ge=0, le=Decimal("9999.99"))
    passing_marks: Decimal | None = Field(default=None, ge=0, le=Decimal("9999.99"))
    is_published: bool | None = Field(default=None)

    @field_validator("total_marks")
    @classmethod
    def _validate_total_marks_u(cls, v: Decimal | None) -> Decimal | None:
        return _validate_marks_decimal(v, "total_marks")

    @field_validator("passing_marks")
    @classmethod
    def _validate_passing_marks_u(cls, v: Decimal | None) -> Decimal | None:
        return _validate_marks_decimal(v, "passing_marks")

    @model_validator(mode="after")
    def _check_dates(self) -> "ExamUpdate":
        if (
            self.start_date is not None
            and self.end_date is not None
            and self.end_date < self.start_date
        ):
            msg = "end_date must be ≥ start_date"
            raise ValueError(msg)
        if (
            self.passing_marks is not None
            and self.total_marks is not None
            and self.passing_marks > self.total_marks
        ):
            msg = "passing_marks must be ≤ total_marks"
            raise ValueError(msg)
        return self


class ExamResponse(BaseModel):
    """Full exam representation."""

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
    total_marks: Decimal | None
    passing_marks: Decimal | None
    created_at: dt.datetime | None
    updated_at: dt.datetime | None

    @field_validator("total_marks", "passing_marks")
    @classmethod
    def _validate_exam_resp_decimals(
        cls, v: Decimal | None, info: ValidationInfo,
    ) -> Decimal | None:
        return _validate_marks_decimal(v, info.field_name or "field")


# ======================================================================
# KPI / Analytics
# ======================================================================

class ExamKPIResponse(BaseModel):
    """High-level exam KPIs for a school/academic year."""

    model_config = ConfigDict(from_attributes=True)

    total_exams: int = Field(..., ge=0)
    draft_count: int = Field(..., ge=0)
    published_count: int = Field(..., ge=0)
    completed_count: int = Field(..., ge=0)
    avg_pass_rate: float | None = Field(default=None, ge=0, le=100)


class MarksStatusResponse(BaseModel):
    """Marks entry completion status for an exam + class."""

    model_config = ConfigDict(from_attributes=True)

    exam_id: int
    class_id: int
    expected_count: int = Field(..., ge=0)
    entered_count: int = Field(..., ge=0)
    completion_percentage: float = Field(..., ge=0, le=100)


class RanklistEntryResponse(BaseModel):
    """Single entry in a class ranklist."""

    model_config = ConfigDict(from_attributes=True)

    rank: int = Field(..., ge=1)
    student_id: int
    full_name: str
    total_marks_obtained: Decimal = Field(..., ge=0)
    total_max_marks: Decimal = Field(..., gt=0)
    percentage: Decimal = Field(..., ge=0, le=100)

    @field_validator("total_marks_obtained")
    @classmethod
    def _validate_obtained(cls, v: Decimal) -> Decimal:
        result = _validate_marks_decimal(v, "total_marks_obtained")
        assert result is not None  # noqa: S101
        return result

    @field_validator("total_max_marks")
    @classmethod
    def _validate_max(cls, v: Decimal) -> Decimal:
        result = _validate_marks_decimal(v, "total_max_marks")
        assert result is not None  # noqa: S101
        return result

    @field_validator("percentage")
    @classmethod
    def _validate_pct(cls, v: Decimal) -> Decimal:
        result = _validate_marks_decimal(v, "percentage")
        assert result is not None  # noqa: S101
        return result