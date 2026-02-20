"""
GradeDefinition Schemas — API Contracts
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class GradeDefinitionCreate(BaseModel):
    scale_id: int = Field(...,description="FK to grading_scales.id")
    academic_year_id: int | None = Field(default=None)
    grade_name: str = Field(..., max_length=20)
    min_percentage: Decimal = Field(..., ge=0, le=100)
    max_percentage: Decimal = Field(..., ge=0, le=100)
    grade_point: Decimal | None = Field(default=None)
    description: str | None = Field(default=None)
    is_pass: bool = Field(default=True)


class GradeDefinitionUpdate(BaseModel):
    grade_name: str | None = Field(default=None, max_length=20)
    min_percentage: Decimal | None = Field(default=None, ge=0, le=100)
    max_percentage: Decimal | None = Field(default=None, ge=0, le=100)
    grade_point: Decimal | None = Field(default=None)
    description: str | None = Field(default=None)
    is_pass: bool | None = Field(default=None)


class GradeDefinitionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: int
    scale_id: int
    academic_year_id: int | None
    grade_name: str
    min_percentage: Decimal
    max_percentage: Decimal
    grade_point: Decimal | None
    description: str | None
    is_pass: bool | None
    created_at: dt.datetime | None