"""
ObjectiveExamResult Schemas — API Contracts
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

class ObjectiveExamResultCreate(BaseModel):
    """Create exam result"""
    exam_id: int = Field(..., description="Exam ID")
    student_id: int = Field(..., description="Student ID")
    total_questions: int | None = Field(default=None, ge=0)
    attempted_questions: int | None = Field(default=None, ge=0)
    correct_answers: int | None = Field(default=None, ge=0)
    wrong_answers: int | None = Field(default=None, ge=0)
    marks_obtained: Decimal | None = Field(default=None, ge=0)
    total_max_marks: Decimal | None = Field(default=None, ge=0)
    rank_in_class: int | None = Field(default=None, ge=1)


class ObjectiveExamResultResponse(BaseModel):
    """Exam result response"""
    model_config = ConfigDict(from_attributes=True)
    
    id: int
    school_id: int
    exam_id: int
    student_id: int
    total_questions: int | None
    attempted_questions: int | None
    correct_answers: int | None
    wrong_answers: int | None
    marks_obtained: Decimal | None
    total_max_marks: Decimal | None
    percentage: Decimal | None
    rank_in_class: int | None
    evaluated_at: dt.datetime | None

