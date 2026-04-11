"""
Communication Module — TicketMessage Schemas
=============================================

TicketMessageCreate   — Body for POST /tickets/{id}/messages
TicketMessageResponse — Single message returned by GET endpoints
TicketMessagePage     — Paginated list alias

Message immutability:
    Ticket messages are append-only. There is no update endpoint.
    Once sent, a message cannot be edited or deleted — this preserves
    the integrity of the ticket audit trail.

Attachments:
    attachment_urls must reference pre-uploaded Cloudflare R2 URLs.
    Files must be uploaded to R2 before sending the message.
    An empty list is valid — it is equivalent to no attachments.

Multi-tenancy:
    school_id is always sourced from the verified JWT — never from
    any request body. sender_id is always sourced from the JWT.
    ticket_id is supplied in the request body (or path param) and
    validated by the service layer for school ownership before insert.

Internal notes:
    is_internal is not exposed on TicketMessageCreate — it is set by
    the service layer based on the authenticated user's role.
    Internal notes are visible only to staff, not to ticket creators.
"""

from __future__ import annotations

import datetime as dt

from pydantic import Field

from app.modules.finance.schemas.base import BaseSchema, PaginatedResponse


# ══════════════════════════════════════════════════════════════════════════════
# Request schemas
# ══════════════════════════════════════════════════════════════════════════════

class TicketMessageCreate(BaseSchema):
    """
    Body for POST /tickets/{ticket_id}/messages

    Adds a new message to an existing ticket thread.
    sender_id and school_id are always sourced from the verified JWT —
    never from this body.
    ticket_id may be provided in the body for internal service calls,
    or derived from the path parameter at the router layer.
    """

    ticket_id: int = Field(
        ...,
        description=(
            "ID of the ticket this message belongs to. "
            "The service layer validates that the ticket exists and belongs "
            "to the authenticated user's school before inserting."
        ),
    )
    message: str = Field(
        ...,
        min_length=1,
        max_length=5000,
        description="Message content (plain text or markdown). Cannot be empty.",
    )
    attachment_urls: list[str] | None = Field(
        None,
        description=(
            "Optional array of Cloudflare R2 URLs for attachments. "
            "Files must be uploaded to R2 before sending this message. "
            "NULL and empty list are both treated as no attachments."
        ),
    )


# ══════════════════════════════════════════════════════════════════════════════
# Response schemas
# ══════════════════════════════════════════════════════════════════════════════

class TicketMessageResponse(BaseSchema):
    """
    Single ticket message returned by the thread listing endpoint.

    sender_id is the UUID of the user who sent the message.
    is_internal is included in the response so the frontend can
    render internal staff notes with a distinct visual style.
    Internal notes are filtered out for non-staff callers at the
    service layer before this schema is populated.

    edited_at is NULL for messages that have never been edited.
    Messages are append-only via the API — edited_at is reserved for
    future admin correction workflows.
    """

    id: int
    ticket_id: int
    sender_id: str | None = None      # UUID; NULL for system-generated messages

    # Content
    message: str
    attachment_urls: list[str] | None = None

    # Status flags
    is_internal: bool
    is_read: bool

    # Timestamps
    created_at: dt.datetime
    edited_at: dt.datetime | None = None


# ── Convenience type for paginated thread endpoints ───────────────────────────
TicketMessagePage = PaginatedResponse[TicketMessageResponse]