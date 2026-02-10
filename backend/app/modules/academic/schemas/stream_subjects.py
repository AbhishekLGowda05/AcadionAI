"""
StreamSubject Schemas — API Contracts for Stream-Subject Mapping

Schema inventory:
    - ``StreamSubjectCreate``   — fields to link a subject to a stream
    - ``StreamSubjectResponse`` — full read representation
"""

import datetime as dt

from pydantic import BaseModel, ConfigDict, Field


# ======================================================================
# Create
# ======================================================================

class StreamSubjectCreate(BaseModel):
    """
    Payload for linking a subject to a stream.

    Both IDs are required.  No update schema — delete and re-create
    (the only mutable field is ``is_compulsory``, which can be handled
    via a dedicated endpoint if needed).
    """

    model_config = ConfigDict(strict=True, extra="forbid")

    stream_id: int = Field(
        ...,
        description="FK to streams.id",
    )
    subject_id: int = Field(
        ...,
        description="FK to subjects.subject_id",
    )
    is_compulsory: bool = Field(
        default=True,
        description="Whether this subject is compulsory within the stream",
    )


# ======================================================================
# Response
# ======================================================================

class StreamSubjectResponse(BaseModel):
    """Full stream-subject mapping representation."""

    model_config = ConfigDict(from_attributes=True)

    stream_id: int
    subject_id: int
    is_compulsory: bool | None
    created_at: dt.datetime | None