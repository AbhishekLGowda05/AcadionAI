"""
Communication Module — Ticket Router
======================================

Endpoints:
    POST   /
    GET    /
    GET    /{ticket_id}
    PATCH  /{ticket_id}
    POST   /{ticket_id}/assign
    POST   /{ticket_id}/status

Lifecycle:
    open → in_progress → waiting_on_parent | waiting_on_school → resolved → closed
    Status transitions and assignment are driven by dedicated action endpoints.
    Transition guard logic lives entirely in the service layer.

Access rules:
    - create → any authenticated user with communication module enabled
    - list, get → any authenticated user with communication module enabled
    - update, assign, status → staff/admin only (require_role enforced here)

school_id, user_id, and role are ALWAYS sourced from the verified JWT.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, status

from app.dependencies.pagination import get_pagination_params
from app.modules.communication.dependencies import (
    get_comm_staff_user,
    get_comm_user,
    get_ticket_service,
)
from app.modules.communication.schemas.ticket import (
    AssignTicketRequest,
    ChangeTicketStatusRequest,
    TicketCreate,
    TicketPage,
    TicketQuery,
    TicketResponse,
    TicketUpdate,
)
from app.modules.communication.services.ticket_service import TicketService

router = APIRouter(tags=["Communication: Tickets"])


# ═══════════════════════════════════════════════════════════════════════════
# CREATE
# ═══════════════════════════════════════════════════════════════════════════


@router.post(
    "",
    response_model=TicketResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new support ticket",
)
async def create_ticket(
    data: TicketCreate,
    academic_year_id: int | None = Query(
        default=None,
        description=(
            "Optional: active academic year ID for ticket number scoping. "
            "If omitted, the sequence runs without year scoping."
        ),
    ),
    current_user: dict[str, Any] = Depends(get_comm_user),
    svc: TicketService = Depends(get_ticket_service),
) -> TicketResponse:
    """Create a new ticket in 'open' state.

    Creator auto-added as 'creator' participant in the same transaction.
    Ticket number generated via concurrency-safe DB sequence. school_id and created_by sourced from JWT.
    Any authenticated user with the communication module enabled.
    """
    return await svc.create_ticket(
        data=data,
        school_id=current_user["school_id"],
        created_by=current_user["user_id"],
        academic_year_id=academic_year_id,
    )


# ═══════════════════════════════════════════════════════════════════════════
# LIST
# ═══════════════════════════════════════════════════════════════════════════


@router.get(
    "",
    response_model=TicketPage,
    summary="List tickets with optional filters and pagination",
)
async def list_tickets(
    status_filter: str | None = Query(
        default=None,
        alias="status",
        description="Filter by lifecycle status (open, in_progress, resolved, closed, …).",
    ),
    assigned_to: str | None = Query(
        default=None,
        description="Filter by assignee UUID (staff/admin profile ID).",
    ),
    student_id: int | None = Query(
        default=None,
        description="Filter tickets linked to this student.",
    ),
    priority: str | None = Query(
        default=None,
        description="Filter by priority level (low, medium, high, urgent).",
    ),
    pagination: dict = Depends(get_pagination_params),
    current_user: dict[str, Any] = Depends(get_comm_user),
    svc: TicketService = Depends(get_ticket_service),
) -> TicketPage:
    """Return a paginated, filtered list of tickets scoped to the school.

    All filters are optional. Results always scoped to school_id from JWT.
    Any authenticated user with the communication module enabled.
    """
    filters = TicketQuery(
        status=status_filter,
        assigned_to=assigned_to,
        student_id=student_id,
        priority=priority,
        limit=pagination["limit"],
        offset=pagination["offset"],
    )
    return await svc.list_tickets(
        filters=filters,
        school_id=current_user["school_id"],
    )


# ═══════════════════════════════════════════════════════════════════════════
# GET SINGLE
# ═══════════════════════════════════════════════════════════════════════════


@router.get(
    "/{ticket_id}",
    response_model=TicketResponse,
    summary="Get a single ticket by ID",
)
async def get_ticket(
    ticket_id: int,
    current_user: dict[str, Any] = Depends(get_comm_user),
    svc: TicketService = Depends(get_ticket_service),
) -> TicketResponse:
    """Fetch a single ticket validated against the authenticated user's school.

    Returns 404 if ticket not found or belongs to a different school (cross-tenant safe).
    Any authenticated user with the communication module enabled.
    """
    return await svc.get_ticket(
        ticket_id=ticket_id,
        school_id=current_user["school_id"],
    )


# ═══════════════════════════════════════════════════════════════════════════
# UPDATE
# ═══════════════════════════════════════════════════════════════════════════


@router.patch(
    "/{ticket_id}",
    response_model=TicketResponse,
    summary="Partial update of a ticket (title, description, priority, category)",
)
async def update_ticket(
    ticket_id: int,
    data: TicketUpdate,
    current_user: dict[str, Any] = Depends(get_comm_staff_user),
    svc: TicketService = Depends(get_ticket_service),
) -> TicketResponse:
    """Partial update of mutable ticket fields (title, description, priority, category).

    Only fields present in the request body are written.
    Status → POST /{id}/status. Assignment → POST /{id}/assign.
    Closed tickets cannot be updated. Staff, teachers, and admins only.
    """
    return await svc.update_ticket(
        ticket_id=ticket_id,
        data=data,
        school_id=current_user["school_id"],
    )


# ═══════════════════════════════════════════════════════════════════════════
# ACTION — ASSIGN
# ═══════════════════════════════════════════════════════════════════════════


@router.post(
    "/{ticket_id}/assign",
    response_model=TicketResponse,
    summary="Assign or reassign a ticket to a staff member",
)
async def assign_ticket(
    ticket_id: int,
    data: AssignTicketRequest,
    current_user: dict[str, Any] = Depends(get_comm_staff_user),
    svc: TicketService = Depends(get_ticket_service),
) -> TicketResponse:
    """Assign or reassign a ticket to a staff member.

    Assigning an 'open' ticket auto-advances its status to 'in_progress'.
    Returns 422 for terminal-state tickets. Staff, teachers, and admins only.
    """
    return await svc.assign_ticket(
        ticket_id=ticket_id,
        data=data,
        school_id=current_user["school_id"],
    )


# ═══════════════════════════════════════════════════════════════════════════
# ACTION — CHANGE STATUS
# ═══════════════════════════════════════════════════════════════════════════


@router.post(
    "/{ticket_id}/status",
    response_model=TicketResponse,
    summary="Drive a lifecycle status transition for a ticket",
)
async def change_ticket_status(
    ticket_id: int,
    data: ChangeTicketStatusRequest,
    current_user: dict[str, Any] = Depends(get_comm_staff_user),
    svc: TicketService = Depends(get_ticket_service),
) -> TicketResponse:
    """Drive a lifecycle status transition for a ticket.

    Service enforces valid transitions via an explicit map; invalid transitions return 422.
    Transitioning to 'resolved' auto-records resolved_at and resolved_by from JWT.

    Transitions:
        open            → in_progress, closed
        in_progress     → waiting_on_parent, waiting_on_school, resolved, closed
        waiting_on_*    → in_progress, resolved, closed
        resolved        → closed, open
        closed          → (terminal)

    Staff, teachers, and admins only.
    """
    return await svc.change_ticket_status(
        ticket_id=ticket_id,
        data=data,
        school_id=current_user["school_id"],
        resolved_by=current_user["user_id"],
    )