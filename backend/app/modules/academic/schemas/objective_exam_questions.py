"""
ObjectiveExamQuestion Schemas — API Contracts
"""

from __future__ import annotations

from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class ObjectiveExamQuestionCreate(BaseModel):
    exam_id: int = Field(...)
    question_id: int = Field(...)
    question_order: int | None = Field(default=None, ge=1)
    marks_assigned: Decimal | None = Field(default=None, ge=0)


class ObjectiveExamQuestionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    exam_id: int
    question_id: int
    question_order: int | None
    marks_assigned: Decimal | None


class ObjectiveExamQuestionBulkCreate(BaseModel):
    question_ids: list[int] = Field(..., min_length=1, max_length=200)