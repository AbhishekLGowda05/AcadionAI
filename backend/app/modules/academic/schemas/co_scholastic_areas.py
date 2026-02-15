"""
CoScholasticArea Schemas — API Contracts
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class CoScholasticAreaCreate(BaseModel):
    academic_year_id: int | None = Field(default=None)
    area_name: str = Field(..., max_length=255)
    area_type: str | None = Field(
        default=None,
        description="activity | skill | behavior",
    )
    max_grade: str | None = Field(default=None, max_length=10)
    description: str | None = Field(default=None)
    display_order: int | None = Field(default=0, ge=0)
    is_active: bool = Field(default=True)


class CoScholasticAreaUpdate(BaseModel):
    area_name: str | None = Field(default=None, max_length=255)
    area_type: str | None = Field(default=None)
    max_grade: str | None = Field(default=None, max_length=10)
    description: str | None = Field(default=None)
    display_order: int | None = Field(default=None, ge=0)
    is_active: bool | None = Field(default=None)


class CoScholasticAreaResponse(BaseModel):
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