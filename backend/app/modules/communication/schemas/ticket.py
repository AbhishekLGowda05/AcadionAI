"""
Communication Module — Ticket Schemas
======================================

TicketCreate              — Body for POST /tickets
TicketUpdate              — Body for PATCH /tickets/{id}
TicketResponse            — Single ticket returned by GET endpoints
AssignTicketRequest       — Body for POST /tickets/{id}/assign
ChangeTicketStatusRequest — Body for POST /tickets/{id}/status
TicketPage                — Paginated list alias

Lifecycle states:
    open → in_progress → waiting_response → resolved → closed
    Transitions are driven by ChangeTicketStatusRequest via dedicated
    action endpoints. The status field is read-only in TicketResponse.

Priority levels:
    low | medium | high | urgent
    Default: medium (set by DB server_default).

Categories:
    academic | behavioral | attendance | fee | transport | general
    Optional on create — can be set or updated later.

Multi-tenancy:
    school_id is always sourced from the verified JWT — never from
    any request body. created_by is always sourced from the JWT.
    assigned_to is set via AssignTicketRequest by admin/staff only.
"""

from __future__ import annotations

import datetime as dt
from uuid import UUID

from pydantic import Field, field_validator

from app.modules.finance.schemas.base import BaseSchema, PaginatedResponse
from app.modules.communication.constants import (
    ALLOWED_STATUSES,
    ALLOWED_TICKET_PRIORITIES,
    ALLOWED_CATEGORIES,
)


# ══════════════════════════════════════════════════════════════════════════════
# Request schemas
# ══════════════════════════════════════════════════════════════════════════════

class TicketCreate(BaseSchema):
    """
    Body for POST /tickets

    Creates a new ticket in 'open' state.
    school_id and created_by are always sourced from the verified JWT —
    never from this body.
    """

    title: str = Field(
        ...,
        min_length=5,
        max_length=255,
        description="Brief summary of the issue or query.",
    )
    description: str | None = Field(
        None,
        description="Detailed description of the ticket. Optional but recommended.",
    )
    student_id: int | None = Field(
        None,
        description=(
            "Optional: student this ticket relates to. "
            "Required for academic, behavioral, attendance, and fee categories."
        ),
    )
    priority: str | None = Field(
        None,
        description=(
            "Ticket priority. Allowed: 'low' | 'medium' | 'high' | 'urgent'. "
            "Defaults to 'medium' if omitted."
        ),
    )
    category: str | None = Field(
        None,
        description=(
            "Ticket category. Allowed: "
            "'academic' | 'behavioral' | 'attendance' | 'fee' | 'transport' | 'general'."
        ),
    )

    @field_validator("priority")
    @classmethod
    def validate_priority(cls, v: str | None) -> str | None:
        if v is not None and v not in ALLOWED_TICKET_PRIORITIES:
            raise ValueError(
                f"priority must be one of {sorted(ALLOWED_TICKET_PRIORITIES)}"
            )
        return v

    @field_validator("category")
    @classmethod
    def validate_category(cls, v: str | None) -> str | None:
        if v is not None and v not in ALLOWED_CATEGORIES:
            raise ValueError(
                f"category must be one of {sorted(ALLOWED_CATEGORIES)}"
            )
        return v


class TicketUpdate(BaseSchema):
    """
    Body for PATCH /tickets/{ticket_id}

    All fields optional — only provided fields are updated.
    Status and assignment changes use dedicated action endpoints
    (ChangeTicketStatusRequest, AssignTicketRequest) for auditability.
    """

    title: str | None = Field(
        None,
        min_length=5,
        max_length=255,
        description="Updated ticket title.",
    )
    description: str | None = Field(
        None,
        description="Updated detailed description.",
    )
    priority: str | None = Field(
        None,
        description=f"Updated priority. Allowed: {sorted(ALLOWED_TICKET_PRIORITIES)}.",
    )
    category: str | None = Field(
        None,
        description=f"Updated category. Allowed: {sorted(ALLOWED_CATEGORIES)}.",
    )

    @field_validator("priority")
    @classmethod
    def validate_priority(cls, v: str | None) -> str | None:
        if v is not None and v not in ALLOWED_TICKET_PRIORITIES:
            raise ValueError(
                f"priority must be one of {sorted(ALLOWED_TICKET_PRIORITIES)}"
            )
        return v

    @field_validator("category")
    @classmethod
    def validate_category(cls, v: str | None) -> str | None:
        if v is not None and v not in ALLOWED_CATEGORIES:
            raise ValueError(
                f"category must be one of {sorted(ALLOWED_CATEGORIES)}"
            )
        return v


# ══════════════════════════════════════════════════════════════════════════════
# Action schemas
# ══════════════════════════════════════════════════════════════════════════════

class AssignTicketRequest(BaseSchema):
    """
    Body for POST /tickets/{ticket_id}/assign

    Assigns (or reassigns) a ticket to a staff member.
    assigned_to must be a valid profile UUID of a staff/admin user.
    Authorisation (role check) is enforced at the router/service layer.
    """

    assigned_to: str = Field(
        ...,
        description=(
            "UUID of the staff member to assign this ticket to. "
            "Must correspond to an active profile in the same school."
        ),
    )


class ChangeTicketStatusRequest(BaseSchema):
    """
    Body for POST /tickets/{ticket_id}/status

    Drives a lifecycle transition for the ticket.
    Valid transitions are enforced at the service layer.
    Allowed values: 'open' | 'in_progress' | 'waiting_response' | 'resolved' | 'closed'.
    """

    status: str = Field(
        ...,
        description=(
            "Target lifecycle status. "
            f"Allowed: {sorted(ALLOWED_STATUSES)}."
        ),
    )

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: str) -> str:
        if v not in ALLOWED_STATUSES:
            raise ValueError(
                f"status must be one of {sorted(ALLOWED_STATUSES)}"
            )
        return v


# ══════════════════════════════════════════════════════════════════════════════
# Response schemas
# ══════════════════════════════════════════════════════════════════════════════

class TicketResponse(BaseSchema):
    """
    Single ticket object returned by list and detail endpoints.

    created_by and assigned_to are UUID strings referencing profiles.
    status and priority are read-only in this schema — changes go through
    dedicated action endpoints.
    resolved_at and closed_at are populated by the service layer when
    the ticket transitions to 'resolved' or 'closed' respectively.
    """

    id: int
    school_id: int

    # Ticket metadata
    title: str
    description: str | None = None
    category: str | None = None

    # Ownership and assignment
    created_by: UUID           # UUID of creator
    assigned_to: UUID | None = None   # UUID of assignee

    # Optional student reference
    student_id: int | None = None

    # Lifecycle
    status: str
    priority: str

    # Additional timestamps
    resolved_at: dt.datetime | None = None
    closed_at: dt.datetime | None = None

    # Timestamps (from TimestampMixin)
    created_at: dt.datetime
    updated_at: dt.datetime


# ── Convenience type for paginated list endpoints ─────────────────────────────
TicketPage = PaginatedResponse[TicketResponse]


# ══════════════════════════════════════════════════════════════════════════════
# Query schemas
# ══════════════════════════════════════════════════════════════════════════════

class TicketQuery(BaseSchema):
    """
    Query parameters for GET /tickets

    All fields are optional — omitting a field applies no filter for that
    dimension.  status, priority, assigned_to, and student_id narrow the
    result set; limit/offset drive server-side pagination.
    """

    status: str | None = Field(
        None,
        description=(
            f"Filter by lifecycle status. Allowed: {sorted(ALLOWED_STATUSES)}."
        ),
    )
    assigned_to: str | None = Field(
        None,
        description="Filter by assignee UUID (staff/admin profile ID).",
    )
    student_id: int | None = Field(
        None,
        description="Filter tickets linked to this student.",
    )
    priority: str | None = Field(
        None,
        description=(
            f"Filter by priority level. Allowed: {sorted(ALLOWED_TICKET_PRIORITIES)}."
        ),
    )
    limit: int = Field(
        50,
        ge=1,
        le=200,
        description="Maximum number of records to return (1–200). Default: 50.",
    )
    offset: int = Field(
        0,
        ge=0,
        description="Number of records to skip for pagination. Default: 0.",
    )