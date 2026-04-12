"""
CurriculumStructure Schemas — API Contracts

Schema inventory:
    - ``CurriculumStructureCreate``   — fields to create
    - ``CurriculumStructureUpdate``   — partially updatable fields
    - ``CurriculumStructureResponse`` — full read representation
"""

from __future__ import annotations

import datetime as dt
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class CurriculumStructureCreate(BaseModel):
    academic_year_id: int = Field(..., description="FK to academic_years.id")
    grade_level: int = Field(..., ge=-2, le=12, description="Grade level -2 (Nursery) to 12")
    subject_id: int = Field(..., description="FK to subjects.subject_id")
    curriculum_name: str = Field(..., max_length=255)
    board_affiliation: str | None = Field(default=None, max_length=255)
    structure_data: dict[str, Any] = Field(
        ..., description="Unit/chapter breakdown as JSON",
    )
    total_estimated_hours: int | None = Field(default=None, ge=0)
    is_active: bool = Field(default=True)
    created_by: UUID | None = Field(default=None)


class CurriculumStructureUpdate(BaseModel):
    curriculum_name: str | None = Field(default=None, max_length=255)
    board_affiliation: str | None = Field(default=None, max_length=255)
    structure_data: dict[str, Any] | None = Field(default=None)
    total_estimated_hours: int | None = Field(default=None, ge=0)
    is_active: bool | None = Field(default=None)


class CurriculumStructureResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: int
    academic_year_id: int
    grade_level: int
    subject_id: int
    curriculum_name: str
    board_affiliation: str | None
    structure_data: dict[str, Any]
    total_estimated_hours: int | None
    is_active: bool
    created_by: UUID | None
    created_at: dt.datetime | None