"""
Class Schemas — API Contracts for Class (Grade + Section) Management

Schema inventory:
    - ``ClassCreate``   — fields to create a new class
    - ``ClassUpdate``   — partially updatable fields
    - ``ClassResponse`` — full read representation
    - ``ClassStudentResponse``  — student in a class
    - ``ClassSummaryResponse``  — aggregated class overview
    - ``ClassBulkCreate``       — batch create classes
    - ``AssignClassTeacherRequest`` — assign teacher to class
"""

import datetime as dt
from uuid import UUID  # noqa: TCH003

from pydantic import BaseModel, ConfigDict, Field


# ======================================================================
# Create
# ======================================================================

class ClassCreate(BaseModel):
    """
    Payload for creating a new class.

    ``school_id`` is **not** accepted — it comes from the JWT context.
    ``academic_year_id`` is required — the caller must specify the year.
    """

    model_config = ConfigDict(strict=True, extra="forbid")

    academic_year_id: int = Field(
        ...,
        description="FK to academic_years.id — year this class belongs to",
    )
    grade_level: int = Field(
        ...,
        ge=-2,
        le=12,
        description="Numeric grade level (-2=Nursery, -1=LKG, 0=UKG, 1–12=Class)",
        examples=[10],
    )
    section: str = Field(
        ...,
        min_length=1,
        max_length=10,
        description="Section identifier, e.g. 'A', 'B'",
        examples=["A"],
    )
    stream_id: int | None = Field(
        default=None,
        description="FK to streams.id — only for grades 11–12",
    )
    class_teacher_id: int | None = Field(
        default=None,
        description="FK to teachers.teacher_id — assigned class teacher",
    )
    max_students: int = Field(
        default=40,
        ge=1,
        le=200,
        description="Maximum student capacity",
    )
    room_number: str | None = Field(
        default=None,
        max_length=50,
        description="Physical classroom identifier",
    )
    is_active: bool = Field(
        default=True,
        description="Whether this class is currently active",
    )


# ======================================================================
# Update
# ======================================================================

class ClassUpdate(BaseModel):
    """Partial-update payload for a class."""

    model_config = ConfigDict(extra="forbid")

    stream_id: int | None = None
    class_teacher_id: int | None = None
    max_students: int | None = Field(default=None, ge=1, le=200)
    room_number: str | None = Field(default=None, max_length=50)
    is_active: bool | None = None


# ======================================================================
# Response
# ======================================================================

class ClassResponse(BaseModel):
    """Full class representation."""

    model_config = ConfigDict(from_attributes=True)

    class_id: int
    school_id: int
    academic_year_id: int
    grade_level: int
    section: str
    stream_id: int | None
    class_teacher_id: int | None
    max_students: int | None
    current_strength: int | None
    room_number: str | None
    is_active: bool | None
    created_at: dt.datetime | None
    updated_at: dt.datetime | None


# ======================================================================
# Student in a Class
# ======================================================================

class ClassStudentResponse(BaseModel):
    """A student enrolled in a class."""

    model_config = ConfigDict(from_attributes=True)

    student_id: int
    full_name: str
    roll_number: str | None = None
    is_active: bool


# ======================================================================
# Class Summary (aggregated)
# ======================================================================

class ClassSummaryResponse(BaseModel):
    """Aggregated overview of a class."""

    model_config = ConfigDict(from_attributes=True)

    class_id: int
    name: str
    section: str
    grade_level: int
    student_count: int
    subject_count: int
    period_count: int
    class_teacher_name: str | None = None


# ======================================================================
# Bulk Create
# ======================================================================

class ClassBulkCreate(BaseModel):
    """Payload for creating multiple classes at once."""

    model_config = ConfigDict(extra="forbid")

    classes: list[ClassCreate] = Field(
        ...,
        min_length=1,
        max_length=50,
    )


# ======================================================================
# Assign Class Teacher
# ======================================================================

class AssignClassTeacherRequest(BaseModel):
    """Payload for assigning a teacher to a class."""

    model_config = ConfigDict(extra="forbid")

    teacher_id: int