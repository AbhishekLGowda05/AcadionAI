"""
Communication Module — TicketParticipant Repository
=====================================================

TicketParticipantRepository — add, list, and remove ticket participants

Critical rules:
    - All queries scoped by school_id (multi-tenancy, non-negotiable)
    - No business logic, no permission checks, no external calls
    - Returns ORM instances only — never Pydantic schemas
    - Flush only — service layer owns commit/rollback
    - remove_participant returns bool — service layer decides error handling

Participant uniqueness:
    UNIQUE(ticket_id, user_id) is enforced at the DB level.
    The service layer performs an existence check before calling
    add_participant to surface a clean error rather than relying
    on IntegrityError — matching the pattern in MessageReactionRepository.
"""

from __future__ import annotations

from sqlalchemy import delete, select

from app.modules.communication.models.ticket_participant import TicketParticipant


class TicketParticipantRepository:

    def __init__(self, session) -> None:
        self.session = session

    # ------------------------------------------------------------------
    # Write methods
    # ------------------------------------------------------------------

    async def add_participant(
        self,
        data: dict,
    ) -> TicketParticipant:
        """
        Insert a new participant row for a ticket.

        school_id MUST be present in data — always sourced from JWT
        by the service layer, never from the request body.
        ticket_id MUST be present in data — validated for school
        ownership by the service layer before this method is called.
        user_id MUST be present in data — validated by the service
        layer to confirm the user belongs to the same school.

        Returns the newly created ORM instance after flush and refresh.
        """
        instance = TicketParticipant(**data)
        self.session.add(instance)
        await self.session.flush()
        await self.session.refresh(instance)
        return instance

    async def remove_participant(
        self,
        ticket_id: int,
        user_id: str,
        school_id: int,
    ) -> bool:
        """
        Delete a participant row from a ticket.

        All three columns are included in the WHERE clause:
            - ticket_id  : scopes to the specific ticket
            - user_id    : identifies the participant to remove
            - school_id  : tenant isolation (non-negotiable)

        Returns True if a row was deleted, False if the participant
        did not exist. The service layer decides whether to surface
        a 404 to the caller.
        """
        stmt = delete(TicketParticipant).where(
            TicketParticipant.ticket_id == ticket_id,
            TicketParticipant.user_id == user_id,
            TicketParticipant.school_id == school_id,
        )
        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.rowcount > 0

    # ------------------------------------------------------------------
    # Read methods
    # ------------------------------------------------------------------

    async def get_participants(
        self,
        ticket_id: int,
        school_id: int,
    ) -> list[TicketParticipant]:
        """
        Fetch all participants for a ticket.

        Used by the service layer to resolve who should receive
        notifications when a new message is added to the thread.

        No ordering applied — participant lists are small and the
        service layer sorts by display name if needed.

        school_id is applied directly on the participants table
        (denormalised column) to avoid a JOIN to tickets and keep
        the query minimal.
        """
        stmt = select(TicketParticipant).where(
            TicketParticipant.ticket_id == ticket_id,
            TicketParticipant.school_id == school_id,
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_participant(
        self,
        ticket_id: int,
        user_id: str,
        school_id: int,
    ) -> TicketParticipant | None:
        """
        Fetch a single participant row for a specific user on a ticket.

        Used by the service layer for the existence check before
        calling add_participant — mirrors the SELECT-first pattern
        in MessageReactionRepository.add_or_update_reaction.

        Returns None if the user is not a participant on this ticket.
        """
        stmt = select(TicketParticipant).where(
            TicketParticipant.ticket_id == ticket_id,
            TicketParticipant.user_id == user_id,
            TicketParticipant.school_id == school_id,
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()