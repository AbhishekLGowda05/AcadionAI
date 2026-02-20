"""
GradingScale Schemas — API Contracts
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class GradingScaleCreate(BaseModel):
    academic_year_id: int | None = Field(default=None)
    name: str = Field(..., max_length=255)
    scale_type: Literal["percentage", "gpa", "letter", "custom"] | None = Field(
        default=None,
    )
    min_value: Decimal | None = Field(default=None)
    max_value: Decimal | None = Field(default=None)
    is_active: bool = Field(default=True)


class GradingScaleUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=255)
    scale_type: Literal["percentage", "gpa", "letter", "custom"] | None = Field(
        default=None,
    )
    min_value: Decimal | None = Field(default=None)
    max_value: Decimal | None = Field(default=None)
    is_active: bool | None = Field(default=None)


class GradingScaleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: int
    academic_year_id: int | None
    name: str
    scale_type: str | None
    min_value: Decimal | None
    max_value: Decimal | None
    is_active: bool | None
    created_at: dt.datetime | None