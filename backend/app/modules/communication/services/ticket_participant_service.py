"""
Communication Module — TicketParticipantService
=================================================

Business logic for ticket participant management.

    add_participant    — Add a user to a ticket thread (duplicate-safe)
    remove_participant — Remove a user from a ticket thread
    list_participants  — Fetch all participants for a ticket

Architecture rules enforced here:
    - NEVER write SQL — all DB access via repositories
    - school_id ALWAYS sourced from JWT parameter, NEVER from schema body
    - added_by ALWAYS sourced from JWT parameter, NEVER from schema body
    - Services own commit(); repositories only flush()
    - ORM objects NEVER leave this layer — always return Response schemas
    - Business rule violations raise domain exceptions from exceptions.py
    - Duplicate detection uses SELECT-first pattern (clean 409 over IntegrityError)
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    DuplicateResourceError,
    ResourceNotFoundError,
)
from app.core.logging import get_logger
from app.modules.communication.repositories.ticket_participant_repository import (
    TicketParticipantRepository,
)
from app.modules.communication.repositories.ticket_repository import (
    TicketRepository,
)
from app.modules.communication.schemas.ticket_participant import (
    AddParticipantRequest,
    ParticipantResponse,
)

logger = get_logger(__name__)


class TicketParticipantService:
    """
    Orchestrates all ticket participant operations for a single school.

    All public methods accept school_id as an explicit parameter sourced
    from the verified JWT — it is never read from any schema body.
    """

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = TicketParticipantRepository(session)
        self.ticket_repo = TicketRepository(session)

    # ------------------------------------------------------------------
    # Add
    # ------------------------------------------------------------------

    async def add_participant(
        self,
        ticket_id: int,
        data: AddParticipantRequest,
        *,
        school_id: int,
        added_by: str,
    ) -> ParticipantResponse:
        """
        Add a user to a ticket's participant list.

        Guards:
            - Ticket must exist and belong to this school.
            - User must not already be a participant (SELECT before INSERT
              to surface a clean 409 instead of relying on IntegrityError).

        Default participant_role is 'observer' — the caller has no control
        over role assignment via this endpoint.

        Args:
            ticket_id: Primary key of the ticket.
            data:      Validated AddParticipantRequest with user_id UUID.
            school_id: Tenant key — ALWAYS from JWT.
            added_by:  user_id UUID string of the caller — ALWAYS from JWT.

        Returns:
            ParticipantResponse schema.

        Raises:
            ResourceNotFoundError:  If the ticket does not exist for this school.
            DuplicateResourceError: If the user is already a participant on
                                    this ticket.
        """
        logger.info(
            "Adding participant: ticket_id=%s user_id=%s school_id=%s added_by=%s",
            ticket_id,
            data.user_id,
            school_id,
            added_by,
        )

        # ── Validate ticket exists and is school-scoped ───────────────
        ticket = await self.ticket_repo.get_ticket_by_id(ticket_id, school_id)
        if ticket is None:
            logger.warning(
                "Ticket not found when adding participant: ticket_id=%s school_id=%s",
                ticket_id,
                school_id,
            )
            raise ResourceNotFoundError(
                resource_type="Ticket",
                resource_id=str(ticket_id),
            )

        # ── SELECT-first duplicate guard ──────────────────────────────
        existing = await self.repo.get_participant(
            ticket_id, data.user_id, school_id
        )
        if existing is not None:
            logger.warning(
                "Duplicate participant: ticket_id=%s user_id=%s school_id=%s",
                ticket_id,
                data.user_id,
                school_id,
            )
            raise DuplicateResourceError(
                resource_type="TicketParticipant",
                conflicting_field="user_id",
            )

        # ── Insert ────────────────────────────────────────────────────
        participant = await self.repo.add_participant(
            {
                "school_id": school_id,
                "ticket_id": ticket_id,
                "user_id": data.user_id,
                "added_by": added_by,
                "participant_role": "observer",
                "is_active": True,
            }
        )

        # ── Commit ────────────────────────────────────────────────────
        await self.session.commit()

        logger.info(
            "Participant added: ticket_id=%s user_id=%s school_id=%s",
            ticket_id,
            data.user_id,
            school_id,
        )
        return ParticipantResponse.model_validate(participant)

    # ------------------------------------------------------------------
    # Remove
    # ------------------------------------------------------------------

    async def remove_participant(
        self,
        ticket_id: int,
        user_id: str,
        *,
        school_id: int,
    ) -> None:
        """
        Remove a user from a ticket's participant list.

        Delegates existence detection to the repository's DELETE rowcount.
        A False return (rowcount == 0) means the participant did not exist —
        the service surfaces this as a 404.

        Args:
            ticket_id: Primary key of the ticket.
            user_id:   UUID string of the participant to remove.
            school_id: Tenant key — ALWAYS from JWT.

        Raises:
            ResourceNotFoundError: If the participant row does not exist for
                                   this ticket and school combination.
        """
        logger.info(
            "Removing participant: ticket_id=%s user_id=%s school_id=%s",
            ticket_id,
            user_id,
            school_id,
        )

        deleted = await self.repo.remove_participant(
            ticket_id, user_id, school_id
        )

        if not deleted:
            logger.warning(
                "Participant not found for removal: ticket_id=%s user_id=%s school_id=%s",
                ticket_id,
                user_id,
                school_id,
            )
            raise ResourceNotFoundError(
                resource_type="TicketParticipant",
                resource_id=user_id,
            )

        # ── Commit ────────────────────────────────────────────────────
        await self.session.commit()

        logger.info(
            "Participant removed: ticket_id=%s user_id=%s school_id=%s",
            ticket_id,
            user_id,
            school_id,
        )

    # ------------------------------------------------------------------
    # List
    # ------------------------------------------------------------------

    async def list_participants(
        self,
        ticket_id: int,
        *,
        school_id: int,
    ) -> list[ParticipantResponse]:
        """
        Fetch all participants for a ticket.

        Validates ticket existence before querying participants — prevents
        silently returning an empty list for a non-existent or cross-school
        ticket, which would be indistinguishable from a ticket with no
        participants.

        Args:
            ticket_id: Primary key of the ticket.
            school_id: Tenant key — ALWAYS from JWT.

        Returns:
            List of ParticipantResponse schemas. Empty list is valid when
            the ticket exists but has no participants beyond the creator
            (edge case: creator was removed after ticket creation).

        Raises:
            ResourceNotFoundError: If the ticket does not exist for this school.
        """
        logger.info(
            "Listing participants: ticket_id=%s school_id=%s",
            ticket_id,
            school_id,
        )

        # ── Validate ticket exists and is school-scoped ───────────────
        ticket = await self.ticket_repo.get_ticket_by_id(ticket_id, school_id)
        if ticket is None:
            logger.warning(
                "Ticket not found when listing participants: ticket_id=%s school_id=%s",
                ticket_id,
                school_id,
            )
            raise ResourceNotFoundError(
                resource_type="Ticket",
                resource_id=str(ticket_id),
            )

        participants = await self.repo.get_participants(ticket_id, school_id)

        logger.info(
            "Participants listed: ticket_id=%s count=%d school_id=%s",
            ticket_id,
            len(participants),
            school_id,
        )
        return [ParticipantResponse.model_validate(p) for p in participants]