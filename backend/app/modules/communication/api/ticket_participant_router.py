"""
Communication Module — Ticket Participant Router
================================================

Endpoints:
    POST   /{ticket_id}/participants
    GET    /{ticket_id}/participants
    DELETE /{ticket_id}/participants/{user_id}

Access rules:
    - POST / DELETE: admin and staff only (role enforced via require_role)
    - GET:           any authenticated user with communication module access

Duplicate participants are handled by the service layer (SELECT-first guard)
which raises DuplicateResourceError (409) before any DB constraint is reached.

school_id, user_id, and role are ALWAYS sourced from the verified JWT.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, status

from app.modules.communication.dependencies import (
    get_comm_staff_user,
    get_comm_user,
    get_ticket_participant_service,
)
from app.modules.communication.schemas.ticket_participant import (
    AddParticipantRequest,
    ParticipantResponse,
)
from app.modules.communication.services.ticket_participant_service import (
    TicketParticipantService,
)

router = APIRouter(tags=["Communication: Ticket Participants"])


# ═══════════════════════════════════════════════════════════════════════════
# ADD PARTICIPANT
# ═══════════════════════════════════════════════════════════════════════════


@router.post(
    "/{ticket_id}/participants",
    response_model=ParticipantResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add a participant to a ticket thread",
)
async def add_ticket_participant(
    ticket_id: int,
    data: AddParticipantRequest,
    current_user: dict[str, Any] = Depends(get_comm_staff_user),
    svc: TicketParticipantService = Depends(get_ticket_participant_service),
) -> ParticipantResponse:
    """Add a user to a ticket's participant list with default role 'observer'.

    Returns 409 if already a participant; 404 if ticket not found.
    school_id and added_by sourced from JWT. Staff, teachers, and admins only.
    """
    return await svc.add_participant(
        ticket_id=ticket_id,
        data=data,
        school_id=current_user["school_id"],
        added_by=current_user["user_id"],
    )


# ═══════════════════════════════════════════════════════════════════════════
# LIST PARTICIPANTS
# ═══════════════════════════════════════════════════════════════════════════


@router.get(
    "/{ticket_id}/participants",
    response_model=list[ParticipantResponse],
    summary="List all participants on a ticket",
)
async def list_ticket_participants(
    ticket_id: int,
    current_user: dict[str, Any] = Depends(get_comm_user),
    svc: TicketParticipantService = Depends(get_ticket_participant_service),
) -> list[ParticipantResponse]:
    """Fetch all participants for a ticket.

    Returns 404 if ticket not found; empty list if ticket exists with no participants.
    Any authenticated user with the communication module enabled.
    """
    return await svc.list_participants(
        ticket_id=ticket_id,
        school_id=current_user["school_id"],
    )


# ═══════════════════════════════════════════════════════════════════════════
# REMOVE PARTICIPANT
# ═══════════════════════════════════════════════════════════════════════════


@router.delete(
    "/{ticket_id}/participants/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    summary="Remove a participant from a ticket thread",
)
async def remove_ticket_participant(
    ticket_id: int,
    user_id: str,
    current_user: dict[str, Any] = Depends(get_comm_staff_user),
    svc: TicketParticipantService = Depends(get_ticket_participant_service),
) -> None:
    """Remove a user from a ticket's participant list.

    Returns 404 if participant not found (treat as confirmed no-op).
    school_id sourced from JWT. Staff, teachers, and admins only.
    """
    await svc.remove_participant(
        ticket_id=ticket_id,
        user_id=user_id,
        school_id=current_user["school_id"],
    )