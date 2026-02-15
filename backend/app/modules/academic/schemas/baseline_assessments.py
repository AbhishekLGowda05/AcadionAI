"""
BaselineAssessment Schemas — API Contracts
"""

from __future__ import annotations

import datetime as dt

from pydantic import BaseModel, ConfigDict, Field


class BaselineAssessmentCreate(BaseModel):
    academic_year_id: int = Field(...)
    name: str = Field(..., max_length=255)
    grade_level: int = Field(..., gt=0)
    subject_id: int | None = Field(default=None)
    assessment_date: dt.date | None = Field(default=None)


class BaselineAssessmentUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=255)
    grade_level: int | None = Field(default=None, gt=0)
    subject_id: int | None = Field(default=None)
    assessment_date: dt.date | None = Field(default=None)


class BaselineAssessmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: int
    academic_year_id: int
    name: str
    grade_level: int
    subject_id: int | None
    assessment_date: dt.date | None
    created_at: dt.datetime | None