"""Schemas for PUC calendar events (holidays and special days)."""

from __future__ import annotations

import datetime as dt
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

PucCalendarEventType = Literal["holiday", "partial", "special"]


class CalendarEventCreate(BaseModel):
    academic_year_id: int
    event_date: dt.date
    event_type: PucCalendarEventType = "holiday"
    description: str | None = Field(default=None, max_length=500)
    is_active: bool = True


class CalendarEventUpdate(BaseModel):
    event_date: dt.date | None = None
    event_type: PucCalendarEventType | None = None
    description: str | None = Field(default=None, max_length=500)
    is_active: bool | None = None


class CalendarEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    event_id: int
    school_id: int
    academic_year_id: int
    event_date: dt.date
    event_type: str
    description: str | None
    is_active: bool
    created_at: dt.datetime
    updated_at: dt.datetime


class BulkCancelRequest(BaseModel):
    target_date: dt.date


class BulkCancelResponse(BaseModel):
    cancelled_count: int
    date: dt.date


__all__ = [
    "PucCalendarEventType",
    "CalendarEventCreate",
    "CalendarEventUpdate",
    "CalendarEventResponse",
    "BulkCancelRequest",
    "BulkCancelResponse",
]
