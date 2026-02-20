"""
TeachingPlanTemplate Schemas — API Contracts
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class TeachingPlanTemplateCreate(BaseModel):
    template_name: str = Field(..., max_length=255)
    subject_id: int | None = Field(default=None)
    applicable_grades: list[int] | None = Field(default=None)
    template_structure: dict[str, Any] = Field(
        ..., description="JSON blueprint",
    )
    is_active: bool = Field(default=True)


class TeachingPlanTemplateUpdate(BaseModel):
    template_name: str | None = Field(default=None, max_length=255)
    subject_id: int | None = Field(default=None)
    applicable_grades: list[int] | None = Field(default=None)
    template_structure: dict[str, Any] | None = Field(default=None)
    is_active: bool | None = Field(default=None)


class TeachingPlanTemplateResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: int
    template_name: str
    subject_id: int | None
    applicable_grades: list[int] | None
    template_structure: dict[str, Any]
    is_active: bool
    created_at: dt.datetime | None