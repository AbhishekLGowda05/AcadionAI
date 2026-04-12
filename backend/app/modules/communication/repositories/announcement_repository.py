"""
Communication Module — Announcement Repository
===============================================

AnnouncementRepository — CRUD + filtering for announcements

Critical rules:
    - All queries scoped by school_id (multi-tenancy, non-negotiable)
    - No business logic, no permission checks, no external calls
    - Returns ORM instances only — never Pydantic schemas
    - Flush only — service layer owns commit/rollback
    - view_count incremented atomically via SQL expression
    - Filtering delegated to apply_announcement_filters() (query_builders.py)
    - Ordering delegated to apply_ordering() (pagination.py)
    - Pagination delegated to apply_pagination() (pagination.py)
"""

from __future__ import annotations

from sqlalchemy import select, update
from sqlalchemy.orm import selectinload

from app.modules.communication.models.announcement import Announcement
from app.modules.communication.repositories.pagination import (
    apply_ordering,
    apply_pagination,
)
from app.modules.communication.repositories.query_builders import (
    apply_announcement_filters,
)


class AnnouncementRepository:

    def __init__(self, session) -> None:
        self.session = session

    # ------------------------------------------------------------------
    # Write methods
    # ------------------------------------------------------------------

    async def create_announcement(
        self,
        data: dict,
    ) -> Announcement:
        """
        Insert a new announcement row.

        school_id MUST be present in data — always sourced from JWT
        by the service layer, never from request body.
        """
        instance = Announcement(**data)
        self.session.add(instance)
        await self.session.flush()
        await self.session.refresh(instance)
        return instance

    async def update_announcement(
        self,
        announcement_id: int,
        school_id: int,
        updates: dict,
    ) -> Announcement:
        """
        Apply a partial update to an announcement and return the refreshed instance.

        Only fields present in `updates` are written.
        school_id scoping is enforced in the WHERE clause — non-negotiable.
        Caller owns commit — this method only flushes.
        """
        stmt = (
            update(Announcement)
            .where(
                Announcement.id == announcement_id,
                Announcement.school_id == school_id,
            )
            .values(**updates)
            .returning(Announcement)
        )
        result = await self.session.execute(stmt)
        await self.session.flush()
        instance = result.scalar_one()
        await self.session.refresh(instance)
        return instance

    async def increment_view_count(
        self,
        announcement_id: int,
        school_id: int,
    ) -> None:
        """
        Atomically increment view_count by 1.

        Uses a SQL expression update to avoid read-modify-write
        race conditions under concurrent viewers.
        view_count is approximate (non-deduplicated) — this is intentional.
        """
        stmt = (
            update(Announcement)
            .where(
                Announcement.id == announcement_id,
                Announcement.school_id == school_id,
            )
            .values(view_count=Announcement.view_count + 1)
        )
        await self.session.execute(stmt)
        await self.session.flush()

    # ------------------------------------------------------------------
    # Read methods
    # ------------------------------------------------------------------

    async def get_announcement_by_id(
        self,
        announcement_id: int,
        school_id: int,
        *,
        load_reactions: bool = False,
    ) -> Announcement | None:
        """
        Fetch a single announcement scoped to the school.

        load_reactions:
            When True, eagerly loads the reactions collection using
            selectinload to avoid N+1 on the detail view.
            Pass False for list views where reactions are not needed.
        """
        stmt = select(Announcement).where(
            Announcement.id == announcement_id,
            Announcement.school_id == school_id,
        )

        if load_reactions:
            stmt = stmt.options(
                selectinload(Announcement.reactions)
            )

        result = await self.session.execute(stmt)
        # .unique() required when selectinload is used to de-duplicate rows
        # that the LEFT OUTER JOIN from the eager load may produce.
        return result.unique().scalar_one_or_none()

    async def list_announcements(
        self,
        filters,
        school_id: int,
    ) -> list[Announcement]:
        """
        Paginated, filtered list of announcements for a school.

        `filters` is any object exposing the following optional attributes
        (duck-typed — no dependency on any Pydantic schema):

            class_id          — narrow to a specific class
            target_audience   — 'all' | 'students' | 'parents' | 'teachers' | 'staff'
            priority          — 'low' | 'normal' | 'high' | 'urgent'
            academic_year_id  — scope to an academic year
            limit             — page size (integer)
            offset            — number of rows to skip (integer)

        Filtering is fully delegated to apply_announcement_filters().
        Ordering is delegated to apply_ordering() — created_at DESC, id DESC.
        Pagination is delegated to apply_pagination().

        No inline filtering, ordering, or pagination in this method.
        Any future filter additions are made once in query_builders.py only.
        """
        stmt = (
            select(Announcement)
            .where(Announcement.school_id == school_id)
        )

        # --- Filtering (centralised in query_builders.py) ---
        stmt = apply_announcement_filters(stmt, filters)

        # --- Ordering (centralised in pagination.py) ---
        stmt = apply_ordering(stmt, Announcement)

        # --- Pagination (centralised in pagination.py) ---
        stmt = apply_pagination(stmt, filters.limit, filters.offset)

        result = await self.session.execute(stmt)
        return list(result.scalars().all())