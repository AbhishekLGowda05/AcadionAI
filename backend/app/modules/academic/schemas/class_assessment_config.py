"""
ClassAssessmentConfig Schemas — API Contracts (Enterprise-Grade)

Defines how each grade group within a school is assessed and what appears
on their report card. Supports the full range of assessment modes:
  - rubric_only (Nursery–UKG)  → RUBRIC
  - grades_only (Class 1–2)    → GRADES
  - marks_and_grades (Class 3–8) → HYBRID
  - marks only (Class 3–8)    → MARKS
  - grade_points (Class 9–10 CBSE) → GRADE_POINTS

Strict validation:
  - Literal enums for grading_mode and aggregation_strategy
  - Cross-field: grade_level_min ≤ grade_level_max
  - extra="forbid" on all input schemas
  - Domain guardrails for Indian education system

Aligned with:
  - Model:  app.modules.academic.models.class_assessment_config.ClassAssessmentConfig
  - Table:  class_assessment_config
"""

from __future__ import annotations

import datetime as dt
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.modules.academic.schemas.marks import _validate_json_dict

from app.modules.academic.schemas.subject_exam_components import AggregationStrategy


# ── Enum-compatible Literals (matching DB enums) ─────────────────────

GradingMode = Literal["MARKS", "GRADES", "HYBRID", "RUBRIC", "GRADE_POINTS"]


# ======================================================================
# Create
# ======================================================================

class ClassAssessmentConfigCreate(BaseModel):
    """Payload for creating a class assessment configuration."""

    model_config = ConfigDict(extra="forbid")

    academic_year_id: int = Field(..., description="FK to academic_years.id")
    class_id: int | None = Field(
        default=None,
        description="FK to classes.class_id. NULL = grade-range default",
    )
    exam_type_id: int | None = Field(
        default=None,
        description="FK to exam_types. NULL = applies to all exam types",
    )
    subject_id: int | None = Field(
        default=None,
        description="FK to subjects. NULL = applies to all subjects",
    )
    grade_level_min: int = Field(
        ..., ge=-2, le=12,
        description="Min grade level (-2=Nursery, -1=LKG, 0=UKG, 1-12=Class)",
    )
    grade_level_max: int = Field(
        ..., ge=-2, le=12,
        description="Max grade level (-2=Nursery, -1=LKG, 0=UKG, 1-12=Class)",
    )
    group_label: str = Field(
        default="",
        max_length=100,
        description="Human-readable name, e.g. 'Pre-Primary', 'Middle School'",
    )
    priority: int = Field(
        default=0, ge=0, le=100,
        description="Priority for config resolution (higher = more specific override)",
    )
    aggregation_strategy: AggregationStrategy = Field(
        default="SUM",
        description="How component marks are aggregated: SUM, WEIGHTED, BEST_OF, AVERAGE, FORMULA",
    )
    grading_mode: GradingMode = Field(
        default="MARKS",
        description="How this grade group is evaluated and displayed",
    )
    grading_scale_id: int | None = Field(
        default=None,
        description="FK to grading_scales.id — which scale to use for this group",
    )
    show_marks_to_parent: bool = Field(default=True)
    show_rank: bool = Field(default=False)
    show_grade_point: bool = Field(default=False)
    show_percentile: bool = Field(default=False)
    include_co_scholastic: bool = Field(default=True)
    allow_manual_override: bool = Field(default=False)
    independent_exams: bool = Field(
        default=False,
        description="TRUE = each exam stands alone (no cross-exam aggregation). "
                    "Common for Class 1-5 SA1/SA2",
    )
    formula_config: dict[str, Any] | None = Field(
        default=None,
        description="Custom formula configuration for FORMULA aggregation strategy",
    )
    is_active: bool = Field(default=True)

    @field_validator("formula_config")
    @classmethod
    def _validate_formula_config(cls, v: Any) -> dict[str, Any] | None:
        if v is None:
            return None
        return _validate_json_dict(v, "formula_config", allow_empty=False)

    @model_validator(mode="after")
    def _validate_config(self) -> "ClassAssessmentConfigCreate":
        # Grade range validation
        if self.grade_level_min > self.grade_level_max:
            msg = "grade_level_min must be ≤ grade_level_max"
            raise ValueError(msg)
        # Domain guardrail: RUBRIC mode only for pre-primary (-2 to 0)
        if self.grading_mode == "RUBRIC" and self.grade_level_min > 2:
            msg = "RUBRIC grading mode is intended for pre-primary/early primary (grade_level ≤ 2)"
            raise ValueError(msg)
        # Domain guardrail: GRADE_POINTS mode only for secondary+ (9-12)
        if self.grading_mode == "GRADE_POINTS" and self.grade_level_max < 9:
            msg = "GRADE_POINTS grading mode is intended for secondary+ (grade_level ≥ 9)"
            raise ValueError(msg)
        # formula_config required when FORMULA strategy is used
        if self.aggregation_strategy == "FORMULA" and not self.formula_config:
            msg = "formula_config is required when aggregation_strategy is FORMULA"
            raise ValueError(msg)
        return self


# ======================================================================
# Update
# ======================================================================

class ClassAssessmentConfigUpdate(BaseModel):
    """Partial update payload for a class assessment configuration."""

    model_config = ConfigDict(extra="forbid")

    class_id: int | None = Field(default=None)
    exam_type_id: int | None = Field(default=None)
    subject_id: int | None = Field(default=None)
    grade_level_min: int | None = Field(default=None, ge=-2, le=12)
    grade_level_max: int | None = Field(default=None, ge=-2, le=12)
    group_label: str | None = Field(default=None, max_length=100)
    priority: int | None = Field(default=None, ge=0, le=100)
    aggregation_strategy: AggregationStrategy | None = Field(default=None)
    grading_mode: GradingMode | None = Field(default=None)
    grading_scale_id: int | None = Field(default=None)
    show_marks_to_parent: bool | None = Field(default=None)
    show_rank: bool | None = Field(default=None)
    show_grade_point: bool | None = Field(default=None)
    show_percentile: bool | None = Field(default=None)
    include_co_scholastic: bool | None = Field(default=None)
    allow_manual_override: bool | None = Field(default=None)
    independent_exams: bool | None = Field(default=None)
    formula_config: dict[str, Any] | None = Field(default=None)
    is_active: bool | None = Field(default=None)

    @field_validator("formula_config")
    @classmethod
    def _validate_formula_config_u(cls, v: Any) -> dict[str, Any] | None:
        if v is None:
            return None
        return _validate_json_dict(v, "formula_config", allow_empty=False)

    @model_validator(mode="after")
    def _validate_update_grade_range(self) -> "ClassAssessmentConfigUpdate":
        if (
            self.grade_level_min is not None
            and self.grade_level_max is not None
            and self.grade_level_min > self.grade_level_max
        ):
            msg = "grade_level_min must be ≤ grade_level_max"
            raise ValueError(msg)
        return self


# ======================================================================
# Response
# ======================================================================

class ClassAssessmentConfigResponse(BaseModel):
    """Full representation of a class assessment configuration."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: int
    academic_year_id: int
    class_id: int | None
    exam_type_id: int | None
    subject_id: int | None
    grade_level_min: int
    grade_level_max: int
    group_label: str
    priority: int
    aggregation_strategy: str
    grading_mode: str
    grading_scale_id: int | None
    show_marks_to_parent: bool
    show_rank: bool
    show_grade_point: bool
    show_percentile: bool
    include_co_scholastic: bool
    allow_manual_override: bool
    independent_exams: bool
    formula_config: dict[str, Any] | None
    is_active: bool
    created_at: dt.datetime
    updated_at: dt.datetime


# ======================================================================
# Bulk Create (for onboarding — set up all grade groups at once)
# ======================================================================

class ClassAssessmentConfigBulkCreate(BaseModel):
    """Apply assessment configurations for multiple grade groups at once."""

    model_config = ConfigDict(extra="forbid")

    academic_year_id: int = Field(...)
    configs: list[ClassAssessmentConfigCreate] = Field(
        ..., min_length=1, max_length=20,
    )

    @model_validator(mode="after")
    def _validate_no_overlapping_ranges(self) -> "ClassAssessmentConfigBulkCreate":
        """Check for overlapping grade ranges in the same batch."""
        for i, c1 in enumerate(self.configs):
            for c2 in self.configs[i + 1:]:
                # Only check overlap if same scope (same exam_type, subject, class)
                if (
                    c1.exam_type_id == c2.exam_type_id
                    and c1.subject_id == c2.subject_id
                    and c1.class_id == c2.class_id
                ):
                    if (
                        c1.grade_level_min <= c2.grade_level_max
                        and c2.grade_level_min <= c1.grade_level_max
                    ):
                        msg = (
                            f"Overlapping grade ranges: "
                            f"[{c1.grade_level_min}-{c1.grade_level_max}] and "
                            f"[{c2.grade_level_min}-{c2.grade_level_max}]"
                        )
                        raise ValueError(msg)
        return self
