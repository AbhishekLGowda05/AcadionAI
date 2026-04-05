"""
QuestionBank Schemas — API Contracts
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class QuestionBankCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    subject_id: int | None = Field(default=None)
    topic_tags: list[str] | None = Field(
        default=None,
        max_length=20,
        description="Each tag must be ≤ 100 characters; max 20 tags",
    )
    complexity_level: str | None = Field(
        default=None,
        max_length=50,
        description="easy | medium | hard",
    )
    question_text: str = Field(..., min_length=1, max_length=5000)
    question_type: str = Field(default="mcq", max_length=50)
    options: dict[str, Any] | None = Field(default=None)
    correct_answer: str | None = Field(default=None, max_length=1000)

    @field_validator("options")
    @classmethod
    def validate_options_size(cls, v: dict[str, Any] | None) -> dict[str, Any] | None:
        if v is not None and len(v) > 26:
            raise ValueError("options may contain at most 26 entries")
        return v
    marks_default: Decimal | None = Field(default=Decimal("1.00"), ge=0)

    @field_validator("topic_tags")
    @classmethod
    def validate_tag_lengths(cls, v: list[str] | None) -> list[str] | None:
        if v is not None:
            for tag in v:
                if len(tag) > 100:
                    raise ValueError("Each topic tag must be ≤ 100 characters")
        return v


class QuestionBankUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    subject_id: int | None = Field(default=None)
    topic_tags: list[str] | None = Field(default=None, max_length=20)
    complexity_level: str | None = Field(default=None, max_length=50)
    question_text: str | None = Field(default=None, min_length=1, max_length=5000)
    question_type: str | None = Field(default=None, max_length=50)
    options: dict[str, Any] | None = Field(default=None)
    marks_default: Decimal | None = Field(default=None, ge=0)

    @field_validator("options")
    @classmethod
    def validate_options_size(cls, v: dict[str, Any] | None) -> dict[str, Any] | None:
        if v is not None and len(v) > 26:
            raise ValueError("options may contain at most 26 entries")
        return v
    correct_answer: str | None = Field(default=None, max_length=1000)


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
    model_config = ConfigDict(extra="forbid")

    questions: list[QuestionBankCreate] = Field(
        ..., min_length=1, max_length=200,
    )