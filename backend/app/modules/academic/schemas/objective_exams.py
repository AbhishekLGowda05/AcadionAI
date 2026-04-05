"""
ObjectiveExam Schemas — API Contracts
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ObjectiveExamCreate(BaseModel):
    academic_year_id: int | None = Field(default=None)
    title: str = Field(..., max_length=255)
    exam_key: str | None = Field(default=None, max_length=100)
    duration_minutes: int | None = Field(default=None, gt=0)
    total_marks: Decimal | None = Field(default=None, ge=0)
    is_published: bool = Field(default=False)
    created_by: UUID | None = Field(default=None)
    question_ids: list[int] | None = Field(
        default=None,
        max_length=500,
        description="Optional list of question_bank IDs to link on creation (max 500)",
    )
    subject_id: int
    class_id: int
    exam_date: dt.date
    passing_marks: Decimal = Field(..., ge=0)
    instructions: str | None = Field(default=None, max_length=5000)


class ObjectiveExamUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=255)
    exam_key: str | None = Field(default=None, max_length=100)
    duration_minutes: int | None = Field(default=None, gt=0)
    total_marks: Decimal | None = Field(default=None, ge=0)
    is_published: bool | None = Field(default=None)
    academic_year_id: int | None = Field(default=None)
    exam_date: dt.date | None = Field(default=None)
    passing_marks: Decimal | None = Field(default=None, ge=0)
    instructions: str | None = Field(default=None, max_length=5000)

class ObjectiveExamResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    exam_id: int
    school_id: int
    academic_year_id: int | None
    subject_id: int
    class_id: int 
    exam_date: dt.date
    instructions: str | None
    passing_marks: Decimal | None
    title: str
    exam_key: str | None
    duration_minutes: int | None
    total_marks: Decimal | None
    is_published: bool | None
    created_by: UUID | None
    created_at: dt.datetime | None