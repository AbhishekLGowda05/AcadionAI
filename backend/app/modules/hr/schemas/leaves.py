"""
Staff Leave Schemas

Pydantic v2 API contracts for leave applications
and approval workflow.
"""

from __future__ import annotations

import datetime
import uuid
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator


def _parse_date(v: object) -> datetime.date | object:
    if isinstance(v, str):
        return datetime.date.fromisoformat(v)
    return v


FlexibleDate = Annotated[datetime.date, BeforeValidator(_parse_date)]


# ── Shared pagination wrapper ─────────────────────────────────────────

class PaginatedResponse(BaseModel):
    """Wrapper for paginated list responses."""

    total: int = Field(..., description="Total matching records")
    limit: int = Field(..., description="Records per page")
    offset: int = Field(..., description="Pagination offset")
    items: list  # Override with specific type in each usage


# ======================================================================
# Leave Application
# ======================================================================


class LeaveApplyRequest(BaseModel):
    """Staff member applying for leave."""

    model_config = ConfigDict(strict=True, extra="forbid")

    leave_type: str = Field(
        ..., min_length=1, description="Type of leave, e.g. 'sick', 'casual', 'earned'",
    )
    start_date: FlexibleDate = Field(..., description="First day of leave")
    end_date: FlexibleDate = Field(..., description="Last day of leave")
    reason: str | None = Field(None, description="Optional reason for leave")

    @model_validator(mode="after")
    def end_on_or_after_start(self) -> LeaveApplyRequest:
        if self.end_date < self.start_date:
            raise ValueError("end_date must be on or after start_date")
        return self


class LeaveDecisionRequest(BaseModel):
    """Admin approving or rejecting a leave request."""

    model_config = ConfigDict(strict=True, extra="forbid")

    remarks: str | None = Field(
        None, description="Optional admin note on the decision",
    )


# ======================================================================
# Leave Responses
# ======================================================================


class StaffLeaveResponse(BaseModel):
    """Full leave request detail."""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(..., description="Primary key")
    school_id: int = Field(..., description="Owning school")
    user_id: uuid.UUID = Field(..., description="Staff member who applied")
    leave_type: str = Field(..., description="Type of leave")
    start_date: datetime.date = Field(..., description="First day of leave")
    end_date: datetime.date = Field(..., description="Last day of leave")
    reason: str | None = Field(None, description="Reason for leave")
    status: str = Field(..., description="Leave status: pending, approved, rejected")
    approved_by: uuid.UUID | None = Field(
        None, description="Admin who approved/rejected",
    )
    approved_at: datetime.datetime | None = Field(
        None, description="Timestamp of approval/rejection decision",
    )
    created_at: datetime.datetime = Field(..., description="Record creation timestamp")


class StaffLeaveSummary(BaseModel):
    """Lightweight leave item for list views."""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(..., description="Primary key")
    user_id: uuid.UUID = Field(..., description="Staff member")
    leave_type: str = Field(..., description="Type of leave")
    start_date: datetime.date = Field(..., description="First day of leave")
    end_date: datetime.date = Field(..., description="Last day of leave")
    status: str = Field(..., description="Leave status")
    created_at: datetime.datetime = Field(..., description="Record creation timestamp")


# ======================================================================
# Paginated Wrapper
# ======================================================================


class LeaveListResponse(PaginatedResponse):
    """Paginated list of leave summaries."""

    items: list[StaffLeaveSummary] = Field(  # type: ignore[assignment]
        default_factory=list, description="Page of leave summaries",
    )
