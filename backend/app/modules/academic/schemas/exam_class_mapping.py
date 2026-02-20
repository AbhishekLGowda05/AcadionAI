"""
ExamClassMapping Schemas — API Contracts
"""

from __future__ import annotations

import datetime as dt

from pydantic import BaseModel, ConfigDict, Field


class ExamClassMappingCreate(BaseModel):
    exam_id: int = Field(..., description="FK to exams.id")
    class_id: int = Field(..., description="FK to classes.class_id")
    is_active: bool = Field(default=True)


class ExamClassMappingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    exam_id: int
    class_id: int
    is_active: bool | None
    created_at: dt.datetime | None