"""
QuestionBank Schemas — API Contracts
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class QuestionBankCreate(BaseModel):
    subject_id: int | None = Field(default=None)
    topic_tags: list[str] | None = None
    complexity_level: str | None = Field(
        default=None,
        description="easy | medium | hard",
    )
    question_text: str = Field(...)
    question_type: str = Field(default="mcq", max_length=50)
    options: dict[str, Any] | None = Field(default=None)
    correct_answer: str | None = None
    marks_default: Decimal | None = Field(default=Decimal("1.00"), ge=0)


class QuestionBankUpdate(BaseModel):
    subject_id: int | None = Field(default=None)
    topic_tags: list[str] | None = None
    complexity_level: str | None = Field(default=None)
    question_text: str | None = Field(default=None)
    question_type: str | None = Field(default=None, max_length=50)
    options: dict[str, Any] | None = Field(default=None)
    marks_default: Decimal | None = Field(default=None, ge=0)
    correct_answer: str | None = None


class QuestionBankResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    question_id: int
    school_id: int
    subject_id: int | None
    topic_tags: list[str] | None
    correct_answer: str | None
    complexity_level: str | None
    question_text: str
    question_type: str
    options: dict[str, Any] | None
    marks_default: Decimal | None
    created_at: dt.datetime | None


class QuestionBankBulkCreate(BaseModel):
    questions: list[QuestionBankCreate] = Field(
        ..., min_length=1, max_length=200,
    )