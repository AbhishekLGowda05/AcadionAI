"""
Mark Schemas — API Contracts (Enterprise-Grade)

Upgraded for the Academic Engine:
  - component_id support for component-based marks
  - Backward-compatible: component_id is optional (NULL = flat/total mark)
  - Strict decimal precision validation (max 8 digits, 2 decimal places)
  - Cross-field validation (marks_obtained ≤ max_marks)
  - Literal enums for entry_mode
  - extra="forbid" on all input schemas
  - New component-aware schemas are in engine.py (SubjectMarkEntry, etc.)
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal, InvalidOperation
from typing import Any, Literal
from uuid import UUID  # noqa: TCH003

from pydantic import BaseModel, ConfigDict, Field, RootModel, field_validator, model_validator

# ── Shared Constants ─────────────────────────────────────────────────

EntryMode = Literal["manual", "bulk_upload", "objective_exam"]

# Maximum values for academic marks (prevents overflow in DB numeric fields)
_MAX_MARKS_VALUE = Decimal("9999.99")
_MAX_GRADE_POINT = Decimal("10.00")


# ── Shared Validators ────────────────────────────────────────────────


def _validate_json_dict(
    v: Any,
    field_name: str,
    *,
    allow_empty: bool = True,
) -> dict[str, Any] | None:
    if v is None:
        return None
    if not isinstance(v, dict):
        msg = f"{field_name} must be a JSON object"
        raise ValueError(msg)
    if not allow_empty and len(v) == 0:
        msg = f"{field_name} cannot be empty"
        raise ValueError(msg)
    return v


def _validate_marks_decimal(v: Decimal | None, field_name: str) -> Decimal | None:
    """Validate decimal marks: precision-safe, no overflow, no NaN/Inf."""
    if v is None:
        return v
    try:
        d = Decimal(str(v))
    except (InvalidOperation, ValueError, TypeError) as exc:
        msg = f"{field_name} must be a valid decimal number"
        raise ValueError(msg) from exc
    if d.is_nan() or d.is_infinite():
        msg = f"{field_name} cannot be NaN or Infinity"
        raise ValueError(msg)
    if d > _MAX_MARKS_VALUE:
        msg = f"{field_name} cannot exceed {_MAX_MARKS_VALUE}"
        raise ValueError(msg)
    # Enforce max 2 decimal places
    if d != d.quantize(Decimal("0.01")):
        msg = f"{field_name} must have at most 2 decimal places"
        raise ValueError(msg)
    return d


# ======================================================================
# Create (low-level, single-row)
# ======================================================================

class MarkCreate(BaseModel):
    """Create a single mark entry.

    For component-based subjects, create one row per component.
    For simple subjects, leave component_id as None.

    For bulk component-based entry, prefer engine.BulkComponentMarksCreate.
    """

    model_config = ConfigDict(extra="forbid")

    student_id: int = Field(..., description="FK to students.student_id")
    exam_id: int = Field(..., description="FK to exams.id")
    subject_id: int = Field(..., description="FK to subjects.subject_id")
    component_id: int | None = Field(
        default=None,
        description="FK to subject_exam_components.id. "
                    "NULL = simple total mark (no component breakdown)",
    )
    marks_obtained: Decimal | None = Field(
        default=Decimal("0.00"), ge=0,
        description="Marks obtained. NULL if absent/not assessed",
    )
    max_marks: Decimal = Field(
        default=Decimal("100.00"), gt=0,
        description="Maximum possible marks",
    )
    grade_obtained: str | None = Field(
        default=None, max_length=20,
        description="Grade letter (can be set by grading engine)",
    )
    grade_point: Decimal | None = Field(
        default=None, ge=0, le=_MAX_GRADE_POINT,
        description="Grade point value (can be set by grading engine)",
    )
    remarks: str | None = Field(default=None, max_length=1000)
    is_absent: bool = Field(default=False)
    entry_mode: EntryMode = Field(default="manual")

    @field_validator("marks_obtained")
    @classmethod
    def _validate_marks_obtained(cls, v: Decimal | None) -> Decimal | None:
        return _validate_marks_decimal(v, "marks_obtained")

    @field_validator("max_marks")
    @classmethod
    def _validate_max_marks(cls, v: Decimal) -> Decimal:
        result = _validate_marks_decimal(v, "max_marks")
        assert result is not None  # noqa: S101 — gt=0 guarantees non-None
        return result

    @field_validator("grade_point")
    @classmethod
    def _validate_grade_point(cls, v: Decimal | None) -> Decimal | None:
        return _validate_marks_decimal(v, "grade_point")

    @model_validator(mode="after")
    def _check_marks_logic(self) -> "MarkCreate":
        if (
            self.marks_obtained is not None
            and self.marks_obtained > self.max_marks
        ):
            msg = "marks_obtained must be ≤ max_marks"
            raise ValueError(msg)
        # If absent, marks_obtained should be None or 0
        if self.is_absent and self.marks_obtained is not None and self.marks_obtained > 0:
            msg = "marks_obtained must be 0 or None when student is absent"
            raise ValueError(msg)
        return self


# ======================================================================
# Update
# ======================================================================

class MarkUpdate(BaseModel):
    """Partial update for a mark entry.

    grade_obtained and grade_point can be updated by the grading engine.
    """

    model_config = ConfigDict(extra="forbid")

    marks_obtained: Decimal | None = Field(default=None, ge=0)
    max_marks: Decimal | None = Field(default=None, gt=0)
    grade_obtained: str | None = Field(default=None, max_length=20)
    grade_point: Decimal | None = Field(default=None, ge=0, le=_MAX_GRADE_POINT)
    remarks: str | None = Field(default=None, max_length=1000)
    is_absent: bool | None = Field(default=None)

    @field_validator("marks_obtained")
    @classmethod
    def _validate_marks_obtained(cls, v: Decimal | None) -> Decimal | None:
        return _validate_marks_decimal(v, "marks_obtained")

    @field_validator("max_marks")
    @classmethod
    def _validate_max_marks(cls, v: Decimal | None) -> Decimal | None:
        return _validate_marks_decimal(v, "max_marks")

    @field_validator("grade_point")
    @classmethod
    def _validate_grade_point(cls, v: Decimal | None) -> Decimal | None:
        return _validate_marks_decimal(v, "grade_point")

    @model_validator(mode="after")
    def _validate_partial_marks(self) -> "MarkUpdate":
        if (
            self.marks_obtained is not None
            and self.max_marks is not None
            and self.marks_obtained > self.max_marks
        ):
            msg = "marks_obtained must be ≤ max_marks"
            raise ValueError(msg)
        return self


# ======================================================================
# Response (low-level, single-row — includes component_id)
# ======================================================================

class MarkResponse(BaseModel):
    """Single mark row response. Includes component_id for component-aware queries.

    For structured marksheet output, use engine.StudentMarksheetResponse instead.
    """

    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: int
    student_id: int
    exam_id: int
    subject_id: int
    component_id: int | None
    marks_obtained: Decimal | None
    max_marks: Decimal
    grade_obtained: str | None
    grade_point: Decimal | None
    remarks: str | None
    is_absent: bool | None
    entry_mode: str | None
    created_at: dt.datetime | None
    updated_at: dt.datetime | None

    @field_validator("marks_obtained")
    @classmethod
    def _validate_resp_marks_obtained(cls, v: Decimal | None) -> Decimal | None:
        return _validate_marks_decimal(v, "marks_obtained")

    @field_validator("max_marks")
    @classmethod
    def _validate_resp_max_marks(cls, v: Decimal) -> Decimal:
        result = _validate_marks_decimal(v, "max_marks")
        assert result is not None  # noqa: S101
        return result

    @field_validator("grade_point")
    @classmethod
    def _validate_resp_grade_point(cls, v: Decimal | None) -> Decimal | None:
        return _validate_marks_decimal(v, "grade_point")


# ======================================================================
# Bulk Entry (flat, backward-compatible)
# ======================================================================

class MarkBulkEntry(BaseModel):
    """Single entry in a flat bulk marks upload (backward-compatible).

    For component-based bulk entry, use engine.BulkComponentMarksCreate.
    """

    model_config = ConfigDict(extra="forbid")

    student_id: int
    exam_id: int
    subject_id: int
    component_id: int | None = Field(default=None)
    marks_obtained: Decimal | None = Field(default=Decimal("0.00"), ge=0)
    max_marks: Decimal = Field(default=Decimal("100.00"), gt=0)
    is_absent: bool = Field(default=False)
    entry_mode: EntryMode = Field(default="bulk_upload")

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

    @model_validator(mode="after")
    def _check_marks_logic(self) -> "MarkBulkEntry":
        if (
            self.marks_obtained is not None
            and self.marks_obtained > self.max_marks
        ):
            msg = "marks_obtained must be ≤ max_marks"
            raise ValueError(msg)
        if self.is_absent and self.marks_obtained is not None and self.marks_obtained > 0:
            msg = "marks_obtained must be 0 or None when student is absent"
            raise ValueError(msg)
        return self


class MarkBulkEntryList(RootModel[list[MarkBulkEntry]]):
    """Bulk marks body: JSON array with duplicate protection on upsert keys."""

    @model_validator(mode="after")
    def _check_length_and_duplicate_keys(self) -> "MarkBulkEntryList":
        if len(self.root) < 1:
            msg = "At least 1 mark entry is required"
            raise ValueError(msg)
        if len(self.root) > 500:
            msg = "At most 500 mark entries allowed per request"
            raise ValueError(msg)
        seen: set[tuple[int, int, int, int | None]] = set()
        for e in self.root:
            key = (e.exam_id, e.student_id, e.subject_id, e.component_id)
            if key in seen:
                msg = (
                    "Duplicate mark entries for the same "
                    f"exam_id={e.exam_id}, student_id={e.student_id}, "
                    f"subject_id={e.subject_id}, component_id={e.component_id}"
                )
                raise ValueError(msg)
            seen.add(key)
        return self


# ======================================================================
# Subject Statistics
# ======================================================================

class SubjectStatisticsResponse(BaseModel):
    """Subject-level statistics for an exam."""

    model_config = ConfigDict(from_attributes=True)

    total_students: int = Field(..., ge=0)
    average: float = Field(..., ge=0)
    min_marks: float = Field(..., ge=0)
    max_marks: float = Field(..., ge=0)
    absent_count: int = Field(..., ge=0)
    exam_id: int
    subject_id: int
    present_count: int = Field(..., ge=0)
    pass_percentage: float = Field(..., ge=0, le=100)
    pass_count: int = Field(..., ge=0)
    fail_count: int = Field(..., ge=0)


# ======================================================================
# Marks KPI / Analytics
# ======================================================================

class MarksKPIResponse(BaseModel):
    """School-wide marks KPIs."""

    model_config = ConfigDict(from_attributes=True)

    school_avg: float | None = None
    pass_rate: float | None = Field(default=None, ge=0, le=100)
    best_subject_name: str | None = None
    best_subject_avg: float | None = None
    worst_subject_name: str | None = None
    worst_subject_avg: float | None = None
    at_risk_count: int = Field(default=0, ge=0)


class ClassPerformanceBarItem(BaseModel):
    """Single bar in class performance chart."""

    model_config = ConfigDict(from_attributes=True)

    subject_id: int
    subject_name: str
    average_marks: float = Field(..., ge=0)
    max_marks: float = Field(..., gt=0)


class ClassPerformanceBarResponse(BaseModel):
    """Performance per subject for a class + exam."""

    model_config = ConfigDict(from_attributes=True)

    class_id: int
    exam_id: int
    items: list[ClassPerformanceBarItem]


class StudentProgressionItem(BaseModel):
    """Single data point in a student's progress over time."""

    model_config = ConfigDict(from_attributes=True)

    exam_id: int
    exam_name: str
    exam_date: dt.date
    marks_obtained: float = Field(..., ge=0)
    max_marks: float = Field(..., gt=0)


class StudentProgressionResponse(BaseModel):
    """Student progression over multiple exams for a subject."""

    model_config = ConfigDict(from_attributes=True)

    student_id: int
    subject_id: int
    items: list[StudentProgressionItem]


class SubjectTrendItem(BaseModel):
    """Single data point in a subject trend chart."""

    model_config = ConfigDict(from_attributes=True)

    exam_id: int
    exam_name: str
    exam_date: dt.date
    class_average: float = Field(..., ge=0)


class SubjectTrendResponse(BaseModel):
    """Class average over time for a subject."""

    model_config = ConfigDict(from_attributes=True)

    class_id: int
    subject_id: int
    items: list[SubjectTrendItem]


class StudentExamMarksResponse(BaseModel):
    """All marks for a student in a specific exam (flat rows)."""

    model_config = ConfigDict(from_attributes=True)

    student_id: int
    exam_id: int
    marks: list[MarkResponse]