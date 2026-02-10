"""
ClassPeriod Schemas — API Contracts for Period/Slot Management

Schema inventory:
    - ``ClassPeriodCreate``   — fields to create a new period slot
    - ``ClassPeriodUpdate``   — partially updatable fields
    - ``ClassPeriodResponse`` — full read representation
"""

import datetime as dt

from pydantic import BaseModel, ConfigDict, Field, model_validator
from typing_extensions import Self


# ======================================================================
# Create
# ======================================================================

class ClassPeriodCreate(BaseModel):
    """
    Payload for creating a new period slot.

    ``school_id`` is **not** accepted — it comes from the JWT context.
    """

    model_config = ConfigDict(strict=True, extra="forbid")

    academic_year_id: int = Field(
        ...,
        description="FK to academic_years.id",
    )
    name: str = Field(
        ...,
        min_length=1,
        max_length=50,
        description="Period label, e.g. 'Period 1', 'Lunch Break'",
        examples=["Period 1"],
    )
    start_time: dt.time = Field(
        ...,
        description="Period start time",
        examples=["08:00:00"],
    )
    end_time: dt.time = Field(
        ...,
        description="Period end time",
        examples=["08:45:00"],
    )
    type: str = Field(
        default="academic",
        max_length=20,
        description="Period type: academic, break, lunch, assembly",
        examples=["academic"],
    )
    ordering: int = Field(
        ...,
        ge=1,
        le=20,
        description="Sequence number for ordering periods in a day",
        examples=[1],
    )
    is_active: bool = Field(
        default=True,
        description="Whether this period slot is active",
    )

    @model_validator(mode="after")
    def validate_time_range(self) -> Self:
        if self.end_time <= self.start_time:
            msg = "end_time must be after start_time"
            raise ValueError(msg)
        return self


# ======================================================================
# Update
# ======================================================================

class ClassPeriodUpdate(BaseModel):
    """Partial-update payload for a period slot."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=50)
    start_time: dt.time | None = None
    end_time: dt.time | None = None
    type: str | None = Field(default=None, max_length=20)
    ordering: int | None = Field(default=None, ge=1, le=20)
    is_active: bool | None = None

    @model_validator(mode="after")
    def validate_time_range(self) -> Self:
        if (
            self.start_time is not None
            and self.end_time is not None
            and self.end_time <= self.start_time
        ):
            msg = "end_time must be after start_time"
            raise ValueError(msg)
        return self


# ======================================================================
# Response
# ======================================================================

class ClassPeriodResponse(BaseModel):
    """Full period slot representation."""

    model_config = ConfigDict(from_attributes=True)

    period_id: int
    school_id: int
    academic_year_id: int
    name: str
    start_time: dt.time
    end_time: dt.time
    type: str | None
    ordering: int
    is_active: bool | None
    created_at: dt.datetime | None