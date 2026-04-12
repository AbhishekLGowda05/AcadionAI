"""
Communication Module — MessageReaction Schemas
===============================================

ReactionRequest   — Body for POST /announcements/{id}/react
                    (also used internally by the announcement router)
ReactionResponse  — Single reaction row returned by GET endpoints

Allowed emoji set:
    {'👍', '❤️', '😮', '😢', '🎉'}

    The DB enforces only a char_length guard (1–10 chars).
    This schema layer enforces the allowed set so new emoji types
    can be added via code deployment without a DB migration.

Uniqueness:
    UNIQUE(message_id, user_id) is enforced at the DB level.
    To change reaction: the service layer performs an UPDATE on the
    existing row — not delete + insert — to preserve trigger semantics
    for announcements.reaction_count.

school_id in response:
    Included because it is stored on the row (denormalised for RLS).
    Not required on input — always sourced from JWT.
"""

from __future__ import annotations

import datetime as dt
from uuid import UUID

from pydantic import Field, field_validator

from app.modules.finance.schemas.base import BaseSchema
from app.modules.communication.constants import ALLOWED_REACTIONS


# ══════════════════════════════════════════════════════════════════════════════
# Request schemas
# ══════════════════════════════════════════════════════════════════════════════

class ReactionRequest(BaseSchema):
    """
    Body for POST /announcements/{announcement_id}/react

    message_id:
        The announcement being reacted to. Supplied in the request body
        so this schema can also be used stand-alone by internal service
        calls that do not rely on path parameters.

    reaction:
        Emoji from the allowed set. The DB stores free-text (char_length
        1–10); validation of the allowed set is enforced here.

    user_id is always sourced from the verified JWT — NEVER from this body.
    school_id is always sourced from the verified JWT — NEVER from this body.
    """

    message_id: int = Field(
        ...,
        description="ID of the announcement (announcements.id) being reacted to.",
    )
    reaction: str = Field(
        ...,
        description=(
            f"Emoji reaction. Allowed values: {sorted(ALLOWED_REACTIONS)}. "
            "To change reaction: POST again with a different emoji. "
            "The service performs UPDATE — not delete + insert."
        ),
    )

    @field_validator("reaction")
    @classmethod
    def validate_reaction(cls, v: str) -> str:
        if v not in ALLOWED_REACTIONS:
            raise ValueError(
                f"reaction must be one of {sorted(ALLOWED_REACTIONS)}"
            )
        return v


# ══════════════════════════════════════════════════════════════════════════════
# Response schemas
# ══════════════════════════════════════════════════════════════════════════════

class ReactionResponse(BaseSchema):
    """
    Single reaction row returned after a react / un-react action,
    or as part of a reaction breakdown list on an announcement.

    id:         Surrogate PK (BIGSERIAL).
    message_id: The announcement this reaction belongs to.
    user_id:    UUID of the reacting user (from profiles).
    school_id:  Denormalised tenant key stored on the row.
    reaction:   The emoji string stored in the DB.
    created_at: Timestamp when the reaction was first added.
                (Reactions are mutable via UPDATE, so this reflects
                initial creation, not the last emoji change.)
    """

    id: int
    message_id: int
    user_id: UUID     # UUID object returned by DB — serialises to string in JSON
    school_id: int
    reaction: str
    created_at: dt.datetime