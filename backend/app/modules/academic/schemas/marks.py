"""
Mark Schemas — API Contracts
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class MarkCreate(BaseModel):
    student_id: int = Field(..., description="FK to students.student_id")
    exam_id: int = Field(..., description="FK to exams.id")
    subject_id: int = Field(..., description="FK to subjects.subject_id")
    marks_obtained: Decimal | None = Field(default=Decimal("0.00"), ge=0)
    max_marks: Decimal = Field(default=Decimal("100.00"), gt=0)
    remarks: str | None = Field(default=None)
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
    marks_obtained: Decimal | None = Field(default=None, ge=0)
    max_marks: Decimal | None = Field(default=None, gt=0)
    grade_obtained: str | None = Field(default=None, max_length=20)
    grade_point: Decimal | None = Field(default=None)
    remarks: str | None = Field(default=None)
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
    