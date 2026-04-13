"""
ReportCardTemplate Schemas — API Contracts (Enterprise-Grade)

Engine-driven templates supporting:
  - Component visibility rules
  - Grading display types (marks, grades, both)
  - Grade-level scoping (grade_level_min/max)
  - Exam-type scoping (exam_type_id)
  - Template schema for structured rendering
  - Attendance/remarks/co-scholastic toggle flags

Aligned with DB columns added in Phase 1 migration:
  - exam_type_id, grade_level_min, grade_level_max
  - template_schema, component_visibility_rules
  - grading_display_type ('marks', 'grades', 'both')
  - include_attendance, include_remarks, include_co_scholastic
"""

from __future__ import annotations

import datetime as dt
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.modules.academic.schemas.marks import _validate_json_dict


# ── Grading Display Type (matching DB CHECK constraint) ──────────────

GradingDisplayType = Literal["marks", "grades", "both"]


# ======================================================================
# Create
# ======================================================================

class ReportCardTemplateCreate(BaseModel):
    """Payload for creating a report card template."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1, max_length=255)
    academic_year_id: int | None = Field(default=None)
    exam_type_id: int | None = Field(
        default=None,
        description="FK to exam_types. NULL = applies to all exam types",
    )
    grade_level_min: int | None = Field(
        default=None, ge=-2, le=12,
        description="Min grade level this template applies to (-2=Nursery to 12)",
    )
    grade_level_max: int | None = Field(
        default=None, ge=-2, le=12,
        description="Max grade level this template applies to (-2=Nursery to 12)",
    )
    layout_config: dict[str, Any] | None = Field(
        default_factory=dict,
        description="General layout configuration (margins, orientation, etc.)",
    )
    template_schema: dict[str, Any] | None = Field(
        default=None,
        description="Structured template schema defining sections, "
                    "ordering, and field mappings for engine output",
    )
    component_visibility_rules: dict[str, Any] | None = Field(
        default=None,
        description="Rules controlling which components are visible "
                    "(e.g. hide Theory/Practical split for parents)",
    )
    grading_display_type: GradingDisplayType | None = Field(
        default=None,
        description="How grades are displayed: marks, grades, or both",
    )
    background_image_url: str | None = Field(default=None, max_length=500)
    header_content: dict[str, Any] | None = Field(default=None)
    footer_content: dict[str, Any] | None = Field(default=None)
    include_attendance: bool = Field(default=True)
    include_remarks: bool = Field(default=True)
    include_co_scholastic: bool = Field(default=True)
    is_active: bool = Field(default=True)
    is_default: bool = Field(default=False)

    @field_validator("layout_config")
    @classmethod
    def _validate_layout_config(cls, v: Any) -> dict[str, Any] | None:
        if v is None:
            return None
        return _validate_json_dict(v, "layout_config", allow_empty=True)

    @field_validator("template_schema")
    @classmethod
    def _validate_template_schema(cls, v: Any) -> dict[str, Any] | None:
        if v is None:
            return None
        return _validate_json_dict(v, "template_schema", allow_empty=False)

    @field_validator("component_visibility_rules")
    @classmethod
    def _validate_visibility_rules(cls, v: Any) -> dict[str, Any] | None:
        if v is None:
            return None
        return _validate_json_dict(v, "component_visibility_rules", allow_empty=True)

    @field_validator("header_content", "footer_content")
    @classmethod
    def _validate_header_footer(cls, v: Any) -> dict[str, Any] | None:
        if v is None:
            return None
        return _validate_json_dict(v, "header_footer_content", allow_empty=True)

    @model_validator(mode="after")
    def _validate_grade_range(self) -> "ReportCardTemplateCreate":
        if (
            self.grade_level_min is not None
            and self.grade_level_max is not None
            and self.grade_level_min > self.grade_level_max
        ):
            msg = "grade_level_min must be ≤ grade_level_max"
            raise ValueError(msg)
        return self


# ======================================================================
# Update
# ======================================================================

class ReportCardTemplateUpdate(BaseModel):
    """Partial update for a report card template."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=255)
    academic_year_id: int | None = Field(default=None)
    exam_type_id: int | None = Field(default=None)
    grade_level_min: int | None = Field(default=None, ge=-2, le=12)
    grade_level_max: int | None = Field(default=None, ge=-2, le=12)
    layout_config: dict[str, Any] | None = Field(default=None)
    template_schema: dict[str, Any] | None = Field(default=None)
    component_visibility_rules: dict[str, Any] | None = Field(default=None)
    grading_display_type: GradingDisplayType | None = Field(default=None)
    background_image_url: str | None = Field(default=None, max_length=500)
    header_content: dict[str, Any] | None = Field(default=None)
    footer_content: dict[str, Any] | None = Field(default=None)
    include_attendance: bool | None = Field(default=None)
    include_remarks: bool | None = Field(default=None)
    include_co_scholastic: bool | None = Field(default=None)
    is_active: bool | None = Field(default=None)
    is_default: bool | None = Field(default=None)

    @field_validator("layout_config")
    @classmethod
    def _validate_layout_config_u(cls, v: Any) -> dict[str, Any] | None:
        if v is None:
            return None
        return _validate_json_dict(v, "layout_config", allow_empty=True)

    @field_validator("template_schema")
    @classmethod
    def _validate_template_schema_u(cls, v: Any) -> dict[str, Any] | None:
        if v is None:
            return None
        return _validate_json_dict(v, "template_schema", allow_empty=False)

    @field_validator("component_visibility_rules")
    @classmethod
    def _validate_visibility_rules_u(cls, v: Any) -> dict[str, Any] | None:
        if v is None:
            return None
        return _validate_json_dict(v, "component_visibility_rules", allow_empty=True)

    @field_validator("header_content", "footer_content")
    @classmethod
    def _validate_header_footer_u(cls, v: Any) -> dict[str, Any] | None:
        if v is None:
            return None
        return _validate_json_dict(v, "header_footer_content", allow_empty=True)

    @model_validator(mode="after")
    def _validate_grade_range(self) -> "ReportCardTemplateUpdate":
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

class ReportCardTemplateResponse(BaseModel):
    """Full report card template representation."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: int
    academic_year_id: int | None
    exam_type_id: int | None
    grade_level_min: int | None
    grade_level_max: int | None
    name: str
    layout_config: dict[str, Any] | None
    template_schema: dict[str, Any] | None
    component_visibility_rules: dict[str, Any] | None
    grading_display_type: str | None
    header_content: dict[str, Any] | None
    footer_content: dict[str, Any] | None
    background_image_url: str | None
    include_attendance: bool | None
    include_remarks: bool | None
    include_co_scholastic: bool | None
    is_active: bool | None
    is_default: bool | None
    created_at: dt.datetime | None