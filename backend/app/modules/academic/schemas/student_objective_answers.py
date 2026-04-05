# ======================================================================
# SCHEMAS - FIXED
# ======================================================================

from __future__ import annotations
import datetime as dt
from decimal import Decimal
from pydantic import BaseModel, ConfigDict, Field


class StudentObjectiveAnswerCreate(BaseModel):
    """Single answer submission"""
    model_config = ConfigDict(extra="forbid")

    student_id: int = Field(..., description="Student ID")
    exam_id: int = Field(..., description="Exam ID")
    question_id: int = Field(..., description="Question ID")
    selected_option_id: str | None = Field(
        default=None,
        max_length=50,
        description="Selected option (auto-evaluated server-side)"
    )
    # is_correct and marks_obtained are calculated server-side - no need to include


class StudentObjectiveAnswerResponse(BaseModel):
    """Response after answer submission"""
    model_config = ConfigDict(from_attributes=True)
    
    id: int
    school_id: int
    student_id: int
    exam_id: int
    question_id: int
    selected_option_id: str | None
    is_correct: bool | None  # Calculated by server
    marks_obtained: Decimal | None  # Calculated by server
    answered_at: dt.datetime


class StudentObjectiveAnswerSingle(BaseModel):
    """Single answer in bulk submission"""
    model_config = ConfigDict(extra="forbid")

    question_id: int = Field(..., description="Question ID")
    selected_option_id: str | None = Field(
        default=None,
        max_length=50,
        description="Selected option (auto-evaluated server-side)"
    )


class StudentObjectiveAnswerBulkCreate(BaseModel):
    """Bulk answer submission"""
    model_config = ConfigDict(extra="forbid")

    answers: list[StudentObjectiveAnswerSingle] = Field(
        ...,
        min_length=1,
        max_length=500,
        description="List of answers to submit"
    )


class CorrectnessSummaryResponse(BaseModel):
    """✓ FIXED: Matches the actual response from get_student_summary"""
    total: int = Field(..., description="Total questions in exam", ge=0)
    attempted: int = Field(..., description="Questions attempted (non-null)", ge=0)
    correct: int = Field(..., description="Correct answers", ge=0)
    wrong: int = Field(..., description="Wrong answers", ge=0)
