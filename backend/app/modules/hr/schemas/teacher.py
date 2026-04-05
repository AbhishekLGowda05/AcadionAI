"""
Teacher, TeacherSubject & EmploymentStatus Schemas

Pydantic v2 API contracts for staff identity and subject assignments.
"""

from __future__ import annotations

import datetime
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator

# Re-export time for schema usage
from datetime import time  # noqa: F811


# ── Shared pagination wrapper ─────────────────────────────────────────

class PaginatedResponse(BaseModel):
    """Wrapper for paginated list responses."""

    total: int = Field(..., description="Total matching records")
    limit: int = Field(..., description="Records per page")
    offset: int = Field(..., description="Pagination offset")
    items: list  # Override with specific type in each usage


# ======================================================================
# EmploymentStatus
# ======================================================================


class EmploymentStatusCreate(BaseModel):
    """Create a new employment status entry."""

    model_config = ConfigDict(extra="forbid")

    status_name: str = Field(
        ..., min_length=1, max_length=100, description="Name of the employment status, e.g. 'Full-time'"
    )
    description: str | None = Field(None, max_length=500, description="Optional description of the status")
    is_active: bool = Field(True, description="Whether this status is currently usable")


class EmploymentStatusUpdate(BaseModel):
    """Partially update an employment status."""

    model_config = ConfigDict(extra="forbid")

    status_name: str | None = Field(None, max_length=100, description="Name of the employment status")
    description: str | None = Field(None, max_length=500, description="Optional description of the status")
    is_active: bool | None = Field(None, description="Whether this status is currently usable")


class EmploymentStatusResponse(BaseModel):
    """Full employment status representation."""

    model_config = ConfigDict(from_attributes=True)

    status_id: int = Field(..., description="Primary key")
    school_id: int = Field(..., description="Owning school")
    status_name: str = Field(..., description="Name of the employment status")
    description: str | None = Field(None, description="Optional description")
    is_active: bool = Field(..., description="Whether this status is currently usable")


# ======================================================================
# Teacher
# ======================================================================


class TeacherCreate(BaseModel):
    """Create a new teacher / staff record."""

    model_config = ConfigDict(extra="forbid")

    user_id: uuid.UUID = Field(..., description="Links to an existing user profile")
    employee_id: str | None = Field(None, max_length=50, description="Optional employee ID / payroll code")
    hire_date: datetime.date | None = Field(None, description="Date the teacher was hired")
    employment_status_id: int | None = Field(
        None, description="FK to employment_statuses"
    )
    department: str | None = Field(None, max_length=100, description="e.g. 'Science', 'Admin'")
    designation: str | None = Field(None, max_length=100, description="e.g. 'Senior Teacher', 'HOD'")
    subject_specialization: str | None = Field(
        None, max_length=255, description="Primary subject specialization"
    )
    years_of_experience: int | None = Field(
        None, ge=0, le=60, description="Total years of teaching experience"
    )
    qualifications: list[dict] = Field(
        default_factory=list, max_length=50, description="List of qualification objects (JSONB)"
    )
    certifications: list[dict] = Field(
        default_factory=list, max_length=50, description="List of certification objects (JSONB)"
    )
    is_certified: bool = Field(False, description="Whether the teacher holds certification")
    bio: str | None = Field(None, max_length=2000, description="Short biography / about text")

class TeacherUpdate(BaseModel):
    """Partially update a teacher record. user_id cannot be changed."""

    model_config = ConfigDict(extra="forbid")

    employee_id: str | None = Field(None, max_length=50, description="Optional employee ID / payroll code")
    hire_date: datetime.date | None = Field(None, description="Date the teacher was hired")
    employment_status_id: int | None = Field(
        None, description="FK to employment_statuses"
    )
    department: str | None = Field(None, max_length=100, description="e.g. 'Science', 'Admin'")
    designation: str | None = Field(None, max_length=100, description="e.g. 'Senior Teacher', 'HOD'")
    subject_specialization: str | None = Field(
        None, max_length=255, description="Primary subject specialization"
    )
    years_of_experience: int | None = Field(
        None, ge=0, le=60, description="Total years of teaching experience"
    )
    qualifications: list[dict] | None = Field(
        None, max_length=50, description="List of qualification objects (JSONB)"
    )
    certifications: list[dict] | None = Field(
        None, max_length=50, description="List of certification objects (JSONB)"
    )
    is_certified: bool | None = Field(
        None, description="Whether the teacher holds certification"
    )
    bio: str | None = Field(None, max_length=2000, description="Short biography / about text")
    is_active: bool | None = Field(None, description="Soft-active flag")

class TeacherSummary(BaseModel):
    """Lightweight teacher representation for list endpoints."""

    model_config = ConfigDict(from_attributes=True)

    teacher_id: int = Field(..., description="Primary key")
    user_id: uuid.UUID = Field(..., description="Linked user profile ID")
    school_id: int = Field(..., description="Owning school")
    employee_id: str | None = Field(None, description="Employee ID / payroll code")
    department: str | None = Field(None, description="Department name")
    designation: str | None = Field(None, description="Designation / role title")
    is_active: bool = Field(..., description="Whether the teacher is active")
    hire_date: datetime.date | None = Field(None, description="Date the teacher was hired")


class TeacherResponse(BaseModel):
    """Full teacher detail response."""

    model_config = ConfigDict(from_attributes=True)

    teacher_id: int = Field(..., description="Primary key")
    user_id: uuid.UUID = Field(..., description="Linked user profile ID")
    school_id: int = Field(..., description="Owning school")
    employee_id: str | None = Field(None, description="Employee ID / payroll code")
    department: str | None = Field(None, description="Department name")
    designation: str | None = Field(None, description="Designation / role title")
    is_active: bool = Field(..., description="Whether the teacher is active")
    hire_date: datetime.date | None = Field(None, description="Date the teacher was hired")
    subject_specialization: str | None = Field(
        None, description="Primary subject specialization"
    )
    years_of_experience: int | None = Field(
        None, description="Total years of teaching experience"
    )
    qualifications: list[dict] = Field(
        default_factory=list, description="Qualification objects"
    )
    certifications: list[dict] = Field(
        default_factory=list, description="Certification objects"
    )
    is_certified: bool = Field(..., description="Whether the teacher holds certification")
    bio: str | None = Field(None, description="Short biography")
    created_at: datetime.datetime = Field(..., description="Record creation timestamp")
    updated_at: datetime.datetime = Field(..., description="Last update timestamp")
    employment_status: EmploymentStatusResponse | None = Field(
        None, description="Nested employment status detail"
    )


# ======================================================================
# TeacherSubject
# ======================================================================


class TeacherSubjectCreate(BaseModel):
    """Assign a subject to a teacher."""

    model_config = ConfigDict(extra="forbid")

    subject_id: int = Field(..., description="FK to subjects table")
    is_primary: bool = Field(False, description="Whether this is the teacher's primary subject")
    proficiency_level: str = Field(
        "intermediate",
        description="Proficiency level: beginner, intermediate, advanced, expert",
    )
    years_teaching_subject: int = Field(
        0, description="Years teaching this specific subject"
    )
    certification_number: str | None = Field(
        None, max_length=100, description="Subject-specific certification number"
    )

    @field_validator("proficiency_level")
    @classmethod
    def validate_proficiency(cls, v: str) -> str:
        allowed = {"beginner", "intermediate", "advanced", "expert"}
        if v not in allowed:
            raise ValueError(f"proficiency_level must be one of {sorted(allowed)}")
        return v

    @field_validator("years_teaching_subject")
    @classmethod
    def years_non_negative(cls, v: int) -> int:
        if v < 0:
            raise ValueError("years_teaching_subject must be >= 0")
        if v > 60:
            raise ValueError("years_teaching_subject cannot exceed 60")
        return v


class TeacherSubjectUpdate(BaseModel):
    """Partially update a teacher-subject assignment."""

    model_config = ConfigDict(extra="forbid")

    is_primary: bool | None = Field(
        None, description="Whether this is the teacher's primary subject"
    )
    proficiency_level: str | None = Field(
        None,
        description="Proficiency level: beginner, intermediate, advanced, expert",
    )
    years_teaching_subject: int | None = Field(
        None, description="Years teaching this specific subject"
    )
    certification_number: str | None = Field(
        None, max_length=100, description="Subject-specific certification number"
    )

    @field_validator("proficiency_level")
    @classmethod
    def validate_proficiency(cls, v: str | None) -> str | None:
        if v is not None:
            allowed = {"beginner", "intermediate", "advanced", "expert"}
            if v not in allowed:
                raise ValueError(f"proficiency_level must be one of {sorted(allowed)}")
        return v

    @field_validator("years_teaching_subject")
    @classmethod
    def years_non_negative(cls, v: int | None) -> int | None:
        if v is not None and v < 0:
            raise ValueError("years_teaching_subject must be >= 0")
        if v is not None and v > 60:
            raise ValueError("years_teaching_subject cannot exceed 60")
        return v


class TeacherSubjectResponse(BaseModel):
    """Full teacher-subject assignment detail."""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(..., description="Primary key")
    teacher_id: int = Field(..., description="FK to teachers")
    subject_id: int = Field(..., description="FK to subjects")
    is_primary: bool = Field(..., description="Whether this is the primary subject")
    proficiency_level: str = Field(..., description="Proficiency level")
    years_teaching_subject: int = Field(
        ..., description="Years teaching this subject"
    )
    certification_number: str | None = Field(
        None, description="Subject-specific certification number"
    )
    created_at: datetime.datetime = Field(..., description="Record creation timestamp")


# ======================================================================
# Paginated Wrappers
# ======================================================================


class TeacherListResponse(PaginatedResponse):
    """Paginated list of teacher summaries."""

    items: list[TeacherSummary] = Field(  # type: ignore[assignment]
        default_factory=list, description="Page of teacher summaries"
    )


# ======================================================================
# Enhanced Teacher List (with nested subjects)
# ======================================================================


class TeacherSubjectBriefResponse(BaseModel):
    """Lightweight subject assignment for teacher list views."""

    model_config = ConfigDict(from_attributes=True)

    assignment_id: int = Field(..., description="teacher_subjects.id")
    subject_id: int = Field(..., description="FK to subjects")
    subject_name: str | None = Field(None, description="Subject name from subjects table")
    is_primary: bool = Field(..., description="Whether this is the primary subject")


class TeacherWithSubjectsResponse(BaseModel):
    """Teacher row with nested subject assignments for filtered list endpoint."""

    model_config = ConfigDict(from_attributes=True)

    teacher_id: int
    user_id: uuid.UUID
    school_id: int
    department: str | None = None
    subject_specialization: str | None = None
    hire_date: datetime.date | None = None
    employment_status_id: int | None = None
    years_of_experience: int = 0
    is_certified: bool = False
    is_active: bool = True
    designation: str | None = None
    employee_id: str | None = None
    first_name: str | None = None
    last_name: str | None = None
    profile_picture_url: str | None = None
    subjects: list[TeacherSubjectBriefResponse] = Field(default_factory=list)


# ======================================================================
# Teacher Timetable
# ======================================================================


class TeacherTimetableSlot(BaseModel):
    """A single slot in a teacher's weekly timetable."""

    model_config = ConfigDict(from_attributes=True)

    timetable_id: int
    day_of_week: str
    period_id: int
    period_name: str | None = None
    start_time: time | None = None
    end_time: time | None = None
    class_id: int
    grade_level: int | None = None
    section: str | None = None
    subject_id: int
    subject_name: str | None = None


class TeacherTimetableResponse(BaseModel):
    """Full weekly timetable for a teacher."""

    model_config = ConfigDict(from_attributes=True)

    teacher_id: int
    academic_year_id: int
    schedule: list[TeacherTimetableSlot]


# ======================================================================
# Teacher Classes
# ======================================================================


class TeacherClassResponse(BaseModel):
    """A distinct class-subject pair a teacher is scheduled to teach."""

    model_config = ConfigDict(from_attributes=True)

    class_id: int
    grade_level: int | None = None
    section: str | None = None
    class_name: str | None = None
    subject_id: int | None = None
    subject_name: str | None = None
