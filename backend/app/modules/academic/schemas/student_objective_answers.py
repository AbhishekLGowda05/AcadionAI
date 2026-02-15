"""
StudentObjectiveAnswer Schemas — API Contracts
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class StudentObjectiveAnswerCreate(BaseModel):
    student_id: int = Field(...)
    exam_id: int = Field(...)
    question_id: int = Field(...)
    selected_option_id: str | None = Field(default=None, max_length=50)
    is_correct: bool | None = Field(default=None)
    marks_obtained: Decimal | None = Field(default=None)


class StudentObjectiveAnswerResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: int
    student_id: int
    exam_id: int
    question_id: int
    selected_option_id: str | None
    is_correct: bool | None
    marks_obtained: Decimal | None
    answered_at: dt.datetime


class StudentObjectiveAnswerSingle(BaseModel):
    question_id: int = Field(...)
    selected_option_id: str | None = Field(default=None, max_length=50)
    is_correct: bool | None = Field(default=None)
    marks_obtained: Decimal | None = Field(default=None)


class StudentObjectiveAnswerBulkCreate(BaseModel):
    answers: list[StudentObjectiveAnswerSingle] = Field(
        ..., min_length=1, max_length=500,
    )


class CorrectnessSummaryResponse(BaseModel):
    total: int
    attempted: int
    correct: int
    wrong: int