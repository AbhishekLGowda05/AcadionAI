"""
StudentReportCard Schemas — API Contracts
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class StudentReportCardCreate(BaseModel):
    student_id: int = Field(...)
    class_id: int = Field(...)
    academic_year_id: int = Field(...)
    exam_id: int = Field(...)
    template_id: int | None = Field(default=None)
    total_marks_obtained: Decimal | None = Field(default=None)
    total_max_marks: Decimal | None = Field(default=None)
    percentage: Decimal | None = Field(default=None, le=100)
    overall_grade: str | None = Field(default=None, max_length=10)
    grade_point: Decimal | None = Field(default=None)
    rank_in_class: int | None = Field(default=None, ge=1)
    rank_in_section: int | None = Field(default=None, ge=1)
    # days_present: int | None = Field(default=0, ge=0)
    # days_absent: int | None = Field(default=0, ge=0)
    # total_working_days: int | None = Field(default=None, ge=0)
    attendance_percentage: Decimal | None = Field(default=None, le=100)
    class_teacher_remarks: str | None = Field(default=None)
    principal_remarks: str | None = Field(default=None)
    generated_by: UUID | None = Field(default=None)


class StudentReportCardUpdate(BaseModel):
    template_id: int | None = Field(default=None)
    total_marks_obtained: Decimal | None = Field(default=None)
    total_max_marks: Decimal | None = Field(default=None)
    percentage: Decimal | None = Field(default=None, le=100)
    overall_grade: str | None = Field(default=None, max_length=10)
    grade_point: Decimal | None = Field(default=None)
    rank_in_class: int | None = Field(default=None, ge=1)
    rank_in_section: int | None = Field(default=None, ge=1)
    # days_present: int | None = Field(default=None, ge=0)
    # days_absent: int | None = Field(default=None, ge=0)
    # total_working_days: int | None = Field(default=None, ge=0)
    attendance_percentage: Decimal | None = Field(default=None, le=100)
    class_teacher_remarks: str | None = Field(default=None)
    principal_remarks: str | None = Field(default=None)
    pdf_download_url: str | None = Field(default=None, max_length=500)


class StudentReportCardResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: int
    student_id: int
    class_id: int
    academic_year_id: int
    exam_id: int
    template_id: int | None
    total_marks_obtained: Decimal | None
    total_max_marks: Decimal | None
    percentage: Decimal | None
    overall_grade: str | None
    grade_point: Decimal | None
    rank_in_class: int | None
    rank_in_section: int | None
    days_present: int | None
    days_absent: int | None
    total_working_days: int | None
    attendance_percentage: Decimal | None
    class_teacher_remarks: str | None
    principal_remarks: str | None
    is_published: bool | None
    published_at: dt.datetime | None
    published_by: UUID | None
    pdf_download_url: str | None
    generated_at: dt.datetime | None
    generated_by: UUID | None


class PublishBatchRequest(BaseModel):
    # class_id: int = Field(...)
    # exam_id: int = Field(...)
    published_by: UUID = Field(...)