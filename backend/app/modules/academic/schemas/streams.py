"""
Stream Schemas — API Contracts for Academic Stream Management

Schema inventory:
    - ``StreamCreate``   — fields to create a new stream
    - ``StreamUpdate``   — partially updatable fields
    - ``StreamResponse`` — full read representation
"""

import datetime as dt

from pydantic import BaseModel, ConfigDict, Field


# ======================================================================
# Create
# ======================================================================

class StreamCreate(BaseModel):
    """
    Payload for creating a new academic stream.

    ``school_id`` is **not** accepted — it comes from the JWT context.
    """

    model_config = ConfigDict(strict=True, extra="forbid")

    code: str | None = Field(
        default=None,
        max_length=20,
        description="Short code, e.g. 'SCI', 'COM', 'ARTS'",
        examples=["SCI"],
    )
    name: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="Human-readable stream name",
        examples=["Science"],
    )
    description: str | None = Field(
        default=None,
        description="Optional long description",
    )
    is_active: bool = Field(
        default=True,
        description="Whether this stream is active",
    )


# ======================================================================
# Update
# ======================================================================

class StreamUpdate(BaseModel):
    """Partial-update payload for a stream."""

    model_config = ConfigDict(extra="forbid")

    code: str | None = Field(default=None, max_length=20)
    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = None
    is_active: bool | None = None


# ======================================================================
# Response
# ======================================================================

class StreamResponse(BaseModel):
    """Full stream representation."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: int
    code: str | None
    name: str
    description: str | None
    is_active: bool | None
    created_at: dt.datetime | None
    updated_at: dt.datetime | None