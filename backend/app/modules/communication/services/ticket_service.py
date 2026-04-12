"""
Communication Module — TicketService
======================================

Business logic for support ticket lifecycle:

    create_ticket          — Generate ticket number, insert row, add creator as participant
    get_ticket             — Fetch single ticket scoped to school, raises 404 on miss
    list_tickets           — Filtered, paginated ticket list
    update_ticket          — Partial update (title, description, priority, category)
    assign_ticket          — Assign/reassign to a staff profile UUID
    change_ticket_status   — Drive lifecycle transitions with timestamp bookkeeping
    add_participant        — Add a user to a ticket thread
    remove_participant     — Remove a user from a ticket thread

Architecture rules enforced here:
    - NEVER write SQL — all DB access via repositories
    - school_id ALWAYS sourced from JWT parameter, NEVER from schema body
    - Services own commit(); repositories only flush()
    - ORM objects NEVER leave this layer — always return Response schemas
    - Business rule violations raise domain exceptions from exceptions.py
    - Ticket number generation delegates to TicketNumberSequence via
      the sequence repository; concurrency safety is handled at DB level
      via FOR UPDATE SKIP LOCKED on the sequence row
"""

from __future__ import annotations

import datetime as dt
from typing import Any
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    DuplicateResourceError,
    InvalidDataError,
    ResourceNotFoundError,
)
from app.core.logging import get_logger
from app.modules.communication.constants import ALLOWED_STATUSES
from app.modules.communication.models.ticket import Ticket
from app.modules.communication.repositories.ticket_participant_repository import (
    TicketParticipantRepository,
)
from app.modules.communication.repositories.ticket_repository import (
    TicketRepository,
)
from app.modules.communication.repositories.ticket_sequence_repository import (
    TicketSequenceRepository,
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
from app.modules.communication.schemas.ticket_participant import (
    AddParticipantRequest,
    ParticipantResponse,
)
from app.modules.finance.schemas.base import PaginatedResponse

logger = get_logger(__name__)

_TICKET_NUMBER_UNIQUE_CONSTRAINT = "uq_tickets_number_per_school"


def _pg_integrity_violation_type(exc: IntegrityError) -> str | None:
    """Return ``'unique'``, ``'foreign_key'``, or None (asyncpg/psycopg2)."""
    orig = getattr(exc, "orig", None)
    if orig is None:
        return None
    code = getattr(orig, "sqlstate", None) or getattr(orig, "pgcode", None)
    if code == "23505":
        return "unique"
    if code == "23503":
        return "foreign_key"
    name = type(orig).__name__
    if "UniqueViolation" in name:
        return "unique"
    if "ForeignKeyViolation" in name:
        return "foreign_key"
    return None


def _pg_constraint_name(exc: IntegrityError) -> str | None:
    orig = getattr(exc, "orig", None)
    if orig is None:
        return None
    return getattr(orig, "constraint_name", None)


# ---------------------------------------------------------------------------
# Status transition guard
# ---------------------------------------------------------------------------
# Maps each status to the set of statuses it may legally transition into.
# The service raises InvalidDataError for any transition not in this map.
_ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "open": {"in_progress", "closed"},
    "in_progress": {"waiting_on_parent", "waiting_on_school", "resolved", "closed"},
    "waiting_on_parent": {"in_progress", "resolved", "closed"},
    "waiting_on_school": {"in_progress", "resolved", "closed"},
    "resolved": {"closed", "open"},
    "closed": set(),  # terminal state
}


def _is_terminal(status: str) -> bool:
    """Return True if the status has no allowed outbound transitions."""
    return not _ALLOWED_TRANSITIONS.get(status, set())


class TicketService:
    """
    Orchestrates all ticket operations for a single school.

    All public methods accept school_id as an explicit parameter sourced
    from the verified JWT — it is never read from any schema body.
    """

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = TicketRepository(session)
        self.participant_repo = TicketParticipantRepository(session)
        self.sequence_repo = TicketSequenceRepository(session)

    async def _commit(self) -> None:
        try:
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            logger.exception(
                "Transaction failed",
                extra={"service": self.__class__.__name__},
            )
            raise

    # ------------------------------------------------------------------
    # Create
    # ------------------------------------------------------------------

    async def create_ticket(
        self,
        data: TicketCreate,
        *,
        school_id: int,
        created_by: str,
        academic_year_id: int | None = None,
    ) -> TicketResponse:
        """
        Create a new ticket in 'open' state.

        Steps:
            1. Generate a concurrency-safe ticket number via the sequence repo.
            2. Insert the ticket row (repo flushes, gives us ticket.id).
            3. Add the creator as a 'creator' participant in the same transaction.
            4. Commit — all three operations succeed or all rollback.

        Args:
            data:             Validated TicketCreate schema.
            school_id:        Tenant key — ALWAYS from JWT.
            created_by:       user_id UUID string — ALWAYS from JWT.
            academic_year_id: Optional active academic year for sequence scoping.

        Returns:
            TicketResponse schema.

        Raises:
            InvalidDataError:       If title is blank or sequence cannot be obtained.
            DuplicateResourceError: If a uniqueness constraint is violated.
        """
        logger.info(
            "Creating ticket",
            extra={
                "school_id": school_id,
                "created_by": created_by,
                "ticket_title": data.title,
            },
        )

        sid = int(school_id)

        if not data.title.strip():
            logger.warning(
                "Ticket create rejected: blank title",
                extra={"school_id": sid, "created_by": created_by},
            )
            raise InvalidDataError(message="title must not be blank.")

        try:
            created_by_uuid = UUID(str(created_by))
        except ValueError:
            raise InvalidDataError(
                message="Invalid creator user id.",
                field_errors={"created_by": "Must be a valid UUID."},
            )

        ok_creator = await self.repo.creator_can_act_in_school(sid, created_by_uuid)
        logger.debug(
            "ticket_create_validate_creator",
            extra={
                "school_id": sid,
                "created_by": str(created_by_uuid),
                "can_act_in_school": ok_creator,
            },
        )
        if not ok_creator:
            logger.warning(
                "Ticket create rejected: creator not in school",
                extra={"school_id": sid, "created_by": str(created_by_uuid)},
            )
            raise InvalidDataError(
                message="Your account is not associated with this school.",
                field_errors={
                    "created_by": (
                        "Must match profile school, guardian link for a student here, "
                        "or admin school access."
                    ),
                },
            )

        if data.student_id is not None:
            ok_st = await self.repo.student_in_school(sid, data.student_id)
            logger.debug(
                "ticket_create_validate_student",
                extra={
                    "school_id": sid,
                    "student_id": data.student_id,
                    "exists_in_school": ok_st,
                },
            )
            if not ok_st:
                logger.warning(
                    "Ticket create rejected: student not in school",
                    extra={"school_id": sid, "student_id": data.student_id},
                )
                raise InvalidDataError(
                    message=(
                        "Student does not exist or is not enrolled in this school."
                    ),
                    field_errors={
                        "student_id": "Student not found for this school.",
                    },
                )

        if academic_year_id is not None:
            ok_ay = await self.repo.academic_year_in_school(sid, academic_year_id)
            logger.debug(
                "ticket_create_validate_academic_year",
                extra={
                    "school_id": sid,
                    "academic_year_id": academic_year_id,
                    "exists_in_school": ok_ay,
                },
            )
            if not ok_ay:
                logger.warning(
                    "Ticket create rejected: academic year not in school",
                    extra={
                        "school_id": sid,
                        "academic_year_id": academic_year_id,
                    },
                )
                raise InvalidDataError(
                    message="Academic year does not exist for this school.",
                    field_errors={
                        "academic_year_id": "Not found for this school.",
                    },
                )

        # ── Step 1: Generate ticket number ───────────────────────────────
        ticket_number = await self.sequence_repo.next_ticket_number(
            school_id=sid,
            academic_year_id=academic_year_id,
        )

        # ── Step 2: Build insert payload ─────────────────────────────────
        payload: dict[str, Any] = {
            **data.model_dump(exclude_none=True),
            "school_id": sid,
            "created_by": created_by_uuid,
            "ticket_number": ticket_number,
            "status": "open",
        }
        if academic_year_id is not None:
            payload["academic_year_id"] = academic_year_id

        try:
            ticket = await self.repo.create_ticket(payload)
        except IntegrityError as exc:
            await self.session.rollback()
            vtype = _pg_integrity_violation_type(exc)
            cname = _pg_constraint_name(exc)
            detail_str = str(getattr(exc, "orig", None) or exc)
            logger.debug(
                "ticket_create_integrity_error",
                extra={
                    "school_id": sid,
                    "ticket_number": ticket_number,
                    "violation_type": vtype,
                    "constraint_name": cname,
                    "detail": detail_str,
                },
            )
            logger.warning(
                "Ticket create failed: integrity constraint",
                extra={
                    "school_id": sid,
                    "created_by": created_by,
                    "ticket_number": ticket_number,
                    "violation_type": vtype,
                    "constraint_name": cname,
                },
            )
            is_ticket_number_dup = vtype == "unique" and (
                cname == _TICKET_NUMBER_UNIQUE_CONSTRAINT
                or _TICKET_NUMBER_UNIQUE_CONSTRAINT in detail_str
            )
            if is_ticket_number_dup:
                raise DuplicateResourceError(
                    resource_type="Ticket",
                    conflicting_field="ticket_number",
                ) from exc
            if vtype == "foreign_key":
                raise InvalidDataError(
                    message=(
                        "Database rejected a foreign key on ticket insert. "
                        "Verify creator, student, academic year, and school references."
                    ),
                    details={"original_error": detail_str},
                ) from exc
            raise InvalidDataError(
                message="Could not create ticket due to a database constraint.",
                details={"original_error": detail_str},
            ) from exc

        # ── Step 3: Add creator as participant ───────────────────────────
        await self.participant_repo.add_participant(
            {
                "school_id": sid,
                "ticket_id": ticket.id,
                "user_id": created_by_uuid,
                "participant_role": "creator",
                "is_active": True,
            }
        )

        # ── Step 4: Commit ───────────────────────────────────────────────
        await self._commit()

        logger.info(
            "Ticket created",
            extra={
                "school_id": sid,
                "ticket_id": ticket.id,
                "ticket_number": ticket_number,
            },
        )
        return TicketResponse.model_validate(ticket)

    # ------------------------------------------------------------------
    # Read — single
    # ------------------------------------------------------------------

    async def get_ticket(
        self,
        ticket_id: int,
        *,
        school_id: int,
        load_messages: bool = False,
        load_participants: bool = False,
    ) -> TicketResponse:
        """
        Fetch a single ticket scoped to the school.

        Args:
            ticket_id:         Primary key of the ticket.
            school_id:         Tenant key — ALWAYS from JWT.
            load_messages:     Eagerly load message collection.
            load_participants: Eagerly load participant collection.

        Returns:
            TicketResponse schema.

        Raises:
            ResourceNotFoundError: If the ticket does not exist for this school.
        """
        logger.info(
            "Fetching ticket",
            extra={"school_id": school_id, "ticket_id": ticket_id},
        )

        sid = int(school_id)
        ticket = await self.repo.get_ticket_by_id(
            ticket_id,
            sid,
            load_messages=load_messages,
            load_participants=load_participants,
        )

        if ticket is None:
            logger.warning(
                "Ticket not found",
                extra={"school_id": sid, "ticket_id": ticket_id},
            )
            raise ResourceNotFoundError(
                resource_type="Ticket",
                resource_id=str(ticket_id),
            )

        return TicketResponse.model_validate(ticket)

    # ------------------------------------------------------------------
    # Read — list
    # ------------------------------------------------------------------

    async def list_tickets(
        self,
        filters: TicketQuery,
        *,
        school_id: int,
    ) -> TicketPage:
        """
        Paginated, filtered list of tickets for a school.

        All filtering and pagination is delegated to the repository and
        its internal query builder (query_builders.py / pagination.py).
        This method does NOT add any additional filtering logic.

        Args:
            filters:   TicketQuery schema with optional status, priority,
                       assigned_to, student_id, limit, offset.
            school_id: Tenant key — ALWAYS from JWT.

        Returns:
            TicketPage with items and pagination metadata.
        """
        logger.info(
            "Listing tickets",
            extra={
                "school_id": school_id,
                "filters": filters.model_dump(exclude_none=True),
            },
        )

        sid = int(school_id)
        tickets = await self.repo.list_tickets(filters, sid)
        items = [TicketResponse.model_validate(t) for t in tickets]
        total = filters.offset + len(tickets)

        logger.info(
            "Tickets listed",
            extra={
                "school_id": sid,
                "count": len(tickets),
                "limit": filters.limit,
                "offset": filters.offset,
            },
        )
        return TicketPage(
            total=total,
            limit=filters.limit,
            offset=filters.offset,
            items=items,
        )

    # ------------------------------------------------------------------
    # Update — partial field update
    # ------------------------------------------------------------------

    async def update_ticket(
        self,
        ticket_id: int,
        data: TicketUpdate,
        *,
        school_id: int,
    ) -> TicketResponse:
        """
        Partial update of mutable ticket fields (title, description,
        priority, category).

        Status transitions must use change_ticket_status().
        Assignment must use assign_ticket().
        Neither field is accepted here to prevent accidental overwrites.

        Args:
            ticket_id: Primary key of the ticket.
            data:      TicketUpdate schema — all fields optional.
            school_id: Tenant key — ALWAYS from JWT.

        Returns:
            TicketResponse schema.

        Raises:
            ResourceNotFoundError: If the ticket does not exist for this school.
            InvalidDataError:      If the ticket is in a terminal state or a text
                                   field is blank.
        """
        updates = data.model_dump(exclude_none=True)

        sid = int(school_id)
        ticket = await self.repo.get_ticket_by_id(ticket_id, sid)

        if ticket is None:
            logger.warning(
                "Ticket not found for update",
                extra={"school_id": sid, "ticket_id": ticket_id},
            )
            raise ResourceNotFoundError(
                resource_type="Ticket",
                resource_id=str(ticket_id),
            )

        if not updates:
            logger.info(
                "No ticket fields to update — returning current state",
                extra={"school_id": sid, "ticket_id": ticket_id},
            )
            return TicketResponse.model_validate(ticket)

        if _is_terminal(ticket.status):
            logger.warning(
                "Ticket update rejected: terminal status",
                extra={
                    "school_id": sid,
                    "ticket_id": ticket_id,
                    "status": ticket.status,
                },
            )
            raise InvalidDataError(
                message=f"Cannot update a ticket in '{ticket.status}' status.",
            )

        if "title" in updates and not updates["title"].strip():
            logger.warning(
                "Ticket update rejected: blank title",
                extra={"school_id": sid, "ticket_id": ticket_id},
            )
            raise InvalidDataError(message="title must not be blank.")

        if "description" in updates and isinstance(updates["description"], str) and not updates["description"].strip():
            logger.warning(
                "Ticket update rejected: blank description",
                extra={"school_id": sid, "ticket_id": ticket_id},
            )
            raise InvalidDataError(message="description must not be blank.")

        logger.info(
            "Updating ticket",
            extra={
                "school_id": sid,
                "ticket_id": ticket_id,
                "fields": list(updates.keys()),
            },
        )

        updated_ticket = await self.repo.update_ticket(ticket_id, sid, updates)

        if updated_ticket is None:
            logger.warning(
                "Ticket update returned no row",
                extra={"school_id": sid, "ticket_id": ticket_id},
            )
            raise ResourceNotFoundError(
                resource_type="Ticket",
                resource_id=str(ticket_id),
            )

        await self._commit()

        logger.info(
            "Ticket updated",
            extra={"school_id": sid, "ticket_id": ticket_id},
        )
        return TicketResponse.model_validate(updated_ticket)

    # ------------------------------------------------------------------
    # Action — assign
    # ------------------------------------------------------------------

    async def assign_ticket(
        self,
        ticket_id: int,
        data: AssignTicketRequest,
        *,
        school_id: int,
    ) -> TicketResponse:
        """
        Assign or reassign a ticket to a staff member.

        The caller is responsible for verifying that assigned_to is a
        valid, active staff/admin profile in this school before calling
        this method (role check at router/dependency level).

        Assigning a ticket automatically advances its status from 'open'
        to 'in_progress' if the ticket is currently 'open'.

        Args:
            ticket_id: Primary key of the ticket.
            data:      AssignTicketRequest schema with assigned_to UUID.
            school_id: Tenant key — ALWAYS from JWT.

        Returns:
            TicketResponse schema.

        Raises:
            ResourceNotFoundError: If the ticket does not exist.
            InvalidDataError:      If the ticket is in a terminal state.
        """
        logger.info(
            "Assigning ticket",
            extra={
                "school_id": school_id,
                "ticket_id": ticket_id,
                "assigned_to": data.assigned_to,
            },
        )

        sid = int(school_id)
        ticket = await self.repo.get_ticket_by_id(ticket_id, sid)
        if ticket is None:
            logger.warning(
                "Ticket not found for assignment",
                extra={"school_id": sid, "ticket_id": ticket_id},
            )
            raise ResourceNotFoundError(
                resource_type="Ticket",
                resource_id=str(ticket_id),
            )

        if _is_terminal(ticket.status):
            logger.warning(
                "Ticket assignment rejected: terminal status",
                extra={
                    "school_id": sid,
                    "ticket_id": ticket_id,
                    "status": ticket.status,
                },
            )
            raise InvalidDataError(
                message=f"Cannot assign a ticket in '{ticket.status}' status.",
            )

        updates: dict[str, Any] = {"assigned_to": data.assigned_to}

        # Auto-advance open → in_progress on first assignment
        if ticket.status == "open":
            updates["status"] = "in_progress"

        updated_ticket = await self.repo.update_ticket(ticket_id, sid, updates)

        if updated_ticket is None:
            logger.warning(
                "Ticket assign update returned no row",
                extra={"school_id": sid, "ticket_id": ticket_id},
            )
            raise ResourceNotFoundError(
                resource_type="Ticket",
                resource_id=str(ticket_id),
            )

        await self._commit()

        logger.info(
            "Ticket assigned",
            extra={
                "school_id": sid,
                "ticket_id": ticket_id,
                "assigned_to": data.assigned_to,
            },
        )
        return TicketResponse.model_validate(updated_ticket)

    # ------------------------------------------------------------------
    # Action — change status
    # ------------------------------------------------------------------

    async def change_ticket_status(
        self,
        ticket_id: int,
        data: ChangeTicketStatusRequest,
        *,
        school_id: int,
        resolved_by: str | None = None,
    ) -> TicketResponse:
        """
        Drive a lifecycle status transition for a ticket.

        Valid transitions are enforced via _ALLOWED_TRANSITIONS.
        Timestamp bookkeeping (resolved_at) is handled here.

        Args:
            ticket_id:   Primary key of the ticket.
            data:        ChangeTicketStatusRequest with target status.
            school_id:   Tenant key — ALWAYS from JWT.
            resolved_by: user_id UUID string from JWT — set when
                         transitioning to 'resolved'.

        Returns:
            TicketResponse schema.

        Raises:
            ResourceNotFoundError: If the ticket does not exist.
            InvalidDataError:      If the transition is not permitted.
        """
        logger.info(
            "Changing ticket status",
            extra={
                "school_id": school_id,
                "ticket_id": ticket_id,
                "target_status": data.status,
            },
        )

        sid = int(school_id)
        ticket = await self.repo.get_ticket_by_id(ticket_id, sid)
        if ticket is None:
            logger.warning(
                "Ticket not found for status change",
                extra={"school_id": sid, "ticket_id": ticket_id},
            )
            raise ResourceNotFoundError(
                resource_type="Ticket",
                resource_id=str(ticket_id),
            )

        current_status = ticket.status
        target_status = data.status

        if target_status == current_status:
            logger.info(
                "Ticket status unchanged",
                extra={
                    "school_id": sid,
                    "ticket_id": ticket_id,
                    "status": target_status,
                },
            )
            return TicketResponse.model_validate(ticket)

        allowed_next = _ALLOWED_TRANSITIONS.get(current_status, set())
        if target_status not in allowed_next:
            logger.warning(
                "Invalid ticket status transition",
                extra={
                    "school_id": sid,
                    "ticket_id": ticket_id,
                    "current_status": current_status,
                    "target_status": target_status,
                    "allowed_next": sorted(allowed_next),
                },
            )
            raise InvalidDataError(
                message=(
                    f"Cannot transition ticket from '{current_status}' to "
                    f"'{target_status}'. "
                    f"Allowed next states: {sorted(allowed_next) or 'none (terminal)'}."
                ),
            )

        now_utc = dt.datetime.now(dt.timezone.utc)
        updates: dict[str, Any] = {"status": target_status}

        if target_status == "resolved":
            updates["resolved_at"] = now_utc
            if resolved_by:
                updates["resolved_by"] = resolved_by

        updated_ticket = await self.repo.update_ticket(ticket_id, sid, updates)

        if updated_ticket is None:
            logger.warning(
                "Ticket status update returned no row",
                extra={"school_id": sid, "ticket_id": ticket_id},
            )
            raise ResourceNotFoundError(
                resource_type="Ticket",
                resource_id=str(ticket_id),
            )

        await self._commit()

        logger.info(
            "Ticket status changed",
            extra={
                "school_id": sid,
                "ticket_id": ticket_id,
                "previous_status": current_status,
                "new_status": target_status,
            },
        )
        return TicketResponse.model_validate(updated_ticket)

    # ------------------------------------------------------------------
    # Participants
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
            - Ticket must not be in a terminal state.
            - Caller cannot add themselves (self-add prevention).
            - User must not already be a participant (SELECT before INSERT
              to surface a clean 409 instead of relying on IntegrityError).

        Args:
            ticket_id: Primary key of the ticket.
            data:      AddParticipantRequest with user_id UUID.
            school_id: Tenant key — ALWAYS from JWT.
            added_by:  user_id UUID of the caller — ALWAYS from JWT.

        Returns:
            ParticipantResponse schema.

        Raises:
            ResourceNotFoundError:  If the ticket does not exist.
            InvalidDataError:       If the ticket is terminal or user adds themselves.
            DuplicateResourceError: If the user is already a participant.
        """
        logger.info(
            "Adding ticket participant",
            extra={
                "school_id": school_id,
                "ticket_id": ticket_id,
                "user_id": data.user_id,
                "added_by": added_by,
            },
        )

        sid = int(school_id)

        if data.user_id == added_by:
            logger.warning(
                "Add participant rejected: self-add",
                extra={"school_id": sid, "ticket_id": ticket_id, "user_id": data.user_id},
            )
            raise InvalidDataError(
                message="Cannot add yourself as a participant.",
            )

        # Validate ticket exists and is school-scoped
        ticket = await self.repo.get_ticket_by_id(ticket_id, sid)
        if ticket is None:
            logger.warning(
                "Ticket not found when adding participant",
                extra={"school_id": sid, "ticket_id": ticket_id},
            )
            raise ResourceNotFoundError(
                resource_type="Ticket",
                resource_id=str(ticket_id),
            )

        if _is_terminal(ticket.status):
            logger.warning(
                "Add participant rejected: terminal ticket",
                extra={
                    "school_id": sid,
                    "ticket_id": ticket_id,
                    "status": ticket.status,
                },
            )
            raise InvalidDataError(
                message=f"Cannot add participants to a ticket in '{ticket.status}' status.",
            )

        # SELECT-first duplicate guard
        existing = await self.participant_repo.get_participant(
            ticket_id, data.user_id, sid
        )
        if existing is not None:
            logger.warning(
                "Duplicate ticket participant",
                extra={
                    "school_id": sid,
                    "ticket_id": ticket_id,
                    "user_id": data.user_id,
                },
            )
            raise DuplicateResourceError(
                resource_type="TicketParticipant",
                conflicting_field="user_id",
            )

        participant = await self.participant_repo.add_participant(
            {
                "school_id": sid,
                "ticket_id": ticket_id,
                "user_id": data.user_id,
                "added_by": added_by,
                "participant_role": "observer",
                "is_active": True,
            }
        )

        await self._commit()

        logger.info(
            "Ticket participant added",
            extra={
                "school_id": sid,
                "ticket_id": ticket_id,
                "user_id": data.user_id,
            },
        )
        return ParticipantResponse.model_validate(participant)

    async def remove_participant(
        self,
        ticket_id: int,
        user_id: str,
        *,
        school_id: int,
    ) -> None:
        """
        Remove a user from a ticket's participant list.

        Args:
            ticket_id: Primary key of the ticket.
            user_id:   UUID of the participant to remove.
            school_id: Tenant key — ALWAYS from JWT.

        Raises:
            ResourceNotFoundError: If the participant row does not exist.
        """
        logger.info(
            "Removing ticket participant",
            extra={
                "school_id": school_id,
                "ticket_id": ticket_id,
                "user_id": user_id,
            },
        )

        sid = int(school_id)
        deleted = await self.participant_repo.remove_participant(
            ticket_id, user_id, sid
        )

        if not deleted:
            logger.warning(
                "Ticket participant not found for removal",
                extra={
                    "school_id": sid,
                    "ticket_id": ticket_id,
                    "user_id": user_id,
                },
            )
            raise ResourceNotFoundError(
                resource_type="TicketParticipant",
                resource_id=user_id,
            )

        await self._commit()

        logger.info(
            "Ticket participant removed",
            extra={
                "school_id": sid,
                "ticket_id": ticket_id,
                "user_id": user_id,
            },
        )

    async def list_participants(
        self,
        ticket_id: int,
        *,
        school_id: int,
    ) -> PaginatedResponse[ParticipantResponse]:
        """
        Fetch all participants for a ticket.

        Args:
            ticket_id: Primary key of the ticket.
            school_id: Tenant key — ALWAYS from JWT.

        Returns:
            PaginatedResponse with participant rows.

        Raises:
            ResourceNotFoundError: If the ticket does not exist.
        """
        logger.info(
            "Listing ticket participants",
            extra={"school_id": school_id, "ticket_id": ticket_id},
        )

        sid = int(school_id)
        # Validate ticket exists
        ticket = await self.repo.get_ticket_by_id(ticket_id, sid)
        if ticket is None:
            logger.warning(
                "Ticket not found when listing participants",
                extra={"school_id": sid, "ticket_id": ticket_id},
            )
            raise ResourceNotFoundError(
                resource_type="Ticket",
                resource_id=str(ticket_id),
            )

        participants = await self.participant_repo.get_participants(
            ticket_id, sid
        )

        items = [ParticipantResponse.model_validate(p) for p in participants]
        n = len(items)

        logger.info(
            "Ticket participants listed",
            extra={
                "school_id": school_id,
                "ticket_id": ticket_id,
                "count": n,
            },
        )
        return PaginatedResponse[ParticipantResponse](
            total=n,
            limit=n,
            offset=0,
            items=items,
        )