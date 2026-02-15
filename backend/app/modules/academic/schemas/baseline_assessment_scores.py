"""
BaselineAssessmentScore Schemas — API Contracts
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class BaselineAssessmentScoreCreate(BaseModel):
    baseline_id: int = Field(...)
    student_id: int = Field(...)
    skill_area: str = Field(..., max_length=255)
    score: Decimal | None = Field(default=None, ge=0)
    proficiency_level: str | None = Field(
        default=None,
        description="below | basic | proficient | advanced",
    )


class BaselineAssessmentScoreUpdate(BaseModel):
    skill_area: str | None = Field(default=None, max_length=255)
    score: Decimal | None = Field(default=None, ge=0)
    proficiency_level: str | None = Field(default=None)


class BaselineAssessmentScoreResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: int
    baseline_id: int
    student_id: int
    skill_area: str
    score: Decimal | None
    proficiency_level: str | None
    created_at: dt.datetime | None


class BaselineScoreBulkEntry(BaseModel):
    student_id: int = Field(...)
    skill_area: str = Field(..., max_length=255)
    score: Decimal | None = Field(default=None, ge=0)
    proficiency_level: str | None = Field(default=None)


class BaselineScoreBulkCreate(BaseModel):
    scores: list[BaselineScoreBulkEntry] = Field(
        ..., min_length=1, max_length=500,
    )


class ProficiencyDistributionResponse(BaseModel):
    below: int
    basic: int
    proficient: int
    advanced: int