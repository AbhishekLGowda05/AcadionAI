"""
ExamType Schemas — API Contracts
"""

from __future__ import annotations

import datetime as dt

from pydantic import BaseModel, ConfigDict, Field


class ExamTypeCreate(BaseModel):
    type_name: str = Field(..., max_length=255)
    description: str | None = Field(default=None)


class ExamTypeUpdate(BaseModel):
    type_name: str | None = Field(default=None, max_length=255)
    description: str | None = Field(default=None)


class ExamTypeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    exam_type_id: int
    school_id: int
    type_name: str
    description: str | None
    created_at: dt.datetime | None