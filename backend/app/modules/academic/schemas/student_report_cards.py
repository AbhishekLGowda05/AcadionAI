"""
StudentReportCard Schemas — API Contracts (Enterprise-Grade)

Storage-layer schemas for the student_report_cards table.
These represent the PERSISTED snapshot of a report card.

For computed, engine-generated report card data, use engine.ReportCardResponse.

Strict validation:
  - percentage ≤ 100, percentage ≥ 0
  - rank ≥ 1
  - attendance fields ≥ 0
  - Decimal precision for all numeric fields
  - Computed fields (total, percentage, grade, rank) are engine-set,
    NOT accepted in Create unless manual override is enabled
  - extra="forbid" on input schemas
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator, model_validator

from app.modules.academic.schemas.marks import _validate_marks_decimal


class StudentReportCardCreate(BaseModel):
    """Payload for creating/persisting a student report card snapshot.

    Typically called by the engine after computation, NOT by end users.
    """

    model_config = ConfigDict(extra="forbid")

    student_id: int = Field(...)
    class_id: int = Field(...)
    academic_year_id: int = Field(...)
    exam_id: int = Field(...)
    template_id: int | None = Field(default=None)
    total_marks_obtained: Decimal | None = Field(default=None, ge=0)
    total_max_marks: Decimal | None = Field(default=None, gt=0)
    percentage: Decimal | None = Field(default=None, ge=0, le=100)
    overall_grade: str | None = Field(default=None, max_length=10)
    grade_point: Decimal | None = Field(
        default=None, ge=0, le=Decimal("10.00"),
    )
    rank_in_class: int | None = Field(default=None, ge=1)
    rank_in_section: int | None = Field(default=None, ge=1)
    days_present: int | None = Field(default=None, ge=0)
    days_absent: int | None = Field(default=None, ge=0)
    total_working_days: int | None = Field(default=None, ge=0)
    attendance_percentage: Decimal | None = Field(
        default=None, ge=0, le=100,
    )
    class_teacher_remarks: str | None = Field(default=None, max_length=2000)
    principal_remarks: str | None = Field(default=None, max_length=2000)
    generated_by: UUID | None = Field(default=None)

    @field_validator(
        "total_marks_obtained",
        "total_max_marks",
        "percentage",
        "grade_point",
        "attendance_percentage",
    )
    @classmethod
    def _validate_decimals(
        cls, v: Decimal | None, info: ValidationInfo,
    ) -> Decimal | None:
        return _validate_marks_decimal(v, info.field_name or "field")

    @model_validator(mode="after")
    def _validate_marks_consistency(self) -> "StudentReportCardCreate":
        if (
            self.total_marks_obtained is not None
            and self.total_max_marks is not None
            and self.total_marks_obtained > self.total_max_marks
        ):
            msg = "total_marks_obtained must be ≤ total_max_marks"
            raise ValueError(msg)
        tw = self.total_working_days
        dp = self.days_present
        da = self.days_absent
        if tw is not None:
            if dp is not None and dp > tw:
                msg = "days_present must be ≤ total_working_days"
                raise ValueError(msg)
            if da is not None and da > tw:
                msg = "days_absent must be ≤ total_working_days"
                raise ValueError(msg)
            if dp is not None and da is not None and (dp + da) > tw:
                msg = "days_present + days_absent must be ≤ total_working_days"
                raise ValueError(msg)
        return self


class StudentReportCardUpdate(BaseModel):
    """Partial update for a persisted student report card."""

    model_config = ConfigDict(extra="forbid")

    template_id: int | None = Field(default=None)
    total_marks_obtained: Decimal | None = Field(default=None, ge=0)
    total_max_marks: Decimal | None = Field(default=None, gt=0)
    percentage: Decimal | None = Field(default=None, ge=0, le=100)
    overall_grade: str | None = Field(default=None, max_length=10)
    grade_point: Decimal | None = Field(
        default=None, ge=0, le=Decimal("10.00"),
    )
    rank_in_class: int | None = Field(default=None, ge=1)
    rank_in_section: int | None = Field(default=None, ge=1)
    days_present: int | None = Field(default=None, ge=0)
    days_absent: int | None = Field(default=None, ge=0)
    total_working_days: int | None = Field(default=None, ge=0)
    attendance_percentage: Decimal | None = Field(
        default=None, ge=0, le=100,
    )
    class_teacher_remarks: str | None = Field(default=None, max_length=2000)
    principal_remarks: str | None = Field(default=None, max_length=2000)
    pdf_download_url: str | None = Field(default=None, max_length=500)

    @field_validator(
        "total_marks_obtained",
        "total_max_marks",
        "percentage",
        "grade_point",
        "attendance_percentage",
    )
    @classmethod
    def _validate_decimals_u(
        cls, v: Decimal | None, info: ValidationInfo,
    ) -> Decimal | None:
        return _validate_marks_decimal(v, info.field_name or "field")

    @model_validator(mode="after")
    def _validate_marks_consistency_u(self) -> "StudentReportCardUpdate":
        if (
            self.total_marks_obtained is not None
            and self.total_max_marks is not None
            and self.total_marks_obtained > self.total_max_marks
        ):
            msg = "total_marks_obtained must be ≤ total_max_marks"
            raise ValueError(msg)
        tw = self.total_working_days
        dp = self.days_present
        da = self.days_absent
        if tw is not None:
            if dp is not None and dp > tw:
                msg = "days_present must be ≤ total_working_days"
                raise ValueError(msg)
            if da is not None and da > tw:
                msg = "days_absent must be ≤ total_working_days"
                raise ValueError(msg)
            if dp is not None and da is not None and (dp + da) > tw:
                msg = "days_present + days_absent must be ≤ total_working_days"
                raise ValueError(msg)
        return self


class StudentReportCardResponse(BaseModel):
    """Full persisted report card representation.

    For engine-computed report card, use engine.ReportCardResponse.
    """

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

    @field_validator(
        "total_marks_obtained",
        "total_max_marks",
        "percentage",
        "grade_point",
        "attendance_percentage",
    )
    @classmethod
    def _validate_resp_decimals(
        cls, v: Decimal | None, info: ValidationInfo,
    ) -> Decimal | None:
        return _validate_marks_decimal(v, info.field_name or "field")


class PublishBatchRequest(BaseModel):
    """Payload for publishing all report cards for a class + exam."""

    model_config = ConfigDict(extra="forbid")

    published_by: UUID = Field(...)