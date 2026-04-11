"""
Communication Module — TicketMessage Repository
================================================

TicketMessageRepository — insert and list messages within a ticket thread

Critical rules:
    - All queries scoped by school_id (multi-tenancy, non-negotiable)
    - Messages are append-only — no update or delete methods exposed
    - Ordered by created_at ASC to render thread chronologically
    - No business logic, no permission checks, no external calls
    - Returns ORM instances only — never Pydantic schemas
    - Flush only — service layer owns commit/rollback

Message immutability:
    Ticket messages are an audit trail. Once inserted they must not
    be modified or deleted via the API. This repository intentionally
    exposes no update or delete methods for messages.

Internal notes:
    is_internal is set by the service layer based on the caller's role
    before data reaches this repository. This repository stores whatever
    is_internal value is in data — it performs no role check itself.
"""

from __future__ import annotations

from sqlalchemy import select

from app.modules.communication.models.ticket_message import TicketMessage


class TicketMessageRepository:

    def __init__(self, session) -> None:
        self.session = session

    # ------------------------------------------------------------------
    # Write methods
    # ------------------------------------------------------------------

    async def create_message(
        self,
        data: dict,
    ) -> TicketMessage:
        """
        Insert a new message into a ticket thread.

        school_id MUST be present in data — always sourced from JWT
        by the service layer, never from the request body.
        sender_id MUST be present in data — always sourced from JWT.
        ticket_id MUST be present in data — validated for school
        ownership by the service layer before this method is called.
        is_internal is set by the service layer based on caller role.

        Returns the newly created ORM instance after flush and refresh.
        """
        instance = TicketMessage(**data)
        self.session.add(instance)
        await self.session.flush()
        await self.session.refresh(instance)
        return instance

    # ------------------------------------------------------------------
    # Read methods
    # ------------------------------------------------------------------

    async def get_messages_for_ticket(
        self,
        ticket_id: int,
        school_id: int,
        *,
        include_internal: bool = False,
    ) -> list[TicketMessage]:
        """
        Fetch all messages for a ticket thread, ordered chronologically.

        Ordered by created_at ASC so the thread renders oldest-first,
        matching the natural conversation flow (same as Slack / email).

        include_internal:
            When False (default), internal staff notes are excluded.
            The service layer passes False for non-staff callers so
            ticket creators never see internal notes.
            Pass True when the authenticated user is a staff member.

        school_id scoping is applied via the parent ticket's school_id
        column on the messages table (denormalised for RLS and for
        direct filtering without a JOIN to tickets).
        """
        stmt = (
            select(TicketMessage)
            .where(
                TicketMessage.ticket_id == ticket_id,
                TicketMessage.school_id == school_id,
            )
        )

        if not include_internal:
            stmt = stmt.where(TicketMessage.message_type != "internal_note")

        stmt = stmt.order_by(TicketMessage.created_at.asc())

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_message_by_id(
        self,
        message_id: int,
        ticket_id: int,
        school_id: int,
    ) -> TicketMessage | None:
        """
        Fetch a single message scoped to the ticket and school.

        Used by the service layer to verify message ownership before
        any admin correction workflow that may be introduced in future.
        ticket_id is included in the WHERE clause to prevent fetching
        a message from a different ticket within the same school.
        """
        stmt = select(TicketMessage).where(
            TicketMessage.id == message_id,
            TicketMessage.ticket_id == ticket_id,
            TicketMessage.school_id == school_id,
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()