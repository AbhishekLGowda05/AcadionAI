from __future__ import annotations

import datetime as dt

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ScheduleCreate(BaseModel):
    academic_year_id: int
    offering_id: int
    day_of_week: int = Field(ge=0, le=6)
    period_number: int | None = Field(default=None, ge=1)
    start_time: dt.time | None = None
    end_time: dt.time | None = None
    room_number: str | None = Field(default=None, max_length=50)
    is_active: bool = True

    @model_validator(mode="after")
    def validate_time_range(self) -> "ScheduleCreate":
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


class ScheduleUpdate(BaseModel):
    day_of_week: int | None = Field(default=None, ge=0, le=6)
    period_number: int | None = Field(default=None, ge=1)
    start_time: dt.time | None = None
    end_time: dt.time | None = None
    room_number: str | None = Field(default=None, max_length=50)
    is_active: bool | None = None


class ScheduleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: int
    academic_year_id: int
    offering_id: int
    day_of_week: int
    period_number: int
    start_time: dt.time | None
    end_time: dt.time | None
    room_number: str | None
    is_active: bool
    created_at: dt.datetime
    updated_at: dt.datetime


__all__ = [
    "ScheduleCreate",
    "ScheduleUpdate",
    "ScheduleResponse",
]
