"""
Subject Schemas — API Contracts for Subject Management

Schema inventory:
    - ``SubjectCreate``   — fields to create a new subject
    - ``SubjectUpdate``   — partially updatable fields
    - ``SubjectResponse`` — full read representation
"""

import datetime as dt
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


# ======================================================================
# Create
# ======================================================================

class SubjectCreate(BaseModel):
    """
    Payload for creating a new subject.

    ``school_id`` is **not** accepted — it comes from the JWT context.
    """

    model_config = ConfigDict(strict=True, extra="forbid")

    name: str = Field(
        ...,
        min_length=1,
        max_length=255,
        description="Subject name",
        examples=["Mathematics"],
    )
    short_code: str | None = Field(
        default=None,
        max_length=20,
        description="Short code, e.g. 'MATH', 'PHY'",
        examples=["MATH"],
    )
    description: str | None = Field(
        default=None,
        description="Optional long description",
    )
    category: str | None = Field(
        default=None,
        max_length=100,
        description="Subject category, e.g. 'Science', 'Language'",
        examples=["Science"],
    )
    is_active: bool = Field(
        default=True,
        description="Whether this subject is currently offered",
    )
    is_compulsory: bool = Field(
        default=True,
        description="Whether this subject is compulsory by default",
    )
    total_periods_per_week: int | None = Field(
        default=None,
        ge=0,
        le=50,
        description="Default periods per week allocation",
    )
    credit_hours: Decimal | None = Field(
        default=None,
        ge=0,
        description="Credit hours for the subject",
    )


# ======================================================================
# Update
# ======================================================================

class SubjectUpdate(BaseModel):
    """Partial-update payload for a subject."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=255)
    short_code: str | None = Field(default=None, max_length=20)
    description: str | None = None
    category: str | None = Field(default=None, max_length=100)
    is_active: bool | None = None
    is_compulsory: bool | None = None
    total_periods_per_week: int | None = Field(default=None, ge=0, le=50)
    credit_hours: Decimal | None = Field(default=None, ge=0)


# ======================================================================
# Response
# ======================================================================

class SubjectResponse(BaseModel):
    """Full subject representation."""

    model_config = ConfigDict(from_attributes=True)

    subject_id: int
    school_id: int
    name: str
    short_code: str | None
    description: str | None
    category: str | None
    is_active: bool | None
    is_compulsory: bool | None
    total_periods_per_week: int | None
    credit_hours: Decimal | None
    created_at: dt.datetime | None
    updated_at: dt.datetime | None