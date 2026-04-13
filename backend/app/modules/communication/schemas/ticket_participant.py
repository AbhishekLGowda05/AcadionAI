"""
Communication Module — TicketParticipant Schemas
=================================================

AddParticipantRequest — Body for POST /tickets/{id}/participants
ParticipantResponse   — Single participant row returned by GET endpoints

Multi-tenancy:
    school_id is always sourced from the verified JWT — never from
    any request body. The service layer validates that the ticket
    belongs to the authenticated user's school before inserting.

Participant uniqueness:
    UNIQUE(ticket_id, user_id) is enforced at the DB level.
    Attempting to add an existing participant returns a 409 Conflict
    from the service layer before the DB constraint is reached.
"""

from __future__ import annotations

import datetime as dt
from uuid import UUID

from pydantic import AliasChoices, Field

from app.modules.finance.schemas.base import BaseSchema


# ══════════════════════════════════════════════════════════════════════════════
# Request schemas
# ══════════════════════════════════════════════════════════════════════════════

class AddParticipantRequest(BaseSchema):
    """
    Body for POST /tickets/{ticket_id}/participants

    Adds a user to an existing ticket thread.
    school_id is always sourced from the verified JWT — never from this body.
    ticket_id is derived from the path parameter at the router layer.
    """

    user_id: str = Field(
        ...,
        description=(
            "UUID of the user to add as a participant. "
            "The service layer validates that the user belongs to the same "
            "school as the authenticated caller before inserting."
        ),
    )


# ══════════════════════════════════════════════════════════════════════════════
# Response schemas
# ══════════════════════════════════════════════════════════════════════════════

class ParticipantResponse(BaseSchema):
    """
    Single ticket participant row returned after add or list operations.

    user_id is typed as UUID to match the UUID object returned by the
    ORM model (profiles.user_id is a PostgreSQL UUID column). Pydantic
    will serialise it to a string in the JSON response automatically.
    school_id is denormalised on the row for RLS enforcement.
    created_at reflects when the participant was added to the ticket —
    not when the ticket itself was created.
    """

    id: int
    ticket_id: int
    user_id: UUID       # UUID object from ORM — serialised to string in JSON response
    school_id: int
    created_at: dt.datetime = Field(
        validation_alias=AliasChoices("created_at", "added_at"),
    )