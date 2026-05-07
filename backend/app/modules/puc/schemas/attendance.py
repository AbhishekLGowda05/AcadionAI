from __future__ import annotations

import datetime as dt
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.modules.puc.schemas.constants import PucAttendanceStatus, PucSessionType


# ---------------------------------------------------------------------------
# PucInstructionalSession
# ---------------------------------------------------------------------------

class InstructionalSessionCreate(BaseModel):
    offering_id: int
    session_date: dt.date
    period_number: int | None = Field(default=None, ge=1)
    session_type: PucSessionType = "theory"
    start_time: dt.time | None = None
    end_time: dt.time | None = None
    topic: str | None = Field(default=None, max_length=255)
    conducted_by: UUID | None = None

    @model_validator(mode="after")
    def validate_times(self) -> "InstructionalSessionCreate":
        has_period = self.period_number is not None
        has_start = self.start_time is not None
        has_end = self.end_time is not None
        if has_start != has_end:
            raise ValueError("start_time and end_time must both be set or both omitted")
        has_both_times = has_start and has_end
        if not has_period and not has_both_times:
            raise ValueError(
                "either period_number or both start_time and end_time must be provided"
            )
        if has_both_times and self.end_time <= self.start_time:
            raise ValueError("end_time must be after start_time")
        return self


class InstructionalSessionUpdate(BaseModel):
    period_number: int | None = Field(default=None, ge=1)
    session_type: PucSessionType | None = None
    start_time: dt.time | None = None
    end_time: dt.time | None = None
    topic: str | None = Field(default=None, max_length=255)
    conducted_by: UUID | None = None
    is_cancelled: bool | None = None


class AttendanceSummary(BaseModel):
    total_sessions: int
    present_count: int
    absent_count: int
    late_count: int
    excused_count: int


class InstructionalSessionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: int
    offering_id: int
    session_date: dt.date
    period_number: int | None
    session_type: str
    start_time: dt.time | None
    end_time: dt.time | None
    topic: str | None
    conducted_by: UUID | None
    is_cancelled: bool
    created_at: dt.datetime
    attendance_summary: AttendanceSummary | None = None


# ---------------------------------------------------------------------------
# PucSubjectAttendance
# ---------------------------------------------------------------------------

class SubjectAttendanceCreate(BaseModel):
    student_id: int
    session_id: int
    subject_id: int
    offering_id: int
    attendance_date: dt.date
    status: PucAttendanceStatus
    session_type: PucSessionType = "theory"
    is_cascade: bool = False
    cascade_source: str | None = Field(default=None, max_length=50)
    recorded_by: UUID | None = None

    @model_validator(mode="after")
    def validate_cascade(self) -> "SubjectAttendanceCreate":
        if not self.is_cascade and self.cascade_source is not None:
            raise ValueError("cascade_source can only be set when is_cascade is True")
        return self


class SubjectAttendanceUpdate(BaseModel):
    status: PucAttendanceStatus | None = None
    is_cascade: bool | None = None
    cascade_source: str | None = Field(default=None, max_length=50)
    recorded_by: UUID | None = None

    @model_validator(mode="after")
    def validate_cascade(self) -> "SubjectAttendanceUpdate":
        if self.is_cascade is False and self.cascade_source is not None:
            raise ValueError("cascade_source can only be set when is_cascade is True")
        return self


class SubjectAttendanceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    attendance_date: dt.date
    school_id: int
    student_id: int
    session_id: int
    subject_id: int
    offering_id: int
    status: str
    session_type: str
    is_cascade: bool
    cascade_source: str | None
    recorded_by: UUID | None
    created_at: dt.datetime
    updated_at: dt.datetime


class BulkAttendanceCreate(BaseModel):
    session_id: int
    offering_id: int
    subject_id: int
    attendance_date: dt.date
    records: list[SubjectAttendanceCreate] = Field(min_length=1)


__all__ = [
    "PucAttendanceStatus",
    "PucSessionType",
    "InstructionalSessionCreate",
    "InstructionalSessionUpdate",
    "AttendanceSummary",
    "InstructionalSessionResponse",
    "SubjectAttendanceCreate",
    "SubjectAttendanceUpdate",
    "SubjectAttendanceResponse",
    "BulkAttendanceCreate",
]
