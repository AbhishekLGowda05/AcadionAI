"""
Staff Attendance Schemas

Pydantic v2 API contracts for shifts, shift assignments,
daily attendance, and late-arrival tracking.
"""

from __future__ import annotations

import datetime
import uuid
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, field_validator, model_validator


def _parse_time(v: object) -> datetime.time | object:
    """Allow ISO-format time strings even under strict mode."""
    if isinstance(v, str):
        return datetime.time.fromisoformat(v)
    return v


def _parse_date(v: object) -> datetime.date | object:
    """Allow ISO-format date strings even under strict mode."""
    if isinstance(v, str):
        return datetime.date.fromisoformat(v)
    return v


def _parse_datetime(v: object) -> datetime.datetime | object:
    """Allow ISO-format datetime strings even under strict mode."""
    if isinstance(v, str):
        # Python 3.10 fromisoformat() doesn't support 'Z' suffix
        return datetime.datetime.fromisoformat(v.replace("Z", "+00:00"))
    return v


def _parse_uuid(v: object) -> uuid.UUID | object:
    """Allow UUID strings even under strict mode."""
    if isinstance(v, str):
        return uuid.UUID(v)
    return v


FlexibleTime = Annotated[datetime.time, BeforeValidator(_parse_time)]
FlexibleDate = Annotated[datetime.date, BeforeValidator(_parse_date)]
FlexibleDatetime = Annotated[datetime.datetime, BeforeValidator(_parse_datetime)]
FlexibleUUID = Annotated[uuid.UUID, BeforeValidator(_parse_uuid)]


# ── Shared pagination wrapper ─────────────────────────────────────────

class PaginatedResponse(BaseModel):
    """Wrapper for paginated list responses."""

    total: int = Field(..., description="Total matching records")
    limit: int = Field(..., description="Records per page")
    offset: int = Field(..., description="Pagination offset")
    items: list  # Override with specific type in each usage


# ======================================================================
# StaffShift
# ======================================================================


class StaffShiftCreate(BaseModel):
    """Create a new shift template."""

    model_config = ConfigDict(strict=True, extra="forbid")

    shift_name: str = Field(
        ..., min_length=1, description="Display name for the shift",
    )
    start_time: FlexibleTime = Field(..., description="Shift start time")
    end_time: FlexibleTime = Field(..., description="Shift end time")
    grace_period_minutes: int = Field(
        15, description="Minutes of grace before marking late (0–120)",
    )
    half_day_late_minutes: int = Field(
        120, description="Late minutes threshold for half-day marking (30–480)",
    )
    is_default: bool = Field(False, description="Whether this is the default shift")

    @field_validator("grace_period_minutes")
    @classmethod
    def validate_grace(cls, v: int) -> int:
        if not 0 <= v <= 120:
            raise ValueError("grace_period_minutes must be between 0 and 120")
        return v

    @field_validator("half_day_late_minutes")
    @classmethod
    def validate_half_day(cls, v: int) -> int:
        if not 30 <= v <= 480:
            raise ValueError("half_day_late_minutes must be between 30 and 480")
        return v

    @model_validator(mode="after")
    def end_after_start(self) -> StaffShiftCreate:
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be after start_time")
        return self


class StaffShiftUpdate(BaseModel):
    """Partially update a shift template."""

    model_config = ConfigDict(strict=True, extra="forbid")

    shift_name: str | None = Field(None, description="Display name for the shift")
    start_time: FlexibleTime | None = Field(None, description="Shift start time")
    end_time: FlexibleTime | None = Field(None, description="Shift end time")
    grace_period_minutes: int | None = Field(
        None, description="Minutes of grace before marking late (0–120)",
    )
    half_day_late_minutes: int | None = Field(
        None, description="Late minutes threshold for half-day marking (30–480)",
    )
    is_default: bool | None = Field(None, description="Whether this is the default shift")

    @field_validator("grace_period_minutes")
    @classmethod
    def validate_grace(cls, v: int | None) -> int | None:
        if v is not None and not 0 <= v <= 120:
            raise ValueError("grace_period_minutes must be between 0 and 120")
        return v

    @field_validator("half_day_late_minutes")
    @classmethod
    def validate_half_day(cls, v: int | None) -> int | None:
        if v is not None and not 30 <= v <= 480:
            raise ValueError("half_day_late_minutes must be between 30 and 480")
        return v


class StaffShiftResponse(BaseModel):
    """Full shift detail."""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(..., description="Primary key")
    school_id: int = Field(..., description="Owning school")
    shift_name: str = Field(..., description="Display name")
    start_time: datetime.time = Field(..., description="Shift start time")
    end_time: datetime.time = Field(..., description="Shift end time")
    grace_period_minutes: int = Field(..., description="Grace minutes")
    half_day_late_minutes: int = Field(..., description="Half-day late threshold")
    is_default: bool = Field(..., description="Whether this is the default shift")
    created_at: datetime.datetime = Field(..., description="Record creation timestamp")


# ======================================================================
# ShiftAssignment
# ======================================================================


class ShiftAssignRequest(BaseModel):
    """Assign a shift to a staff member."""

    model_config = ConfigDict(strict=True, extra="forbid")

    user_id: FlexibleUUID = Field(..., description="Staff member to assign the shift to")
    shift_id: int = Field(..., description="FK to staff_shifts")
    effective_from: FlexibleDate | None = Field(
        None, description="Date from which assignment is effective (defaults to today)",
    )


class ShiftAssignmentResponse(BaseModel):
    """Shift assignment detail."""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(..., description="Primary key")
    school_id: int = Field(..., description="Owning school")
    user_id: uuid.UUID = Field(..., description="Assigned staff member")
    shift_id: int = Field(..., description="FK to staff_shifts")
    effective_from: datetime.date = Field(..., description="Effective date")
    shift: StaffShiftResponse | None = Field(
        None, description="Nested shift detail",
    )


# ======================================================================
# Attendance
# ======================================================================


class CheckInRequest(BaseModel):
    """Staff member marking own check-in."""

    model_config = ConfigDict(strict=True, extra="forbid")

    check_in_time: FlexibleDatetime | None = Field(
        None, description="Check-in timestamp; defaults to now() in service if omitted",
    )
    attendance_mode: str = Field(
        "app", description="How attendance was recorded: manual, app, web",
    )

    @field_validator("attendance_mode")
    @classmethod
    def validate_mode(cls, v: str) -> str:
        allowed = {"manual", "app", "web"}
        if v not in allowed:
            raise ValueError(f"attendance_mode must be one of {sorted(allowed)}")
        return v


class CheckOutRequest(BaseModel):
    """Staff member marking own check-out."""

    model_config = ConfigDict(strict=True, extra="forbid")

    check_out_time: FlexibleDatetime | None = Field(
        None, description="Check-out timestamp; defaults to now() in service if omitted",
    )


class ManualAttendanceRequest(BaseModel):
    """Admin override to mark or correct attendance for a staff member."""

    model_config = ConfigDict(strict=True, extra="forbid")

    user_id: FlexibleUUID = Field(..., description="Staff member whose attendance to mark")
    attendance_date: FlexibleDate = Field(..., description="Date of attendance")
    status: str = Field(..., description="Attendance status: present, absent, half_day, on_leave, holiday")
    remarks: str | None = Field(None, description="Optional remarks for the override")

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: str) -> str:
        allowed = {"present", "absent", "half_day", "on_leave", "holiday"}
        if v not in allowed:
            raise ValueError(f"status must be one of {sorted(allowed)}")
        return v


class StaffAttendanceResponse(BaseModel):
    """Full daily attendance record."""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(..., description="Primary key")
    school_id: int = Field(..., description="Owning school")
    user_id: uuid.UUID = Field(..., description="Staff member")
    attendance_date: datetime.date = Field(..., description="Date of attendance")
    check_in_time: datetime.datetime | None = Field(None, description="Check-in timestamp")
    check_out_time: datetime.datetime | None = Field(None, description="Check-out timestamp")
    work_duration_minutes: int | None = Field(
        None, description="DB-computed work duration in minutes (read-only)",
    )
    status: str = Field(..., description="Attendance status")
    is_late: bool = Field(..., description="Whether the staff member arrived late")
    late_minutes: int = Field(..., description="Minutes late")
    attendance_mode: str = Field(..., description="How attendance was recorded")
    remarks: str | None = Field(None, description="Optional remarks")
    created_at: datetime.datetime = Field(..., description="Record creation timestamp")


# ======================================================================
# Aggregate / Summary Responses
# ======================================================================


class DailySummaryResponse(BaseModel):
    """Aggregate attendance summary for a single day."""

    school_id: int = Field(..., description="School")
    attendance_date: datetime.date = Field(..., description="Summary date")
    present_count: int = Field(..., description="Number of staff present")
    absent_count: int = Field(..., description="Number of staff absent")
    half_day_count: int = Field(..., description="Number of staff on half-day")
    on_leave_count: int = Field(..., description="Number of staff on leave")
    holiday_count: int = Field(..., description="Number of staff on holiday")
    total_staff: int = Field(..., description="Total staff count for the school")


class MonthlyStatsResponse(BaseModel):
    """Monthly attendance statistics per staff member."""

    user_id: uuid.UUID = Field(..., description="Staff member")
    school_id: int = Field(..., description="School")
    month: int = Field(..., description="Month number (1–12)")
    year: int = Field(..., description="Year")
    present_days: int = Field(..., description="Days present")
    absent_days: int = Field(..., description="Days absent")
    half_days: int = Field(..., description="Half-day count")
    on_leave_days: int = Field(..., description="Days on leave")
    late_days: int = Field(..., description="Days arrived late")
    total_work_hours: float = Field(
        ..., description="Total work hours (sum of work_duration_minutes / 60)",
    )


# ======================================================================
# Late Arrival
# ======================================================================


class StaffLateArrivalResponse(BaseModel):
    """Late-arrival event detail."""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(..., description="Primary key")
    school_id: int = Field(..., description="Owning school")
    user_id: uuid.UUID = Field(..., description="Staff member")
    arrival_date: datetime.date = Field(..., description="Date of late arrival")
    arrival_time: datetime.time = Field(..., description="Actual arrival time")
    late_duration_minutes: int | None = Field(
        None, description="Minutes late",
    )
    reason: str | None = Field(None, description="Reason for late arrival")
    is_excused: bool = Field(..., description="Whether the late arrival was excused")
    recorded_at: datetime.datetime = Field(..., description="When the record was created")


class ExcuseLateRequest(BaseModel):
    """Admin action to excuse a late arrival."""

    model_config = ConfigDict(strict=True, extra="forbid")

    reason: str | None = Field(
        None, description="Optional admin note for excusing the late arrival",
    )
