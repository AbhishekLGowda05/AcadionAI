"""
SyllabusCoverage Schemas — API Contracts
"""

from __future__ import annotations

import datetime as dt

from pydantic import BaseModel, ConfigDict, Field


class SyllabusCoverageCreate(BaseModel):
    curriculum_id: int = Field(..., description="FK to curriculum_structure.id")
    class_id: int = Field(..., description="FK to classes.class_id")
    teacher_id: int = Field(..., description="FK to teachers.teacher_id")
    unit_number: int | None = Field(default=None, ge=1)
    chapter_number: int | None = Field(default=None, ge=1)
    topic_name: str | None = Field(default=None, max_length=255)
    status: str = Field(default="not_started")
    completion_date: dt.date | None = Field(default=None)
    linked_teaching_plan_ids: list[int] | None = Field(default=None)
    remarks: str | None = Field(default=None)


class SyllabusCoverageUpdate(BaseModel):
    unit_number: int | None = Field(default=None, ge=1)
    chapter_number: int | None = Field(default=None, ge=1)
    topic_name: str | None = Field(default=None, max_length=255)
    status: str | None = Field(default=None)
    completion_date: dt.date | None = Field(default=None)
    linked_teaching_plan_ids: list[int] | None = Field(default=None)
    remarks: str | None = Field(default=None)


class SyllabusCoverageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: int
    curriculum_id: int
    class_id: int
    teacher_id: int
    unit_number: int | None
    chapter_number: int | None
    topic_name: str | None
    status: str
    completion_date: dt.date | None
    linked_teaching_plan_ids: list[int] | None
    remarks: str | None
    updated_at: dt.datetime | None


class SyllabusCoverageSummary(BaseModel):
    """Aggregated coverage stats for a class + curriculum."""

    not_started: int = 0
    in_progress: int = 0
    completed: int = 0
    skipped: int = 0
    total: int = 0
    completion_rate: float = 0.0