from __future__ import annotations

import datetime as dt
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.modules.puc.schemas.constants import quantize_marks_decimal


# ---------------------------------------------------------------------------
# PucEligibilitySnapshot
# ---------------------------------------------------------------------------

class EligibilitySnapshotCreate(BaseModel):
    student_id: int
    academic_year_id: int
    subject_id: int
    snapshot_date: dt.date
    total_theory_sessions: int = Field(default=0, ge=0)
    attended_theory_sessions: int = Field(default=0, ge=0)
    theory_attendance_pct: Decimal = Field(default=Decimal("0"), ge=0, le=100)
    total_practical_sessions: int | None = Field(default=None, ge=0)
    attended_practical_sessions: int | None = Field(default=None, ge=0)
    practical_attendance_pct: Decimal | None = Field(default=None, ge=0, le=100)
    ia_marks_frozen: Decimal | None = None
    # Phase 1: use computed_eligible; is_eligible is a generated column
    computed_eligible: bool
    ineligibility_reason: str | None = None

    @field_validator("ia_marks_frozen")
    @classmethod
    def _quantize_marks(cls, v: Decimal | None) -> Decimal | None:
        return quantize_marks_decimal(v)

    @model_validator(mode="after")
    def validate_sessions(self) -> "EligibilitySnapshotCreate":
        if self.attended_theory_sessions > self.total_theory_sessions:
            raise ValueError(
                "attended_theory_sessions cannot exceed total_theory_sessions"
            )
        if (
            self.attended_practical_sessions is not None
            and self.total_practical_sessions is not None
            and self.attended_practical_sessions > self.total_practical_sessions
        ):
            raise ValueError(
                "attended_practical_sessions cannot exceed total_practical_sessions"
            )
        return self


class EligibilitySnapshotResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: int
    student_id: int
    academic_year_id: int
    subject_id: int
    snapshot_date: dt.date
    total_theory_sessions: int
    attended_theory_sessions: int
    theory_attendance_pct: Decimal
    total_practical_sessions: int | None
    attended_practical_sessions: int | None
    practical_attendance_pct: Decimal | None
    ia_marks_frozen: Decimal | None
    # Generated column (backward compat): COALESCE(overridden_eligible, computed_eligible)
    is_eligible: bool
    ineligibility_reason: str | None
    # Phase 1: override fields
    computed_eligible: bool
    overridden_eligible: bool | None
    override_reason: str | None
    override_by: UUID | None
    created_at: dt.datetime


# ---------------------------------------------------------------------------
# Computed / aggregate report schemas (not ORM-backed)
# ---------------------------------------------------------------------------

class SubjectAttendanceSummary(BaseModel):
    subject_id: int
    total_theory_sessions: int
    attended_theory_sessions: int
    theory_attendance_pct: Decimal
    total_practical_sessions: int | None
    attended_practical_sessions: int | None
    practical_attendance_pct: Decimal | None
    is_eligible: bool


class StudentIaMarksSummary(BaseModel):
    subject_id: int
    component_key: str
    display_name: str
    marks_obtained: Decimal | None
    max_marks: Decimal
    is_locked: bool


class StudentEligibilityReport(BaseModel):
    student_id: int
    academic_year_id: int
    subject_summaries: list[SubjectAttendanceSummary]
    ia_summaries: list[StudentIaMarksSummary]
    overall_eligible: bool


# ---------------------------------------------------------------------------
# Report card schemas (Step 23)
# ---------------------------------------------------------------------------

class PassDetails(BaseModel):
    """Granular pass/fail breakdown per subject."""

    has_exam_attempt: bool
    theory_pass: bool | None = None     # None when theory_marks is absent
    practical_pass: bool | None = None  # None when board practical_marks is absent
    overall_percentage_pass: bool
    fail_reasons: list[str] = Field(default_factory=list)


class SubjectResult(BaseModel):
    """Complete result for one subject in a report card."""

    subject_id: int
    subject_name: str | None = None

    # Board exam marks
    has_exam_attempt: bool
    theory_marks: Decimal | None = None
    theory_max: Decimal | None = None
    board_practical_marks: Decimal | None = None
    board_practical_max: Decimal | None = None

    # Internal Assessment
    ia_marks: Decimal = Field(default=Decimal("0"))
    ia_max: Decimal = Field(default=Decimal("0"))

    # Computed totals
    total_marks: Decimal
    total_max: Decimal
    percentage: Decimal

    # Result
    is_pass: bool
    is_eligible: bool
    eligibility_reason: str | None = None
    pass_details: PassDetails


class StudentReportCard(BaseModel):
    """Full academic report card for a student across all subjects."""

    student_id: int
    academic_year_id: int
    puc_year: int
    subjects: list[SubjectResult]
    aggregate_total: Decimal
    aggregate_max: Decimal
    aggregate_percentage: Decimal
    overall_pass: bool
    overall_eligible: bool
    subjects_passed: int
    subjects_failed: int
    generated_at: dt.datetime


class AggregateStats(BaseModel):
    """Cohort-level pass/fail statistics."""

    academic_year_id: int
    puc_year: int
    total_students: int
    pass_count: int
    fail_count: int
    ineligible_count: int
    highest_percentage: Decimal | None = None
    lowest_percentage: Decimal | None = None
    average_percentage: Decimal | None = None


__all__ = [
    "EligibilitySnapshotCreate",
    "EligibilitySnapshotResponse",
    "SubjectAttendanceSummary",
    "StudentIaMarksSummary",
    "StudentEligibilityReport",
    "PassDetails",
    "SubjectResult",
    "StudentReportCard",
    "AggregateStats",
]
