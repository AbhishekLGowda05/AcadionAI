"""
Staff Collaboration Schemas

Pydantic v2 API contracts for the staff social wall (posts, comments, likes),
task management, and inventory assignments.
"""

from __future__ import annotations

import datetime
import uuid
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints, field_validator, model_validator


def _parse_date(v: object) -> datetime.date | object:
    if isinstance(v, str):
        return datetime.date.fromisoformat(v)
    return v


def _parse_uuid(v: object) -> uuid.UUID | object:
    if isinstance(v, str):
        return uuid.UUID(v)
    return v


FlexibleDate = Annotated[datetime.date, BeforeValidator(_parse_date)]
FlexibleUUID = Annotated[uuid.UUID, BeforeValidator(_parse_uuid)]
BoundedUrl = Annotated[str, StringConstraints(max_length=2048)]


# ── Shared pagination wrapper ─────────────────────────────────────────

class PaginatedResponse(BaseModel):
    """Wrapper for paginated list responses."""

    total: int = Field(..., description="Total matching records")
    limit: int = Field(..., description="Records per page")
    offset: int = Field(..., description="Pagination offset")
    items: list  # Override with specific type in each usage


# ======================================================================
# Staff Wall Post
# ======================================================================


class StaffWallPostCreate(BaseModel):
    """Create a new staff wall post."""

    model_config = ConfigDict(strict=True, extra="forbid")

    post_type: str | None = Field(
        None,
        description="Post type: announcement, update, achievement, question",
    )
    content: str = Field(..., min_length=1, max_length=10000, description="Post body text")
    image_urls: list[BoundedUrl] | None = Field(None, max_length=20, description="Attached image URLs")
    document_urls: list[BoundedUrl] | None = Field(None, max_length=20, description="Attached document URLs")
    visibility: str = Field(
        "all", description="Visibility scope: all, teachers, admins, department",
    )
    target_department: str | None = Field(
        None, max_length=100, description="Required when visibility is 'department'",
    )
    is_pinned: bool = Field(False, description="Whether the post is pinned to the top")

    @field_validator("post_type")
    @classmethod
    def validate_post_type(cls, v: str | None) -> str | None:
        if v is not None:
            allowed = {"announcement", "update", "achievement", "question"}
            if v not in allowed:
                raise ValueError(f"post_type must be one of {sorted(allowed)}")
        return v

    @field_validator("visibility")
    @classmethod
    def validate_visibility(cls, v: str) -> str:
        allowed = {"all", "teachers", "admins", "department"}
        if v not in allowed:
            raise ValueError(f"visibility must be one of {sorted(allowed)}")
        return v

    @model_validator(mode="after")
    def department_required_for_department_visibility(self) -> StaffWallPostCreate:
        if self.visibility == "department" and not self.target_department:
            raise ValueError(
                "target_department is required when visibility is 'department'"
            )
        return self


class StaffWallPostUpdate(BaseModel):
    """Partially update a staff wall post."""

    model_config = ConfigDict(strict=True, extra="forbid")

    content: str | None = Field(None, max_length=10000, description="Post body text")
    image_urls: list[BoundedUrl] | None = Field(None, max_length=20, description="Attached image URLs")
    document_urls: list[BoundedUrl] | None = Field(None, max_length=20, description="Attached document URLs")
    visibility: str | None = Field(
        None, description="Visibility scope: all, teachers, admins, department",
    )
    target_department: str | None = Field(
        None, max_length=100, description="Required when visibility is 'department'",
    )
    is_pinned: bool | None = Field(
        None, description="Whether the post is pinned to the top",
    )

    @field_validator("visibility")
    @classmethod
    def validate_visibility(cls, v: str | None) -> str | None:
        if v is not None:
            allowed = {"all", "teachers", "admins", "department"}
            if v not in allowed:
                raise ValueError(f"visibility must be one of {sorted(allowed)}")
        return v

    @model_validator(mode="after")
    def department_required_for_department_visibility(self) -> StaffWallPostUpdate:
        if self.visibility == "department" and not self.target_department:
            raise ValueError(
                "target_department is required when visibility is 'department'"
            )
        return self


class StaffWallPostSummary(BaseModel):
    """Lightweight post representation for list views (no nested comments)."""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(..., description="Primary key")
    school_id: int = Field(..., description="Owning school")
    post_type: str | None = Field(None, description="Post type")
    content: str = Field(..., description="Post body text")
    visibility: str = Field(..., description="Visibility scope")
    target_department: str | None = Field(None, description="Target department")
    is_pinned: bool = Field(..., description="Whether the post is pinned")
    posted_by: uuid.UUID | None = Field(None, description="Author user ID")
    posted_at: datetime.datetime = Field(..., description="Post creation timestamp")
    comment_count: int = Field(0, description="Number of comments (service-populated)")
    like_count: int = Field(0, description="Number of likes (service-populated)")


class StaffWallCommentResponse(BaseModel):
    """Full comment detail."""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(..., description="Primary key")
    school_id: int = Field(..., description="Owning school")
    post_id: int = Field(..., description="FK to staff_wall_posts")
    comment_text: str = Field(..., description="Comment body text")
    commented_by: uuid.UUID | None = Field(None, description="Author user ID")
    commented_at: datetime.datetime = Field(..., description="Comment timestamp")


class StaffWallPostResponse(BaseModel):
    """Full post detail with nested comments."""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(..., description="Primary key")
    school_id: int = Field(..., description="Owning school")
    post_type: str | None = Field(None, description="Post type")
    content: str = Field(..., description="Post body text")
    visibility: str = Field(..., description="Visibility scope")
    target_department: str | None = Field(None, description="Target department")
    is_pinned: bool = Field(..., description="Whether the post is pinned")
    posted_by: uuid.UUID | None = Field(None, description="Author user ID")
    posted_at: datetime.datetime = Field(..., description="Post creation timestamp")
    comment_count: int = Field(0, description="Number of comments (service-populated)")
    like_count: int = Field(0, description="Number of likes (service-populated)")
    image_urls: list[str] | None = Field(None, description="Attached image URLs")
    document_urls: list[str] | None = Field(None, description="Attached document URLs")
    comments: list[StaffWallCommentResponse] = Field(
        default_factory=list, description="Nested comments on this post",
    )


# ======================================================================
# Staff Wall Comment
# ======================================================================


class StaffWallCommentCreate(BaseModel):
    """Add a comment to a staff wall post."""

    model_config = ConfigDict(strict=True, extra="forbid")

    comment_text: str = Field(..., min_length=1, max_length=5000, description="Comment body text")


# ======================================================================
# Like Toggle
# ======================================================================


class LikeToggleResponse(BaseModel):
    """Response from the toggle-like endpoint."""

    post_id: int = Field(..., description="Post that was liked/unliked")
    liked: bool = Field(
        ..., description="True = just liked, False = just unliked",
    )
    like_count: int = Field(..., description="New total like count for the post")


# ======================================================================
# Staff Task
# ======================================================================


class StaffTaskCreate(BaseModel):
    """Create a new task assignment."""

    model_config = ConfigDict(strict=True, extra="forbid")

    title: str = Field(..., min_length=1, max_length=255, description="Task title")
    description: str | None = Field(None, max_length=5000, description="Detailed task description")
    assigned_to: FlexibleUUID = Field(..., description="Staff member to assign the task to")
    priority: str = Field(
        "medium", description="Priority: low, medium, high, urgent",
    )
    due_date: FlexibleDate | None = Field(None, description="Task due date")
    attachment_urls: list[BoundedUrl] | None = Field(
        None, max_length=20, description="URLs of attached files",
    )

    @field_validator("priority")
    @classmethod
    def validate_priority(cls, v: str) -> str:
        allowed = {"low", "medium", "high", "urgent"}
        if v not in allowed:
            raise ValueError(f"priority must be one of {sorted(allowed)}")
        return v


class StaffTaskUpdate(BaseModel):
    """Partially update a task. Cannot reassign or change status here."""

    model_config = ConfigDict(strict=True, extra="forbid")

    title: str | None = Field(None, max_length=255, description="Task title")
    description: str | None = Field(None, max_length=5000, description="Detailed task description")
    priority: str | None = Field(
        None, description="Priority: low, medium, high, urgent",
    )
    due_date: FlexibleDate | None = Field(None, description="Task due date")
    attachment_urls: list[BoundedUrl] | None = Field(
        None, max_length=20, description="URLs of attached files",
    )

    @field_validator("priority")
    @classmethod
    def validate_priority(cls, v: str | None) -> str | None:
        if v is not None:
            allowed = {"low", "medium", "high", "urgent"}
            if v not in allowed:
                raise ValueError(f"priority must be one of {sorted(allowed)}")
        return v


class TaskStatusUpdateRequest(BaseModel):
    """Action schema to update only the task status."""

    model_config = ConfigDict(strict=True, extra="forbid")

    status: str = Field(
        ...,
        description="New task status: in_progress, completed, cancelled. 'assigned' is the initial state and cannot be set via this endpoint.",
    )

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: str) -> str:
        allowed = {"in_progress", "completed", "cancelled"}
        if v not in allowed:
            raise ValueError(
                f"status must be one of {sorted(allowed)}; "
                "'assigned' is the initial state and cannot be set via this endpoint"
            )
        return v


class StaffTaskSummary(BaseModel):
    """Lightweight task representation for list views."""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(..., description="Primary key")
    school_id: int = Field(..., description="Owning school")
    title: str = Field(..., description="Task title")
    assigned_to: uuid.UUID = Field(..., description="Assignee user ID")
    assigned_by: uuid.UUID | None = Field(None, description="Assigner user ID")
    priority: str = Field(..., description="Task priority")
    status: str = Field(..., description="Task status")
    due_date: datetime.date | None = Field(None, description="Due date")
    created_at: datetime.datetime = Field(..., description="Record creation timestamp")


class StaffTaskResponse(BaseModel):
    """Full task detail."""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(..., description="Primary key")
    school_id: int = Field(..., description="Owning school")
    title: str = Field(..., description="Task title")
    assigned_to: uuid.UUID = Field(..., description="Assignee user ID")
    assigned_by: uuid.UUID | None = Field(None, description="Assigner user ID")
    priority: str = Field(..., description="Task priority")
    status: str = Field(..., description="Task status")
    due_date: datetime.date | None = Field(None, description="Due date")
    created_at: datetime.datetime = Field(..., description="Record creation timestamp")
    description: str | None = Field(None, description="Detailed task description")
    attachment_urls: list[str] | None = Field(None, description="Attached file URLs")
    completed_at: datetime.datetime | None = Field(
        None, description="Completion timestamp (server-set)",
    )


class TaskListResponse(PaginatedResponse):
    """Paginated list of task summaries."""

    items: list[StaffTaskSummary] = Field(  # type: ignore[assignment]
        default_factory=list, description="Page of task summaries",
    )


# ======================================================================
# Inventory Assignment
# ======================================================================


class InventoryAssignRequest(BaseModel):
    """Assign a school inventory item to a staff member."""

    model_config = ConfigDict(strict=True, extra="forbid")

    user_id: FlexibleUUID = Field(..., description="Staff member to assign the item to")
    inventory_item_id: int | None = Field(
        None, description="FK to inventory_items (cross-module)",
    )
    inventory_serial_number: str | None = Field(
        None, max_length=100, description="Serial number of the inventory item",
    )
    assigned_date: FlexibleDate | None = Field(
        None, description="Assignment date (defaults to today in service)",
    )


class InventoryReturnRequest(BaseModel):
    """Mark an assigned inventory item as returned."""

    model_config = ConfigDict(strict=True, extra="forbid")

    return_date: FlexibleDate | None = Field(
        None, description="Return date (defaults to today in service if omitted)",
    )


class StaffInventoryAssignmentResponse(BaseModel):
    """Full inventory assignment detail."""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(..., description="Primary key")
    school_id: int = Field(..., description="Owning school")
    user_id: uuid.UUID = Field(..., description="Assigned staff member")
    inventory_item_id: int | None = Field(None, description="Inventory item FK")
    inventory_serial_number: str | None = Field(
        None, description="Serial number",
    )
    assigned_date: datetime.date = Field(..., description="Date assigned")
    return_date: datetime.date | None = Field(None, description="Date returned")
    status: str = Field(..., description="Assignment status")
