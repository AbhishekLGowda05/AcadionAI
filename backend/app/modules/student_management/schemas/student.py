"""
Student Schemas — API Contracts for Student Management

Schema inventory:
    Request-facing (client → server):
        - ``StudentCreate``       — POST /students/
        - ``StudentUpdate``       — PATCH /students/{id}
        - ``StudentStatusUpdate`` — PATCH /students/{id}/status

    Response-facing (server → client):
        - ``ProfileSummary``   — lightweight profile data joined from ``profiles``
        - ``StudentListItem``  — compact row for paginated list endpoints
        - ``StudentResponse``  — full single-record response with nested contacts

Security note
-------------
``school_id``, ``is_active``, ``created_at``, ``updated_at``, and all PKs are
**system-owned fields** — they never appear in Create or Update schemas.
``school_id`` is always injected from the verified JWT by the service layer.
"""

from __future__ import annotations

import datetime as dt
from enum import Enum
from typing import TYPE_CHECKING
from uuid import UUID  # noqa: TCH003

from pydantic import BaseModel, ConfigDict, Field, field_validator

if TYPE_CHECKING:
    from app.modules.student_management.schemas.student_contact import (
        StudentContactResponse,
    )


# ======================================================================
# Enums
# ======================================================================

class AcademicStatus(str, Enum):  # noqa: UP042
    """
    Maps byte-for-byte to the ``academic_status`` PostgreSQL ENUM.
    Values must exactly match what the database stores.
    """

    active = "active"
    inactive = "inactive"
    graduated = "graduated"
    transferred = "transferred"
    expelled = "expelled"
    suspended = "suspended"
    on_leave = "on_leave"


# ======================================================================
# Nested helper — profile data
# ======================================================================

class ProfileSummary(BaseModel):
    """
    Lightweight representation of the linked ``profiles`` row.

    Populated when the service layer joins to the ``profiles`` table.
    Personal identity data (name, DOB, gender, address) lives there, not
    on the ``students`` table, so this schema bridges the gap for display.
    """

    model_config = ConfigDict(from_attributes=True)

    user_id: UUID = Field(description="Supabase auth / profiles UUID")
    first_name: str | None = Field(
        default=None,
        description="First name from profiles",
    )
    last_name: str | None = Field(
        default=None,
        description="Last name from profiles",
    )
    email: str | None = Field(
        default=None,
        description="Email from profiles",
    )
    phone: str | None = Field(
        default=None,
        description="Phone number from profiles",
    )
    gender: str | None = Field(
        default=None,
        description="Gender from profiles",
    )
    date_of_birth: dt.date | None = Field(
        default=None,
        description="Date of birth from profiles",
    )
    avatar_url: str | None = Field(
        default=None,
        description="Profile photo URL from profiles",
    )


# ======================================================================
# Create
# ======================================================================

class StudentCreate(BaseModel):
    """
    Payload for enrolling a new student.

    ``school_id`` is **not** accepted — it is always injected from the
    verified JWT by the service layer. Never expose this to clients.

    ``user_id`` is required — it links the enrollment record to an
    existing Supabase auth account and ``profiles`` row.
    """

    model_config = ConfigDict(extra="forbid")

    # Required: auth/profile link
    user_id: UUID = Field(
        ...,
        description=(
            "UUID of the existing profiles / auth.users account to link "
            "this student enrollment to. One account = one student."
        ),
    )

    # Class & teacher assignment
    current_class_id: int | None = Field(
        default=None,
        description="FK → classes.class_id — class to assign the student to on enrollment",
    )
    proctor_teacher_id: int | None = Field(
        default=None,
        description="FK → teachers.teacher_id — assigned proctor/mentor teacher",
    )

    # Enrollment details
    admission_number: str | None = Field(
        default=None,
        max_length=50,
        description=(
            "School-scoped admission number. "
            "Uniqueness within the school is enforced by the service layer."
        ),
    )
    roll_number: str | None = Field(
        default=None,
        max_length=50,
        description="Roll number within the current class",
    )
    enrollment_date: dt.date | None = Field(
        default=None,
        description="Date the student first enrolled. Cannot be a future date.",
    )
    admission_class: int | None = Field(
        default=None,
        ge=0,
        le=12,
        description=(
            "Grade level at which the student was first admitted. "
            "0 = pre-primary, 1–12 = Class 1 to 12."
        ),
    )
    previous_school: str | None = Field(
        default=None,
        max_length=255,
        description="Name of the school the student transferred from, if any",
    )

    # Status — defaults to 'active'; explicit override allowed on create
    academic_status: AcademicStatus | None = Field(
        default=None,
        description=(
            "Enrollment status. Defaults to 'active' if not supplied. "
            "Use the dedicated status endpoint for post-creation status changes."
        ),
    )

    # Medical / health metadata
    blood_group: str | None = Field(
        default=None,
        max_length=10,
        description="Blood group, e.g. 'A+', 'O-'",
    )
    allergies: str | None = Field(
        default=None,
        max_length=1000,
        description="Known allergies — free-text for medical reference",
    )
    medical_conditions: str | None = Field(
        default=None,
        max_length=1000,
        description="Chronic or notable medical conditions",
    )
    special_needs: str | None = Field(
        default=None,
        max_length=1000,
        description="Special educational or physical needs",
    )

    # Administrative
    notes: str | None = Field(
        default=None,
        max_length=2000,
        description="Admin notes about this student",
    )

    # ------------------------------------------------------------------
    # Validators
    # ------------------------------------------------------------------

    @field_validator("enrollment_date", mode="after")
    @classmethod
    def enrollment_date_not_future(cls, v: dt.date | None) -> dt.date | None:
        """Enrollment cannot be scheduled in the future."""
        if v is not None and v > dt.datetime.now(tz=dt.timezone.utc).date():  # noqa: UP017
            raise ValueError("enrollment_date cannot be a future date")
        return v


# ======================================================================
# Update
# ======================================================================

class StudentUpdate(BaseModel):
    """
    Partial-update payload for PATCH /students/{id}.

    Every field is optional to support correct PATCH semantics.
    The service layer applies only the fields explicitly provided.

    ``user_id`` is excluded — it cannot be changed after enrollment.
    ``school_id``, ``is_active``, ``created_at``, ``updated_at`` are
    system-owned and never accepted from the client.
    """

    model_config = ConfigDict(extra="forbid")

    # Class & teacher assignment
    current_class_id: int | None = Field(
        default=None,
        description="FK → classes.class_id — update the student's assigned class",
    )
    proctor_teacher_id: int | None = Field(
        default=None,
        description="FK → teachers.teacher_id — update the assigned proctor teacher",
    )

    # Enrollment details
    admission_number: str | None = Field(
        default=None,
        max_length=50,
        description="School-scoped admission number",
    )
    roll_number: str | None = Field(
        default=None,
        max_length=50,
        description="Roll number within the current class",
    )
    enrollment_date: dt.date | None = Field(
        default=None,
        description="Date of first enrollment. Cannot be a future date.",
    )
    admission_class: int | None = Field(
        default=None,
        ge=0,
        le=12,
        description="Grade level at first admission (0 = pre-primary, 1–12 = Class 1–12)",
    )
    previous_school: str | None = Field(
        default=None,
        max_length=255,
        description="Name of the previous school (for transfer students)",
    )

    # Medical / health metadata
    blood_group: str | None = Field(
        default=None,
        max_length=10,
        description="Blood group, e.g. 'A+', 'O-'",
    )
    allergies: str | None = Field(
        default=None,
        max_length=1000,
        description="Known allergies — free-text for medical reference",
    )
    medical_conditions: str | None = Field(
        default=None,
        max_length=1000,
        description="Chronic or notable medical conditions",
    )
    special_needs: str | None = Field(
        default=None,
        max_length=1000,
        description="Special educational or physical needs",
    )

    # Administrative
    notes: str | None = Field(
        default=None,
        max_length=2000,
        description="Admin notes about this student",
    )

    # ------------------------------------------------------------------
    # Validators
    # ------------------------------------------------------------------

    @field_validator("enrollment_date", mode="after")
    @classmethod
    def enrollment_date_not_future(cls, v: dt.date | None) -> dt.date | None:
        """Enrollment cannot be scheduled in the future."""
        if v is not None and v > dt.datetime.now(tz=dt.timezone.utc).date():  # noqa: UP017
            raise ValueError("enrollment_date cannot be a future date")
        return v


# ======================================================================
# Status update (dedicated endpoint)
# ======================================================================

class StudentStatusUpdate(BaseModel):
    """
    Payload for PATCH /students/{id}/status.

    Isolates status transitions to a dedicated schema so that:
    - Status changes can be audited separately.
    - Accidental field updates via the wrong endpoint are prevented.
    - The ``reason`` is captured alongside the status change.
    """

    model_config = ConfigDict(extra="forbid")

    academic_status: AcademicStatus = Field(
        ...,
        description=(
            "New enrollment status. Valid values: "
            "active, inactive, transferred_out, alumni, deceased."
        ),
    )
    reason: str | None = Field(
        default=None,
        max_length=500,
        description=(
            "Optional free-text reason for the status change, "
            "e.g. 'Student transferred to ABC School on 2026-03-01'."
        ),
    )


# ======================================================================
# List item (compact — for paginated list endpoints)
# ======================================================================

class StudentListItem(BaseModel):
    """
    Compact student row for GET /students/ paginated list.

    Sensitive fields (allergies, medical_conditions, special_needs) are
    intentionally excluded — they belong only in the full detail view.
    """

    model_config = ConfigDict(from_attributes=True)

    student_id: int
    user_id: UUID = Field(description="FK → profiles.user_id — linked auth account")
    admission_number: str | None = Field(
        default=None,
        description="School-scoped admission number",
    )
    roll_number: str | None = Field(
        default=None,
        description="Roll number in the current class",
    )
    current_class_id: int | None = Field(
        default=None,
        description="FK → classes.class_id — currently assigned class",
    )
    academic_status: AcademicStatus | None = Field(
        default=None,
        description="Current enrollment status",
    )
    enrollment_date: dt.date | None = Field(
        default=None,
        description="Date of first enrollment",
    )
    is_active: bool | None = Field(
        default=None,
        description="Whether the student record is currently active",
    )


# ======================================================================
# Full response
# ======================================================================

class StudentResponse(BaseModel):
    """
    Full single-record response for GET /students/{id}.

    Includes all ``students`` table columns plus:
    - ``contacts``: auto-embedded from the ``selectin``-loaded relationship.
    - ``profile``: optional, populated when the service joins to ``profiles``.
    """

    model_config = ConfigDict(from_attributes=True)

    # PKs & system fields
    student_id: int
    user_id: UUID = Field(description="FK → profiles.user_id — linked auth account")
    school_id: int = Field(description="FK → schools.school_id — tenant isolation key")

    # Class & teacher assignment
    current_class_id: int | None = Field(
        default=None,
        description="FK → classes.class_id — currently assigned class",
    )
    proctor_teacher_id: int | None = Field(
        default=None,
        description="FK → teachers.teacher_id — assigned proctor/mentor teacher",
    )

    # Enrollment details
    admission_number: str | None = None
    roll_number: str | None = None
    enrollment_date: dt.date | None = None
    admission_class: int | None = Field(
        default=None,
        description="Grade level at first admission (0 = pre-primary, 1–12 = Class 1–12)",
    )
    previous_school: str | None = Field(
        default=None,
        description="Name of previous school, for transfer students",
    )

    # Status
    academic_status: AcademicStatus | None = Field(
        default=None,
        description="Current enrollment status",
    )

    # Medical / health
    blood_group: str | None = None
    allergies: str | None = Field(
        default=None,
        description="Known allergies — only present in the full detail view",
    )
    medical_conditions: str | None = Field(
        default=None,
        description="Chronic or notable conditions — only present in the full detail view",
    )
    special_needs: str | None = Field(
        default=None,
        description="Special educational or physical needs — only in the full detail view",
    )

    # Administrative
    notes: str | None = None
    is_active: bool | None = None

    # Timestamps (system-owned, read-only)
    created_at: dt.datetime | None = None
    updated_at: dt.datetime | None = None

    # Nested: selectin-loaded contacts
    contacts: list[StudentContactResponse] = Field(
        default_factory=list,
        description=(
            "Parent/guardian contacts. Auto-loaded via selectin relationship. "
            "Ordered primary contact first."
        ),
    )

    # Nested: optional profile join
    profile: ProfileSummary | None = Field(
        default=None,
        description=(
            "Personal profile data joined from the ``profiles`` table. "
            "Populated only when the service performs a profile join."
        ),
    )


# ======================================================================
# Student Achievement
# ======================================================================

VALID_ACHIEVEMENT_TYPES = {"academic", "sports", "cultural", "co-curricular", "other"}


class AchievementCreate(BaseModel):
    """Create a new student achievement record."""

    model_config = ConfigDict(strict=True, extra="forbid")

    title: str = Field(..., min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    achievement_type: str | None = Field(default=None)
    date_awarded: dt.date | None = Field(default=None)
    academic_year_id: int = Field(
        ..., description="Required: academic year for this achievement",
    )
    category_id: int | None = Field(default=None)
    points_awarded: int = Field(
        default=0,
        ge=0,
        description="Points to award (admin-set, not auto-calculated)",
    )

    @field_validator("achievement_type")
    @classmethod
    def validate_type(cls, v: str | None) -> str | None:
        if v is not None and v not in VALID_ACHIEVEMENT_TYPES:
            raise ValueError(f"achievement_type must be one of {VALID_ACHIEVEMENT_TYPES}")
        return v


class AchievementResponse(BaseModel):
    """Full achievement record response."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    student_id: int
    school_id: int
    academic_year_id: int
    title: str
    description: str | None = None
    achievement_type: str | None = None
    date_awarded: dt.date | None = None
    points_awarded: int
    is_verified: bool
    awarded_by_user_id: UUID | None = None
    category_id: int | None = None
    certificate_issued: bool = False
    certificate_number: str | None = None
    certificate_url: str | None = None
    created_at: dt.datetime
    updated_at: dt.datetime


class AchievementVerifyResponse(BaseModel):
    """Response after verifying an achievement."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    is_verified: bool
    message: str = "Achievement verified successfully."
