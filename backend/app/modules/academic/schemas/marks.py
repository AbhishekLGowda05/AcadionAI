"""
Mark Schemas — API Contracts
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Literal
from uuid import UUID  # noqa: TCH003

from pydantic import BaseModel, ConfigDict, Field, model_validator


class MarkCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    student_id: int = Field(..., description="FK to students.student_id")
    exam_id: int = Field(..., description="FK to exams.id")
    subject_id: int = Field(..., description="FK to subjects.subject_id")
    marks_obtained: Decimal | None = Field(default=Decimal("0.00"), ge=0)
    max_marks: Decimal = Field(default=Decimal("100.00"), gt=0)
    remarks: str | None = Field(default=None, max_length=1000)
    is_absent: bool = Field(default=False)
    entry_mode: Literal["manual", "bulk_upload", "objective_exam"] = Field(
        default="manual",
    )

    @model_validator(mode="after")
    def _check_marks(self) -> "MarkCreate":
        if (
            self.marks_obtained is not None
            and self.marks_obtained > self.max_marks
        ):
            msg = "marks_obtained must be <= max_marks"
            raise ValueError(msg)
        return self


class MarkUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    marks_obtained: Decimal | None = Field(default=None, ge=0)
    max_marks: Decimal | None = Field(default=None, gt=0)
    grade_obtained: str | None = Field(default=None, max_length=20)
    grade_point: Decimal | None = Field(default=None)
    remarks: str | None = Field(default=None, max_length=1000)
    is_absent: bool | None = Field(default=None)


class MarkResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: int
    student_id: int
    exam_id: int
    subject_id: int
    marks_obtained: Decimal | None
    max_marks: Decimal
    grade_obtained: str | None
    grade_point: Decimal | None
    remarks: str | None
    is_absent: bool | None
    entry_mode: str | None
    created_at: dt.datetime | None
    updated_at: dt.datetime | None


class MarkBulkEntry(BaseModel):
    """Single entry in a bulk marks upload."""
    model_config = ConfigDict(extra="forbid")

    student_id: int
    exam_id: int
    subject_id: int
    marks_obtained: Decimal | None = Field(default=Decimal("0.00"), ge=0)
    max_marks: Decimal = Field(default=Decimal("100.00"), gt=0)
    is_absent: bool = Field(default=False)
    entry_mode: Literal["manual", "bulk_upload", "objective_exam"] = Field(
        default="bulk_upload",
    )


class SubjectStatisticsResponse(BaseModel):
    total_students: int
    average: float
    min_marks: float
    max_marks: float
    absent_count: int
    exam_id: int
    subject_id: int
    present_count: int
    pass_percentage: float
    pass_count: int
    fail_count: int


# ======================================================================
# Marks KPI / Analytics
# ======================================================================

class MarksKPIResponse(BaseModel):
    """School-wide marks KPIs."""

    model_config = ConfigDict(from_attributes=True)

    school_avg: float | None = None
    pass_rate: float | None = None
    best_subject_name: str | None = None
    best_subject_avg: float | None = None
    worst_subject_name: str | None = None
    worst_subject_avg: float | None = None
    at_risk_count: int = 0


class ClassPerformanceBarItem(BaseModel):
    """Single bar in class performance chart."""

    model_config = ConfigDict(from_attributes=True)

    subject_id: int
    subject_name: str
    average_marks: float
    max_marks: float


class ClassPerformanceBarResponse(BaseModel):
    """Performance per subject for a class + exam."""

    class_id: int
    exam_id: int
    items: list[ClassPerformanceBarItem]


class StudentProgressionItem(BaseModel):
    """Single data point in a student's progress over time."""

    model_config = ConfigDict(from_attributes=True)

    exam_id: int
    exam_name: str
    exam_date: dt.date
    marks_obtained: float
    max_marks: float


class StudentProgressionResponse(BaseModel):
    """Student progression over multiple exams for a subject."""

    student_id: int
    subject_id: int
    items: list[StudentProgressionItem]


class SubjectTrendItem(BaseModel):
    """Single data point in a subject trend chart."""

    model_config = ConfigDict(from_attributes=True)

    exam_id: int
    exam_name: str
    exam_date: dt.date
    class_average: float


class SubjectTrendResponse(BaseModel):
    """Class average over time for a subject."""

    class_id: int
    subject_id: int
    items: list[SubjectTrendItem]


class StudentExamMarksResponse(BaseModel):
    """All marks for a student in a specific exam."""

    student_id: int
    exam_id: int
    marks: list[MarkResponse]