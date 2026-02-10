"""
ClassSubject Schemas — API Contracts for Class-Subject Mapping

Schema inventory:
    - ``ClassSubjectCreate``   — fields to link a subject to a class
    - ``ClassSubjectUpdate``   — partially updatable fields
    - ``ClassSubjectResponse`` — full read representation
"""

import datetime as dt

from pydantic import BaseModel, ConfigDict, Field


# ======================================================================
# Create
# ======================================================================

class ClassSubjectCreate(BaseModel):
    """
    Payload for linking a subject to a class.
    """

    model_config = ConfigDict(strict=True, extra="forbid")

    class_id: int = Field(
        ...,
        description="FK to classes.class_id",
    )
    subject_id: int = Field(
        ...,
        description="FK to subjects.subject_id",
    )
    stream_id: int | None = Field(
        default=None,
        description="FK to streams.id — optional stream filter",
    )
    primary_teacher_id: int | None = Field(
        default=None,
        description="FK to teachers.teacher_id — primary teacher",
    )
    is_elective: bool = Field(
        default=False,
        description="Whether this subject is an elective in this class",
    )


# ======================================================================
# Update
# ======================================================================

class ClassSubjectUpdate(BaseModel):
    """Partial-update payload for a class-subject mapping."""

    model_config = ConfigDict(extra="forbid")

    stream_id: int | None = None
    primary_teacher_id: int | None = None
    is_elective: bool | None = None


# ======================================================================
# Response
# ======================================================================

class ClassSubjectResponse(BaseModel):
    """Full class-subject mapping representation."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    class_id: int
    subject_id: int
    stream_id: int | None
    primary_teacher_id: int | None
    is_elective: bool | None
    created_at: dt.datetime | None