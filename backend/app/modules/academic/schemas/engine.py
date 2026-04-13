"""
Academic Engine Schemas — Computed Response Contracts (Enterprise-Grade)

These schemas are NOT storage models. They represent computed, aggregated
data structures returned by the Academic Engine services:

  1. Component-based marks responses (marksheets)
  2. Report card computed responses (single exam + annual)
  3. Assessment preset read/apply schemas
  4. Teacher subject access authorization
  5. Pre-primary skill-based report card

Strict validation:
  - Decimal precision enforcement on all numeric fields
  - Literal enums for entry_mode, component_type, grading_mode
  - Cross-field validation (marks_obtained ≤ max_marks)
  - Bounded fields: percentage ≤ 100, rank ≥ 1, etc.
  - extra="forbid" on all INPUT schemas
  - from_attributes=True on all OUTPUT schemas

These schemas are consumed by the API layer and rendered by the frontend.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator, model_validator

from app.modules.academic.schemas.exam_types import AssessmentCategory
from app.modules.academic.schemas.marks import _validate_marks_decimal


# ── Shared Type Aliases ──────────────────────────────────────────────

EntryMode = Literal["manual", "bulk_upload", "objective_exam"]


# ======================================================================
# 1. COMPONENT-BASED MARKS ENTRY (Input Layer)
# ======================================================================


class ComponentMarkEntry(BaseModel):
    """Single component mark for input — used in marks entry by teachers."""

    model_config = ConfigDict(extra="forbid")

    component_id: int = Field(..., description="FK to subject_exam_components.id")
    marks_obtained: Decimal | None = Field(
        default=None, ge=0,
        description="Marks obtained for this component. NULL if absent/not assessed",
    )
    max_marks: Decimal = Field(
        ..., gt=0, le=Decimal("9999.99"),
        description="Maximum marks for this component",
    )

    @field_validator("marks_obtained")
    @classmethod
    def _validate_marks(cls, v: Decimal | None) -> Decimal | None:
        return _validate_marks_decimal(v, "marks_obtained")

    @field_validator("max_marks")
    @classmethod
    def _validate_max(cls, v: Decimal) -> Decimal:
        result = _validate_marks_decimal(v, "max_marks")
        assert result is not None  # noqa: S101
        return result

    @model_validator(mode="after")
    def _check_marks_range(self) -> "ComponentMarkEntry":
        if (
            self.marks_obtained is not None
            and self.marks_obtained > self.max_marks
        ):
            msg = "marks_obtained must be ≤ max_marks"
            raise ValueError(msg)
        return self


class SubjectMarkEntry(BaseModel):
    """Subject-level marks entry — contains component-level breakdown.

    This is the PRIMARY input format for marks entry by teachers.
    Replaces the flat MarkCreate for component-based subjects.
    """

    model_config = ConfigDict(extra="forbid")

    student_id: int = Field(...)
    subject_id: int = Field(...)
    is_absent: bool = Field(default=False)
    remarks: str | None = Field(default=None, max_length=1000)
    components: list[ComponentMarkEntry] = Field(
        ..., min_length=1, max_length=20,
        description="Component-level marks (Theory, Practical, etc.)",
    )

    @model_validator(mode="after")
    def _validate_components(self) -> "SubjectMarkEntry":
        seen: set[int] = set()
        for comp in self.components:
            if comp.component_id in seen:
                msg = f"Duplicate component_id={comp.component_id} in components list"
                raise ValueError(msg)
            seen.add(comp.component_id)
            if self.is_absent and comp.marks_obtained is not None and comp.marks_obtained > 0:
                msg = "Component marks must be 0 or None when student is absent"
                raise ValueError(msg)
        return self


class BulkComponentMarksCreate(BaseModel):
    """Bulk marks entry for an exam — multiple students × multiple subjects.

    Used by teachers entering marks for an entire class in one exam.
    """

    model_config = ConfigDict(extra="forbid")

    exam_id: int = Field(...)
    class_id: int = Field(..., description="For authorization verification")
    entries: list[SubjectMarkEntry] = Field(
        ..., min_length=1, max_length=2000,
        description="Marks entries for multiple student×subject combos",
    )
    entry_mode: EntryMode = Field(default="manual")

    @model_validator(mode="after")
    def _no_duplicate_student_subject(self) -> "BulkComponentMarksCreate":
        seen: set[tuple[int, int]] = set()
        for ent in self.entries:
            key = (ent.student_id, ent.subject_id)
            if key in seen:
                msg = (
                    "Duplicate entries for the same "
                    f"student_id={ent.student_id}, subject_id={ent.subject_id}"
                )
                raise ValueError(msg)
            seen.add(key)
        return self


# ======================================================================
# 2. COMPONENT-BASED MARKS RESPONSE (Output Layer)
# ======================================================================


class ComponentMarkResponse(BaseModel):
    """Single component mark in a response — for marksheet rendering."""

    model_config = ConfigDict(from_attributes=True)

    component_id: int | None = None
    component_name: str
    component_type: str | None = None
    marks_obtained: Decimal | None
    max_marks: Decimal

    @field_validator("marks_obtained")
    @classmethod
    def _validate_marks_obtained(cls, v: Decimal | None) -> Decimal | None:
        return _validate_marks_decimal(v, "marks_obtained")

    @field_validator("max_marks")
    @classmethod
    def _validate_max_marks(cls, v: Decimal) -> Decimal:
        result = _validate_marks_decimal(v, "max_marks")
        assert result is not None  # noqa: S101
        return result


class SubjectMarkResponse(BaseModel):
    """Subject-level mark response with component breakdown.

    Replaces the flat MarkResponse for structured reporting.
    """

    model_config = ConfigDict(from_attributes=True)

    subject_id: int
    subject_name: str
    components: list[ComponentMarkResponse] = Field(default_factory=list)
    total_obtained: Decimal | None = None
    total_max: Decimal | None = None
    percentage: Decimal | None = Field(default=None, ge=0, le=100)
    grade: str | None = None
    grade_point: Decimal | None = Field(
        default=None, ge=0, le=Decimal("10.00"),
    )
    is_absent: bool = False
    remarks: str | None = None

    @field_validator("total_obtained", "total_max", "percentage", "grade_point")
    @classmethod
    def _validate_subject_decimals(
        cls, v: Decimal | None, info: ValidationInfo,
    ) -> Decimal | None:
        return _validate_marks_decimal(v, info.field_name or "decimal")


class StudentMarksheetResponse(BaseModel):
    """Complete marksheet for a student in an exam — structured by subject + component.

    This is the PRIMARY output format for marks data. Used by:
      - Teacher marks review
      - Parent marks view
      - Report card generation service
    """

    model_config = ConfigDict(from_attributes=True)

    student_id: int
    student_name: str | None = None
    exam_id: int
    exam_name: str | None = None
    class_id: int | None = None
    class_name: str | None = None
    subjects: list[SubjectMarkResponse] = Field(default_factory=list)
    grand_total_obtained: Decimal | None = None
    grand_total_max: Decimal | None = None
    overall_percentage: Decimal | None = Field(default=None, ge=0, le=100)
    overall_grade: str | None = None

    @field_validator("grand_total_obtained", "grand_total_max", "overall_percentage")
    @classmethod
    def _validate_sheet_decimals(
        cls, v: Decimal | None, info: ValidationInfo,
    ) -> Decimal | None:
        return _validate_marks_decimal(v, info.field_name or "decimal")


class ClassMarksheetResponse(BaseModel):
    """All students' marksheets for a class in an exam."""

    model_config = ConfigDict(from_attributes=True)

    exam_id: int
    class_id: int
    class_name: str | None = None
    exam_name: str | None = None
    students: list[StudentMarksheetResponse] = Field(default_factory=list)


# ======================================================================
# 3. REPORT CARD RESPONSE SCHEMAS (Computed, NOT Stored)
# ======================================================================


class CoScholasticEntry(BaseModel):
    """A single co-scholastic area grade for report card rendering."""

    model_config = ConfigDict(from_attributes=True)

    area_id: int
    area_name: str
    area_type: str | None = None
    grade_obtained: str | None = None
    remarks: str | None = None


class AttendanceSummary(BaseModel):
    """Attendance data block for report card."""

    model_config = ConfigDict(from_attributes=True)

    days_present: int | None = Field(default=None, ge=0)
    days_absent: int | None = Field(default=None, ge=0)
    total_working_days: int | None = Field(default=None, ge=0)
    attendance_percentage: Decimal | None = Field(
        default=None, ge=0, le=100,
    )

    @field_validator("attendance_percentage")
    @classmethod
    def _validate_attendance_pct(cls, v: Decimal | None) -> Decimal | None:
        return _validate_marks_decimal(v, "attendance_percentage")

    @model_validator(mode="after")
    def _validate_attendance(self) -> "AttendanceSummary":
        tw = self.total_working_days
        dp = self.days_present
        da = self.days_absent
        if tw is not None:
            if dp is not None and dp > tw:
                msg = "days_present must be ≤ total_working_days"
                raise ValueError(msg)
            if da is not None and da > tw:
                msg = "days_absent must be ≤ total_working_days"
                raise ValueError(msg)
            if dp is not None and da is not None and (dp + da) > tw:
                msg = "days_present + days_absent must be ≤ total_working_days"
                raise ValueError(msg)
        return self


class ReportCardRemarks(BaseModel):
    """Remarks section of a report card."""

    model_config = ConfigDict(from_attributes=True)

    class_teacher_remarks: str | None = Field(default=None, max_length=2000)
    principal_remarks: str | None = Field(default=None, max_length=2000)
    promotion_status: str | None = Field(default=None, max_length=50)
    result: str | None = Field(default=None, max_length=50)


class ReportCardResponse(BaseModel):
    """Complete computed report card data for a single student + single exam.

    This is the PRIMARY output for report card rendering. It is COMPUTED
    by the ReportCardRendererService, not read from a database table.

    The frontend injects this data into the school's HTML template.

    DO NOT confuse with StudentReportCardResponse (which is the storage schema).
    """

    model_config = ConfigDict(from_attributes=True)

    # ── Student Info ────────────────────
    student_id: int
    student_name: str
    admission_number: str | None = None
    roll_number: str | None = None
    date_of_birth: dt.date | None = None
    parent_name: str | None = None

    # ── Class / Exam Info ───────────────
    class_id: int
    class_name: str
    section: str | None = None
    grade_level: int | None = Field(default=None, ge=-2, le=12)
    exam_id: int
    exam_name: str
    academic_year: str | None = None

    # ── Assessment Mode Info ────────────
    grading_mode: str | None = None
    show_marks_to_parent: bool = True

    # ── Scholastic (Marks) ──────────────
    subjects: list[SubjectMarkResponse] = Field(default_factory=list)
    total_marks_obtained: Decimal | None = Field(default=None, ge=0)
    total_max_marks: Decimal | None = Field(default=None, gt=0)
    percentage: Decimal | None = Field(default=None, ge=0, le=100)
    overall_grade: str | None = None
    grade_point: Decimal | None = Field(
        default=None, ge=0, le=Decimal("10.00"),
    )

    # ── Co-Scholastic ───────────────────
    co_scholastic: list[CoScholasticEntry] = Field(default_factory=list)

    # ── Attendance ──────────────────────
    attendance: AttendanceSummary | None = None

    # ── Ranks ───────────────────────────
    rank_in_class: int | None = Field(default=None, ge=1)
    rank_in_section: int | None = Field(default=None, ge=1)

    # ── Remarks ─────────────────────────
    remarks: ReportCardRemarks | None = None

    # ── Meta ────────────────────────────
    generated_at: dt.datetime | None = None
    is_published: bool = False
    response_version: str = Field(default="1.0", min_length=1, max_length=32)
    result_status: str = Field(
        default="complete",
        description="complete or incomplete (missing marks/config)",
    )
    template_id: int | None = None
    template_resolved: bool = Field(
        default=False,
        description="Whether a report HTML template was resolved for this school/year",
    )

    @field_validator(
        "total_marks_obtained", "total_max_marks", "percentage", "grade_point",
    )
    @classmethod
    def _validate_rc_decimals(
        cls, v: Decimal | None, info: ValidationInfo,
    ) -> Decimal | None:
        return _validate_marks_decimal(v, info.field_name or "decimal")

    @model_validator(mode="after")
    def _validate_totals(self) -> "ReportCardResponse":
        if (
            self.total_marks_obtained is not None
            and self.total_max_marks is not None
            and self.total_marks_obtained > self.total_max_marks
        ):
            msg = "total_marks_obtained must be ≤ total_max_marks"
            raise ValueError(msg)
        return self


class AnnualReportResponse(BaseModel):
    """Computed annual report card with weighted aggregation across all exams.

    Combines marks from FA1+FA2+SA1+FA3+FA4+SA2 (or equivalent) using
    the weightages defined in ExamType.weightage.
    """

    model_config = ConfigDict(from_attributes=True)

    # ── Student Info ────────────────────
    student_id: int
    student_name: str
    admission_number: str | None = None
    class_id: int
    class_name: str
    academic_year: str | None = None

    # ── Per-Exam Breakdown ──────────────
    exam_results: list[StudentMarksheetResponse] = Field(
        default_factory=list,
        description="Individual exam results used in aggregation",
    )

    # ── Aggregated Annual Results ───────
    subjects: list[SubjectMarkResponse] = Field(
        default_factory=list,
        description="Weighted annual totals per subject",
    )
    weighted_total: Decimal | None = Field(default=None, ge=0)
    total_max: Decimal | None = Field(default=None, gt=0)
    percentage: Decimal | None = Field(default=None, ge=0, le=100)
    overall_grade: str | None = None
    grade_point: Decimal | None = Field(
        default=None, ge=0, le=Decimal("10.00"),
    )

    # ── Co-Scholastic (latest/combined) ─
    co_scholastic: list[CoScholasticEntry] = Field(default_factory=list)

    # ── Attendance (full year) ──────────
    attendance: AttendanceSummary | None = None

    # ── Remarks ─────────────────────────
    remarks: ReportCardRemarks | None = None

    # ── Ranking ─────────────────────────
    rank_in_class: int | None = Field(default=None, ge=1)

    @field_validator(
        "weighted_total", "total_max", "percentage", "grade_point",
    )
    @classmethod
    def _validate_annual_decimals(
        cls, v: Decimal | None, info: ValidationInfo,
    ) -> Decimal | None:
        return _validate_marks_decimal(v, info.field_name or "decimal")

    @model_validator(mode="after")
    def _validate_annual_totals(self) -> "AnnualReportResponse":
        if (
            self.weighted_total is not None
            and self.total_max is not None
            and self.weighted_total > self.total_max
        ):
            msg = "weighted_total must be ≤ total_max"
            raise ValueError(msg)
        return self


# ======================================================================
# 4. ASSESSMENT PRESET SCHEMAS (Engine Config)
# ======================================================================


class ExamTypePresetItem(BaseModel):
    """A single exam type within a preset definition."""

    model_config = ConfigDict(from_attributes=True)

    type_name: str = Field(..., min_length=1, max_length=255)
    code: str = Field(..., min_length=1, max_length=50)
    term_number: int | None = Field(default=None, ge=1, le=2)
    sequence_order: int = Field(..., ge=1, le=20)
    assessment_category: AssessmentCategory = Field(
        ...,
        description="formative, summative, unit_test, practical, other",
    )
    weightage: Decimal | None = Field(default=None, ge=0, le=100)
    description: str | None = Field(default=None, max_length=2000)

    @field_validator("weightage")
    @classmethod
    def _validate_weightage(cls, v: Decimal | None) -> Decimal | None:
        return _validate_marks_decimal(v, "weightage")


class AssessmentPresetResponse(BaseModel):
    """Available assessment plan preset — returned by GET /assessment-plan-presets."""

    model_config = ConfigDict(from_attributes=True)

    code: str = Field(..., description="Unique preset identifier, e.g. 'CBSE_CCE'")
    name: str = Field(..., description="Human-readable name")
    description: str = Field(..., description="What this preset contains")
    exam_types: list[ExamTypePresetItem] = Field(
        default_factory=list,
        description="The exam types this preset would create",
    )
    suitable_for: str | None = Field(
        default=None,
        description="e.g. 'Classes 1-10', 'Classes 11-12'",
    )


class ApplyPresetRequest(BaseModel):
    """Request to apply an assessment plan preset for a school+year."""

    model_config = ConfigDict(extra="forbid")

    preset_code: str = Field(
        ..., min_length=1, max_length=100,
        description="Code of the preset to apply",
    )
    academic_year_id: int = Field(...)


class ApplyPresetResponse(BaseModel):
    """Result of applying an assessment plan preset."""

    model_config = ConfigDict(from_attributes=True)

    preset_code: str
    plan_name: str
    exam_types_created: int = Field(..., ge=0)
    message: str


# ======================================================================
# 5. TEACHER SUBJECT ACCESS (Authorization)
# ======================================================================


class TeacherSubjectAccessResponse(BaseModel):
    """Represents a teacher's authorized subject+class combination.

    Derived from class_subjects mapping. Used for marks entry authorization.
    """

    model_config = ConfigDict(from_attributes=True)

    class_id: int
    class_name: str | None = None
    grade_level: int | None = Field(default=None, ge=-2, le=12)
    section: str | None = None
    subject_id: int
    subject_name: str | None = None
    is_primary_teacher: bool = True


class TeacherMarksEntryScope(BaseModel):
    """Complete scope of what a teacher can enter marks for in an exam."""

    model_config = ConfigDict(from_attributes=True)

    teacher_id: int | None = None
    exam_id: int
    exam_name: str | None = None
    authorized_subjects: list[TeacherSubjectAccessResponse] = Field(
        default_factory=list,
    )


# ======================================================================
# 6. PRE-PRIMARY REPORT CARD (Skill-Based)
# ======================================================================


class SkillAssessmentItem(BaseModel):
    """Single skill assessment for report card rendering."""

    model_config = ConfigDict(from_attributes=True)

    skill_name: str = Field(..., min_length=1, max_length=255)
    rating: str = Field(..., min_length=1, max_length=50)
    teacher_remarks: str | None = Field(default=None, max_length=2000)


class SkillDomainReportEntry(BaseModel):
    """A skill domain with its entries for report card rendering."""

    model_config = ConfigDict(from_attributes=True)

    domain_name: str = Field(..., min_length=1, max_length=150)
    skills: list[SkillAssessmentItem] = Field(default_factory=list)


class PrePrimaryReportCardResponse(BaseModel):
    """Computed report card for pre-primary students (Nursery, LKG, UKG).

    No marks, no grades, no percentages — only skill checklists with ratings.
    """

    model_config = ConfigDict(from_attributes=True)

    student_id: int
    student_name: str
    class_name: str
    exam_name: str | None = None
    academic_year: str | None = None

    skill_domains: list[SkillDomainReportEntry] = Field(default_factory=list)

    attendance: AttendanceSummary | None = None
    teacher_overall_remarks: str | None = Field(default=None, max_length=2000)
    parent_remarks: str | None = Field(default=None, max_length=2000)
    generated_at: dt.datetime | None = None
