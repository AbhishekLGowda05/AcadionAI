"""
BaselineAssessmentScore Schemas — API Contracts (Enterprise-Grade)

Strict validation:
  - Literal enum for proficiency_level (matching DB CHECK constraint)
  - Decimal precision enforcement for score
  - extra="forbid" on all input schemas
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.modules.academic.schemas.marks import _validate_marks_decimal


# ── Proficiency Level (matching DB CHECK constraint) ─────────────────

ProficiencyLevel = Literal["below", "basic", "proficient", "advanced"]


class BaselineAssessmentScoreCreate(BaseModel):
    """Payload for creating a baseline assessment score."""

    model_config = ConfigDict(extra="forbid")

    baseline_id: int = Field(...)
    student_id: int = Field(...)
    skill_area: str = Field(..., min_length=1, max_length=255)
    score: Decimal | None = Field(default=None, ge=0, le=Decimal("9999.99"))
    proficiency_level: ProficiencyLevel | None = Field(default=None)

    @field_validator("skill_area", mode="before")
    @classmethod
    def _strip_skill_area(cls, v: str) -> str:
        if not isinstance(v, str):
            return v
        s = v.strip()
        if not s:
            msg = "skill_area cannot be empty or whitespace-only"
            raise ValueError(msg)
        return s

    @field_validator("score")
    @classmethod
    def _validate_score(cls, v: Decimal | None) -> Decimal | None:
        return _validate_marks_decimal(v, "score")


class BaselineAssessmentScoreUpdate(BaseModel):
    """Partial update for a baseline assessment score."""

    model_config = ConfigDict(extra="forbid")

    skill_area: str | None = Field(default=None, min_length=1, max_length=255)
    score: Decimal | None = Field(default=None, ge=0, le=Decimal("9999.99"))
    proficiency_level: ProficiencyLevel | None = Field(default=None)

    @field_validator("skill_area", mode="before")
    @classmethod
    def _strip_skill_area_u(cls, v: str | None) -> str | None:
        if v is None:
            return None
        if not isinstance(v, str):
            return v
        s = v.strip()
        if not s:
            msg = "skill_area cannot be empty or whitespace-only"
            raise ValueError(msg)
        return s

    @field_validator("score")
    @classmethod
    def _validate_score_u(cls, v: Decimal | None) -> Decimal | None:
        return _validate_marks_decimal(v, "score")


class BaselineAssessmentScoreResponse(BaseModel):
    """Full baseline assessment score representation."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: int
    baseline_id: int
    student_id: int
    skill_area: str
    score: Decimal | None
    proficiency_level: str | None
    created_at: dt.datetime | None

    @field_validator("score")
    @classmethod
    def _validate_score_resp(cls, v: Decimal | None) -> Decimal | None:
        return _validate_marks_decimal(v, "score")


class BaselineScoreBulkEntry(BaseModel):
    """Single entry in bulk baseline score creation."""

    model_config = ConfigDict(extra="forbid")

    student_id: int = Field(...)
    skill_area: str = Field(..., min_length=1, max_length=255)
    score: Decimal | None = Field(default=None, ge=0, le=Decimal("9999.99"))
    proficiency_level: ProficiencyLevel | None = Field(default=None)

    @field_validator("skill_area", mode="before")
    @classmethod
    def _strip_skill_area(cls, v: str) -> str:
        if not isinstance(v, str):
            return v
        s = v.strip()
        if not s:
            msg = "skill_area cannot be empty or whitespace-only"
            raise ValueError(msg)
        return s

    @field_validator("score")
    @classmethod
    def _validate_score_b(cls, v: Decimal | None) -> Decimal | None:
        return _validate_marks_decimal(v, "score")


class BaselineScoreBulkCreate(BaseModel):
    """Payload for bulk baseline score creation.

    Duplicate guard: unique (student_id, skill_area) per request after trim
    + case-fold (see _no_duplicate_scores).
    """

    model_config = ConfigDict(extra="forbid")

    scores: list[BaselineScoreBulkEntry] = Field(
        ..., min_length=1, max_length=500,
    )

    @model_validator(mode="after")
    def _no_duplicate_scores(self) -> "BaselineScoreBulkCreate":
        seen: set[tuple[int, str]] = set()
        for row in self.scores:
            key = (row.student_id, row.skill_area.strip().casefold())
            if key in seen:
                msg = (
                    "Duplicate baseline score for the same "
                    f"student_id={row.student_id}, skill_area={row.skill_area!r}"
                )
                raise ValueError(msg)
            seen.add(key)
        return self


class ProficiencyDistributionResponse(BaseModel):
    """Distribution of proficiency levels for analytics."""

    model_config = ConfigDict(from_attributes=True)

    below: int = Field(default=0, ge=0)
    basic: int = Field(default=0, ge=0)
    proficient: int = Field(default=0, ge=0)
    advanced: int = Field(default=0, ge=0)