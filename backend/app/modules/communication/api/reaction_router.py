"""
Communication Module — Reaction Router
======================================

Endpoints:
    POST   /{announcement_id}/reactions
    DELETE /{announcement_id}/reactions
    GET    /{announcement_id}/reactions

Upsert semantics:
    POST with an emoji the user already has → UPDATE in place (emoji change).
    POST with the same emoji → no-op at DB level, row returned unchanged.
    DELETE → removes the user's reaction row; 404 if none exists.

school_id and user_id are ALWAYS sourced from the verified JWT.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, status

from app.modules.communication.dependencies import (
    get_comm_user,
    get_message_reaction_service,
)
from app.modules.communication.schemas.announcement import ReactToAnnouncementRequest
from app.modules.communication.schemas.message_reaction import ReactionResponse
from app.modules.communication.services.message_reaction_service import (
    MessageReactionService,
)

router = APIRouter(tags=["Communication: Reactions"])


# ═══════════════════════════════════════════════════════════════════════════
# ADD / CHANGE REACTION
# ═══════════════════════════════════════════════════════════════════════════


@router.post(
    "/{announcement_id}/reactions",
    response_model=ReactionResponse,
    status_code=status.HTTP_200_OK,
    summary="Add or change a reaction on an announcement",
)
async def add_or_change_reaction(
    announcement_id: int,
    data: ReactToAnnouncementRequest,
    current_user: dict[str, Any] = Depends(get_comm_user),
    svc: MessageReactionService = Depends(get_message_reaction_service),
) -> ReactionResponse:
    """Add or change a reaction on an announcement (upsert semantics).

    Different emoji than existing → UPDATE in place (no double-count on reaction_count).
    Same emoji as existing → no-op; row returned unchanged.
    user_id and school_id sourced from JWT. Any authenticated user.
    """
    return await svc.add_reaction(
        announcement_id=announcement_id,
        reaction=data.reaction,
        user_id=current_user["user_id"],
        school_id=current_user["school_id"],
    )


# ═══════════════════════════════════════════════════════════════════════════
# REMOVE REACTION
# ═══════════════════════════════════════════════════════════════════════════


@router.delete(
    "/{announcement_id}/reactions",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    summary="Remove the authenticated user's reaction from an announcement",
)
async def remove_reaction(
    announcement_id: int,
    current_user: dict[str, Any] = Depends(get_comm_user),
    svc: MessageReactionService = Depends(get_message_reaction_service),
) -> None:
    """Remove the authenticated user's reaction from an announcement.

    Returns 404 if the user has no reaction on this announcement.
    user_id and school_id sourced from JWT. Any authenticated user.
    """
    await svc.remove_reaction(
        announcement_id=announcement_id,
        user_id=current_user["user_id"],
        school_id=current_user["school_id"],
    )


# ═══════════════════════════════════════════════════════════════════════════
# LIST REACTIONS
# ═══════════════════════════════════════════════════════════════════════════


@router.get(
    "/{announcement_id}/reactions",
    response_model=list[ReactionResponse],
    summary="List all reactions for an announcement",
)
async def get_reactions(
    announcement_id: int,
    current_user: dict[str, Any] = Depends(get_comm_user),
    svc: MessageReactionService = Depends(get_message_reaction_service),
) -> list[ReactionResponse]:
    """Return all reactions for an announcement.

    Validates announcement ownership to prevent cross-tenant enumeration.
    Any authenticated user with the communication module enabled.
    """
    return await svc.get_reactions(
        announcement_id=announcement_id,
        school_id=current_user["school_id"],
    )