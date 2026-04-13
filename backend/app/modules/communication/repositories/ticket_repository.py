"""
Communication Module — Ticket Repository
=========================================

TicketRepository — CRUD + filtering for support tickets

Critical rules:
    - All queries scoped by school_id (multi-tenancy, non-negotiable)
    - No business logic, no permission checks, no external calls
    - Returns ORM instances only — never Pydantic schemas
    - Flush only — service layer owns commit/rollback
    - Partial updates only — never blindly overwrite all fields
    - messages and participants loaded via selectinload (never N+1)
    - Filtering delegated to apply_ticket_filters() (query_builders.py)
    - Ordering delegated to apply_ordering() (pagination.py)
    - Pagination delegated to apply_pagination() (pagination.py)
"""

from __future__ import annotations

import uuid

from sqlalchemy import select, text, update
from sqlalchemy.orm import selectinload

from app.modules.communication.models.ticket import Ticket
from app.modules.core.models.academic_year import AcademicYear
from app.modules.core.models.profile import Profile
from app.modules.student_management.models.student import Student
from app.modules.student_management.models.student_contact import StudentContact
from app.modules.communication.repositories.pagination import (
    apply_ordering,
    apply_pagination,
)
from app.modules.communication.repositories.query_builders import (
    apply_ticket_filters,
)


class TicketRepository:

    def __init__(self, session) -> None:
        self.session = session

    # ------------------------------------------------------------------
    # Reference existence (school-scoped; joins match DB relationships)
    # ------------------------------------------------------------------

    async def creator_can_act_in_school(
        self,
        school_id: int,
        user_id: uuid.UUID,
    ) -> bool:
        """
        True if the user may act in this school: home ``profiles.school_id``,
        guardian link via ``student_contacts`` → ``students.school_id``, or
        ``admin_school_access`` (see ``database.txt``).
        """
        stmt_profile = (
            select(Profile.user_id)
            .where(
                Profile.user_id == user_id,
                Profile.school_id == school_id,
            )
            .limit(1)
        )
        rp = await self.session.execute(stmt_profile)
        if rp.scalar_one_or_none() is not None:
            return True

        stmt_guardian = (
            select(StudentContact.id)
            .join(Student, Student.student_id == StudentContact.student_id)
            .where(
                StudentContact.profile_user_id == user_id,
                Student.school_id == school_id,
            )
            .limit(1)
        )
        rg = await self.session.execute(stmt_guardian)
        if rg.scalar_one_or_none() is not None:
            return True

        ra = await self.session.execute(
            text(
                """
                SELECT 1 FROM public.admin_school_access
                WHERE user_id = :uid AND school_id = :sid
                LIMIT 1
                """
            ),
            {"uid": user_id, "sid": school_id},
        )
        return ra.first() is not None

    async def student_in_school(
        self,
        school_id: int,
        student_id: int,
    ) -> bool:
        """``students.school_id`` is the tenant key on ``students`` (``database.txt``)."""
        stmt = (
            select(Student.student_id)
            .where(
                Student.student_id == student_id,
                Student.school_id == school_id,
            )
            .limit(1)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none() is not None

    async def academic_year_in_school(
        self,
        school_id: int,
        academic_year_id: int,
    ) -> bool:
        stmt = (
            select(AcademicYear.id)
            .where(
                AcademicYear.id == academic_year_id,
                AcademicYear.school_id == school_id,
            )
            .limit(1)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none() is not None

    # ------------------------------------------------------------------
    # Write methods
    # ------------------------------------------------------------------

    async def create_ticket(
        self,
        data: dict,
    ) -> Ticket:
        """
        Insert a new ticket row.

        school_id MUST be present in data — always sourced from JWT
        by the service layer, never from the request body.
        created_by MUST be present in data — always sourced from JWT.
        ticket_number is assigned by the service layer via
        TicketSequenceRepository before this method is called.
        """
        instance = Ticket(**data)
        self.session.add(instance)
        await self.session.flush()
        await self.session.refresh(instance)
        return instance

    async def update_ticket(
        self,
        ticket_id: int,
        school_id: int,
        data: dict,
    ) -> Ticket | None:
        """
        Partial update — only fields present in data are written.

        Never overwrites fields blindly. The caller (service layer)
        is responsible for passing only the fields that should change.

        Returns the updated ORM instance, or None if the ticket does
        not exist within the given school.
        """
        # Strip keys with None values so unset optional fields are
        # not written over existing DB values
        updates = {k: v for k, v in data.items() if v is not None}

        if not updates:
            # Nothing to write — return current state
            return await self.get_ticket_by_id(ticket_id, school_id)

        stmt = (
            update(Ticket)
            .where(
                Ticket.id == ticket_id,
                Ticket.school_id == school_id,
            )
            .values(**updates)
            .returning(Ticket)
        )
        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.scalar_one_or_none()

    # ------------------------------------------------------------------
    # Read methods
    # ------------------------------------------------------------------

    async def get_ticket_by_id(
        self,
        ticket_id: int,
        school_id: int,
        *,
        load_messages: bool = False,
        load_participants: bool = False,
    ) -> Ticket | None:
        """
        Fetch a single ticket scoped to the school.

        load_messages:
            When True, eagerly loads the messages collection via
            selectinload. Pass True for the ticket detail view.
            Pass False for status checks and update operations.

        load_participants:
            When True, eagerly loads the participants collection via
            selectinload. Pass True when the service layer needs to
            resolve who should receive notifications.
        """
        stmt = select(Ticket).where(
            Ticket.id == ticket_id,
            Ticket.school_id == school_id,
        )

        if load_messages:
            stmt = stmt.options(selectinload(Ticket.messages))

        if load_participants:
            stmt = stmt.options(selectinload(Ticket.participants))

        result = await self.session.execute(stmt)
        # .unique() required when selectinload is active to de-duplicate rows
        # that the LEFT OUTER JOIN from the eager load may produce.
        return result.unique().scalar_one_or_none()

    async def list_tickets(
        self,
        filters,
        school_id: int,
    ) -> list[Ticket]:
        """
        Paginated, filtered list of tickets for a school.

        `filters` is any object exposing the following optional attributes
        (duck-typed — no dependency on any Pydantic schema):

            status        — 'open' | 'in_progress' | 'resolved' | 'closed'
            assigned_to   — UUID of the staff member the ticket is assigned to
            student_id    — narrow to tickets raised for a specific student
            priority      — 'low' | 'normal' | 'high' | 'urgent'
            limit         — page size (integer)
            offset        — number of rows to skip (integer)

        Filtering is fully delegated to apply_ticket_filters().
        Ordering is delegated to apply_ordering() — created_at DESC, id DESC.
        Pagination is delegated to apply_pagination().

        Participants and messages are NOT loaded here — list views
        do not need collections. Use get_ticket_by_id for the detail view.

        No inline filtering, ordering, or pagination in this method.
        Any future filter additions are made once in query_builders.py only.
        """
        stmt = (
            select(Ticket)
            .where(Ticket.school_id == school_id)
        )

        # --- Filtering (centralised in query_builders.py) ---
        stmt = apply_ticket_filters(stmt, filters)

        # --- Ordering (centralised in pagination.py) ---
        stmt = apply_ordering(stmt, Ticket)

        # --- Pagination (centralised in pagination.py) ---
        stmt = apply_pagination(stmt, filters.limit, filters.offset)

        result = await self.session.execute(stmt)
        return list(result.scalars().all())