"""
Communication Module — Ticket Message Router
=============================================

Endpoints:
    POST   /{ticket_id}/messages
    GET    /{ticket_id}/messages

Messages are strictly append-only — no update or delete endpoints.

Internal notes (message_type='internal_note') are:
    - Written only by staff/admin roles (derived from JWT role in service)
    - Visible only to staff/admin roles when listing the thread

school_id, user_id, and role are ALWAYS sourced from the verified JWT.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, status

from app.modules.communication.dependencies import (
    get_comm_user,
    get_ticket_message_service,
)
from app.modules.communication.schemas.ticket_message import (
    TicketMessageCreate,
    TicketMessageResponse,
)
from app.modules.communication.services.ticket_message_service import (
    TicketMessageService,
)

router = APIRouter(tags=["Communication: Ticket Messages"])


# ═══════════════════════════════════════════════════════════════════════════
# SEND MESSAGE
# ═══════════════════════════════════════════════════════════════════════════


@router.post(
    "/{ticket_id}/messages",
    response_model=TicketMessageResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Send a message on a ticket thread",
)
async def send_ticket_message(
    ticket_id: int,
    data: TicketMessageCreate,
    current_user: dict[str, Any] = Depends(get_comm_user),
    svc: TicketMessageService = Depends(get_ticket_message_service),
) -> TicketMessageResponse:
    """Append a new message to a ticket thread (append-only; no update or delete).

    Message type (user_message vs internal_note) derived from JWT role in the service.
    school_id, user_id, and role sourced from JWT. Any authenticated user.
    """
    # Enforce ticket_id consistency: path param is authoritative.
    # Build a new schema instance with the path param ticket_id to prevent
    # a body ticket_id from targeting a different ticket.
    payload = TicketMessageCreate(
        ticket_id=ticket_id,
        message=data.message,
        attachment_urls=data.attachment_urls,
    )
    return await svc.send_message(
        data=payload,
        school_id=current_user["school_id"],
        sender_id=current_user["user_id"],
        caller_role=current_user["role"],
    )


# ═══════════════════════════════════════════════════════════════════════════
# LIST MESSAGES
# ═══════════════════════════════════════════════════════════════════════════


@router.get(
    "/{ticket_id}/messages",
    response_model=list[TicketMessageResponse],
    summary="List the message thread for a ticket",
)
async def list_ticket_messages(
    ticket_id: int,
    current_user: dict[str, Any] = Depends(get_comm_user),
    svc: TicketMessageService = Depends(get_ticket_message_service),
) -> list[TicketMessageResponse]:
    """Fetch the chronological message thread for a ticket (oldest first).

    Internal notes included/excluded based on caller's JWT role (service-enforced, not client-controlled).
    Any authenticated user with the communication module enabled.
    """
    return await svc.list_messages(
        ticket_id=ticket_id,
        school_id=current_user["school_id"],
        caller_role=current_user["role"],
        viewer_id=current_user["user_id"],
    )