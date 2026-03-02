"""
Professional Development & Feedback Schemas

Pydantic v2 API contracts for staff training records,
feedback cycles, and 360-degree feedback entries.
"""

from __future__ import annotations

import datetime
import uuid
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, field_validator, model_validator


def _parse_date(v: object) -> datetime.date | object:
    if isinstance(v, str):
        return datetime.date.fromisoformat(v)
    return v


def _parse_uuid(v: object) -> uuid.UUID | object:
    if isinstance(v, str):
        return uuid.UUID(v)
    return v


FlexibleDate = Annotated[datetime.date, BeforeValidator(_parse_date)]
FlexibleUUID = Annotated[uuid.UUID, BeforeValidator(_parse_uuid)]


# ── Shared pagination wrapper ─────────────────────────────────────────

class PaginatedResponse(BaseModel):
    """Wrapper for paginated list responses."""

    total: int = Field(..., description="Total matching records")
    limit: int = Field(..., description="Records per page")
    offset: int = Field(..., description="Pagination offset")
    items: list  # Override with specific type in each usage


# ======================================================================
# Professional Development
# ======================================================================


class ProfessionalDevelopmentCreate(BaseModel):
    """Record a professional development activity."""

    model_config = ConfigDict(strict=True, extra="forbid")

    activity_type: str | None = Field(
        None,
        description="Type of activity: workshop, seminar, certification, course",
    )
    title: str = Field(..., min_length=1, description="Title of the activity")
    organizer: str | None = Field(None, description="Organizing body or institution")
    start_date: FlexibleDate | None = Field(None, description="Activity start date")
    end_date: FlexibleDate | None = Field(None, description="Activity end date")
    duration_hours: int | None = Field(
        None, description="Duration in hours (must be > 0)",
    )
    skills_gained: list[str] | None = Field(
        None, description="List of skills gained from the activity",
    )
    certificate_url: str | None = Field(
        None, description="URL to the certificate or proof",
    )
    status: str = Field(
        "completed",
        description="Activity status: planned, ongoing, completed",
    )

    @field_validator("activity_type")
    @classmethod
    def validate_activity_type(cls, v: str | None) -> str | None:
        if v is not None:
            allowed = {"workshop", "seminar", "certification", "course"}
            if v not in allowed:
                raise ValueError(f"activity_type must be one of {sorted(allowed)}")
        return v

    @field_validator("duration_hours")
    @classmethod
    def validate_duration(cls, v: int | None) -> int | None:
        if v is not None and v <= 0:
            raise ValueError("duration_hours must be > 0")
        return v

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: str) -> str:
        allowed = {"planned", "ongoing", "completed"}
        if v not in allowed:
            raise ValueError(f"status must be one of {sorted(allowed)}")
        return v

    @model_validator(mode="after")
    def end_on_or_after_start(self) -> ProfessionalDevelopmentCreate:
        if self.start_date is not None and self.end_date is not None:
            if self.end_date < self.start_date:
                raise ValueError("end_date must be on or after start_date")
        return self


class ProfessionalDevelopmentUpdate(BaseModel):
    """Partially update a professional development record."""

    model_config = ConfigDict(strict=True, extra="forbid")

    activity_type: str | None = Field(
        None,
        description="Type of activity: workshop, seminar, certification, course",
    )
    title: str | None = Field(None, description="Title of the activity")
    organizer: str | None = Field(None, description="Organizing body or institution")
    start_date: FlexibleDate | None = Field(None, description="Activity start date")
    end_date: FlexibleDate | None = Field(None, description="Activity end date")
    duration_hours: int | None = Field(
        None, description="Duration in hours (must be > 0)",
    )
    skills_gained: list[str] | None = Field(
        None, description="List of skills gained",
    )
    certificate_url: str | None = Field(
        None, description="URL to the certificate or proof",
    )
    status: str | None = Field(
        None, description="Activity status: planned, ongoing, completed",
    )

    @field_validator("activity_type")
    @classmethod
    def validate_activity_type(cls, v: str | None) -> str | None:
        if v is not None:
            allowed = {"workshop", "seminar", "certification", "course"}
            if v not in allowed:
                raise ValueError(f"activity_type must be one of {sorted(allowed)}")
        return v

    @field_validator("duration_hours")
    @classmethod
    def validate_duration(cls, v: int | None) -> int | None:
        if v is not None and v <= 0:
            raise ValueError("duration_hours must be > 0")
        return v

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: str | None) -> str | None:
        if v is not None:
            allowed = {"planned", "ongoing", "completed"}
            if v not in allowed:
                raise ValueError(f"status must be one of {sorted(allowed)}")
        return v

    @model_validator(mode="after")
    def end_on_or_after_start(self) -> ProfessionalDevelopmentUpdate:
        if self.start_date is not None and self.end_date is not None:
            if self.end_date < self.start_date:
                raise ValueError("end_date must be on or after start_date")
        return self


class ProfessionalDevelopmentResponse(BaseModel):
    """Full professional development activity detail."""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(..., description="Primary key")
    school_id: int = Field(..., description="Owning school")
    user_id: uuid.UUID = Field(..., description="Staff member")
    activity_type: str | None = Field(None, description="Type of activity")
    title: str = Field(..., description="Title of the activity")
    organizer: str | None = Field(None, description="Organizing body")
    start_date: datetime.date | None = Field(None, description="Start date")
    end_date: datetime.date | None = Field(None, description="End date")
    duration_hours: int | None = Field(None, description="Duration in hours")
    skills_gained: list[str] | None = Field(None, description="Skills gained")
    certificate_url: str | None = Field(None, description="Certificate URL")
    status: str = Field(..., description="Activity status")
    created_at: datetime.datetime = Field(..., description="Record creation timestamp")


# ======================================================================
# Feedback Cycle
# ======================================================================


class FeedbackCycleCreate(BaseModel):
    """Create a new feedback review cycle."""

    model_config = ConfigDict(strict=True, extra="forbid")

    cycle_name: str = Field(
        ..., min_length=1, description="Name of the feedback cycle",
    )
    start_date: FlexibleDate = Field(..., description="Cycle start date")
    end_date: FlexibleDate = Field(..., description="Cycle end date")
    is_active: bool = Field(True, description="Whether the cycle is currently active")

    @model_validator(mode="after")
    def end_after_start(self) -> FeedbackCycleCreate:
        if self.end_date <= self.start_date:
            raise ValueError("end_date must be after start_date")
        return self


class FeedbackCycleUpdate(BaseModel):
    """Partially update a feedback cycle."""

    model_config = ConfigDict(strict=True, extra="forbid")

    cycle_name: str | None = Field(None, description="Name of the feedback cycle")
    start_date: FlexibleDate | None = Field(None, description="Cycle start date")
    end_date: FlexibleDate | None = Field(None, description="Cycle end date")
    is_active: bool | None = Field(None, description="Whether the cycle is active")


class FeedbackCycleResponse(BaseModel):
    """Full feedback cycle detail."""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(..., description="Primary key")
    school_id: int = Field(..., description="Owning school")
    cycle_name: str = Field(..., description="Cycle name")
    start_date: datetime.date = Field(..., description="Start date")
    end_date: datetime.date = Field(..., description="End date")
    is_active: bool = Field(..., description="Whether the cycle is active")
    created_at: datetime.datetime = Field(..., description="Record creation timestamp")


# ======================================================================
# Staff Feedback
# ======================================================================


class FeedbackSubmitRequest(BaseModel):
    """
    Submit a feedback entry within a review cycle.

    ``reviewer_id`` is derived from JWT current_user — never from
    the request body. For ``feedback_type == 'self'``, the service
    layer enforces that reviewer_id == reviewee_id.
    """

    model_config = ConfigDict(strict=True, extra="forbid")

    cycle_id: int = Field(..., description="FK to staff_feedback_cycles")
    reviewee_id: FlexibleUUID = Field(..., description="Staff member being reviewed")
    feedback_type: str = Field(
        ..., description="Feedback type: self, peer, supervisor, subordinate",
    )
    ratings: dict[str, int] | None = Field(
        None,
        description="Structured ratings, e.g. {'punctuality': 4, 'communication': 5}. Values must be 1–5.",
    )
    qualitative_feedback: str | None = Field(
        None, description="Free-text qualitative feedback",
    )

    @field_validator("feedback_type")
    @classmethod
    def validate_feedback_type(cls, v: str) -> str:
        allowed = {"self", "peer", "supervisor", "subordinate"}
        if v not in allowed:
            raise ValueError(f"feedback_type must be one of {sorted(allowed)}")
        return v

    @field_validator("ratings")
    @classmethod
    def validate_ratings(cls, v: dict[str, int] | None) -> dict[str, int] | None:
        if v is not None:
            for key, val in v.items():
                if not isinstance(val, int) or not 1 <= val <= 5:
                    raise ValueError(
                        f"Rating value for '{key}' must be an integer between 1 and 5"
                    )
        return v


class StaffFeedbackResponse(BaseModel):
    """Full feedback entry detail."""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(..., description="Primary key")
    school_id: int = Field(..., description="Owning school")
    cycle_id: int = Field(..., description="FK to feedback cycle")
    reviewee_id: uuid.UUID = Field(..., description="Staff member reviewed")
    reviewer_id: uuid.UUID = Field(..., description="Staff member who submitted")
    feedback_type: str | None = Field(None, description="Feedback type")
    ratings: dict[str, int] | None = Field(None, description="Structured ratings")
    qualitative_feedback: str | None = Field(
        None, description="Free-text qualitative feedback",
    )
    is_submitted: bool = Field(..., description="Whether feedback was submitted")
    submitted_at: datetime.datetime | None = Field(
        None, description="Timestamp of submission",
    )
