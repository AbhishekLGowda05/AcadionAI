"""
AssessmentPlanAssignment Schemas — API Contracts

Tracks which assessment plan preset has been applied for a school+year.
Presets are stored as Python constants (not DB) and produce ExamType rows
when applied. This table records the application for auditing.

Aligned with:
  - Model:  app.modules.academic.models.assessment_plan_assignments.AssessmentPlanAssignment
  - Table:  assessment_plan_assignments
"""

from __future__ import annotations

import datetime as dt
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.modules.academic.schemas.marks import _validate_json_dict


# ======================================================================
# Create
# ======================================================================

class AssessmentPlanAssignmentCreate(BaseModel):
    """Payload for recording that a preset was applied."""

    model_config = ConfigDict(extra="forbid")

    academic_year_id: int = Field(..., description="FK to academic_years.id")
    preset_code: str = Field(
        ..., min_length=1, max_length=100,
        description="Code identifying the preset, e.g. 'CBSE_CCE', 'CBSE_TWO_TERM'",
    )
    plan_name: str = Field(
        ..., min_length=1, max_length=255,
        description="Human-readable name, e.g. 'CBSE CCE (FA/SA) Pattern'",
    )
    aggregation_enabled: bool = Field(
        default=True,
        description="Whether cross-exam weighted aggregation is enabled",
    )
    snapshot_config: dict[str, Any] = Field(
        default_factory=dict,
        description="Snapshot of the preset config at time of application",
    )
    applied_by: UUID | None = Field(
        default=None,
        description="FK to profiles.user_id — who applied this preset",
    )
    is_active: bool = Field(default=True)

    @field_validator("snapshot_config")
    @classmethod
    def _validate_snapshot_config(cls, v: Any) -> dict[str, Any]:
        result = _validate_json_dict(v, "snapshot_config", allow_empty=True)
        assert result is not None  # noqa: S101
        return result


# ======================================================================
# Response
# ======================================================================

class AssessmentPlanAssignmentResponse(BaseModel):
    """Full representation of an applied assessment plan."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: int
    academic_year_id: int
    preset_code: str
    plan_name: str
    aggregation_enabled: bool
    snapshot_config: dict[str, Any]
    applied_by: UUID | None
    applied_at: dt.datetime | None
    is_active: bool
    created_at: dt.datetime | None
