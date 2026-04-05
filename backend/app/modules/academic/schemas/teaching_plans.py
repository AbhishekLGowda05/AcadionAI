"""
TeachingPlan Schemas — API Contracts
"""

from __future__ import annotations

import datetime as dt
from uuid import UUID

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


_BoundedItem = Annotated[str, StringConstraints(max_length=500)]
_BoundedUrl = Annotated[str, StringConstraints(max_length=2048)]


class TeachingPlanCreate(BaseModel):
    teacher_id: int = Field(..., description="FK to teachers.teacher_id")
    academic_year_id: int = Field(...)
    subject_id: int = Field(...)
    class_id: int | None = Field(default=None)
    plan_title: str = Field(..., max_length=255)
    topic: str | None = Field(default=None, max_length=255)
    planned_date: dt.date | None = Field(default=None)
    actual_date: dt.date | None = Field(default=None)
    duration_minutes: int | None = Field(default=None, ge=1, le=480)
    learning_objectives: list[_BoundedItem] | None = Field(default=None, max_length=50)
    teaching_methods: list[_BoundedItem] | None = Field(default=None, max_length=50)
    resources_required: list[_BoundedItem] | None = Field(default=None, max_length=50)
    status: str = Field(default="planned", max_length=50)
    completion_percentage: int = Field(default=0, ge=0, le=100)
    attachment_urls: list[_BoundedUrl] | None = Field(default=None, max_length=20)


class TeachingPlanUpdate(BaseModel):
    plan_title: str | None = Field(default=None, max_length=255)
    topic: str | None = Field(default=None, max_length=255)
    planned_date: dt.date | None = Field(default=None)
    actual_date: dt.date | None = Field(default=None)
    duration_minutes: int | None = Field(default=None, ge=1, le=480)
    learning_objectives: list[_BoundedItem] | None = Field(default=None, max_length=50)
    teaching_methods: list[_BoundedItem] | None = Field(default=None, max_length=50)
    resources_required: list[_BoundedItem] | None = Field(default=None, max_length=50)
    status: str | None = Field(default=None, max_length=50)
    completion_percentage: int | None = Field(default=None, ge=0, le=100)
    supervisor_review_status: str | None = Field(default=None, max_length=50)
    supervisor_comments: str | None = Field(default=None, max_length=2000)
    supervisor_id: UUID | None = Field(default=None)
    attachment_urls: list[_BoundedUrl] | None = Field(default=None, max_length=20)


class TeachingPlanResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: int
    teacher_id: int
    academic_year_id: int
    subject_id: int
    class_id: int | None
    plan_title: str
    topic: str | None
    planned_date: dt.date | None
    actual_date: dt.date | None
    duration_minutes: int | None
    learning_objectives: list[str] | None
    teaching_methods: list[str] | None
    resources_required: list[str] | None
    status: str
    completion_percentage: int
    supervisor_review_status: str
    supervisor_comments: str | None
    supervisor_id: UUID | None
    attachment_urls: list[str] | None
    created_at: dt.datetime | None
    updated_at: dt.datetime | None