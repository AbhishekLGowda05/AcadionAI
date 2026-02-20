"""
ReportCardTemplate Schemas — API Contracts
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ReportCardTemplateCreate(BaseModel):
    name: str = Field(..., max_length=255)
    academic_year_id: int | None = Field(default=None)
    layout_config: dict[str, Any] | None = Field(default_factory=dict)
    background_image_url: str | None = Field(default=None, max_length=500)
    header_content: dict[str, Any] | None = Field(default=None)
    footer_content: dict[str, Any] | None = Field(default=None)
    is_active: bool = Field(default=True)
    is_default: bool = Field(default=False)


class ReportCardTemplateUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=255)
    layout_config: dict[str, Any] | None = Field(default=None)
    academic_year_id: int | None = Field(default=None)
    background_image_url: str | None = Field(default=None, max_length=500)
    header_content: dict[str, Any] | None = Field(default=None)
    footer_content: dict[str, Any] | None = Field(default=None)
    is_active: bool | None = Field(default=None)
    is_default: bool | None = Field(default=None)


class ReportCardTemplateResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: int
    academic_year_id: int | None
    name: str
    header_content: dict[str, Any] | None
    footer_content: dict[str, Any] | None
    layout_config: dict[str, Any] | None
    background_image_url: str | None
    is_active: bool | None
    is_default: bool | None
    created_at: dt.datetime | None