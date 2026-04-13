"""
CoScholasticArea Schemas — API Contracts (Enterprise-Grade)

Strict validation:
  - Literal enum for area_type (matching DB domain)
  - extra="forbid" on all input schemas
  - String length constraints
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


# ── Area Type (matching DB domain) ───────────────────────────────────

AreaType = Literal["activity", "skill", "behavior"]


class CoScholasticAreaCreate(BaseModel):
    """Payload for creating a co-scholastic area."""

    model_config = ConfigDict(extra="forbid")

    academic_year_id: int | None = Field(default=None)
    area_name: str = Field(..., min_length=1, max_length=255)
    area_type: AreaType | None = Field(default=None)
    max_grade: str | None = Field(default=None, max_length=10)
    description: str | None = Field(default=None, max_length=2000)
    display_order: int | None = Field(default=0, ge=0, le=100)
    is_active: bool = Field(default=True)


class CoScholasticAreaUpdate(BaseModel):
    """Partial update for a co-scholastic area."""

    model_config = ConfigDict(extra="forbid")

    area_name: str | None = Field(default=None, min_length=1, max_length=255)
    area_type: AreaType | None = Field(default=None)
    max_grade: str | None = Field(default=None, max_length=10)
    description: str | None = Field(default=None, max_length=2000)
    display_order: int | None = Field(default=None, ge=0, le=100)
    is_active: bool | None = Field(default=None)


class CoScholasticAreaResponse(BaseModel):
    """Full co-scholastic area representation."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: int
    academic_year_id: int | None
    area_name: str
    area_type: str | None
    max_grade: str | None
    description: str | None
    display_order: int | None
    is_active: bool | None