"""
BaselineAssessment Schemas — API Contracts (Enterprise-Grade)

Strict validation:
  - grade_level: ge=-2, le=12 (NEP-compliant: -2=Nursery)
  - extra="forbid" on all input schemas
"""

from __future__ import annotations

import datetime as dt

from pydantic import BaseModel, ConfigDict, Field


class BaselineAssessmentCreate(BaseModel):
    """Payload for creating a baseline assessment."""

    model_config = ConfigDict(extra="forbid")

    academic_year_id: int = Field(...)
    name: str = Field(..., min_length=1, max_length=255)
    grade_level: int = Field(..., ge=-2, le=12)
    subject_id: int | None = Field(default=None)
    assessment_date: dt.date | None = Field(default=None)


class BaselineAssessmentUpdate(BaseModel):
    """Partial update for a baseline assessment."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=255)
    grade_level: int | None = Field(default=None, ge=-2, le=12)
    subject_id: int | None = Field(default=None)
    assessment_date: dt.date | None = Field(default=None)


class BaselineAssessmentResponse(BaseModel):
    """Full baseline assessment representation."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: int
    academic_year_id: int
    name: str
    grade_level: int
    subject_id: int | None
    assessment_date: dt.date | None
    created_at: dt.datetime | None