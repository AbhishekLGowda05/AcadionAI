"""Repository for PUC instructional sessions."""

from __future__ import annotations

import datetime as dt
from typing import Any

from sqlalchemy import select, update

from app.modules.puc.models.instructional_session import PucInstructionalSession
from app.modules.puc.repositories.puc_scoped_repository import PucScopedRepository


class PucSessionRepository(PucScopedRepository[PucInstructionalSession]):
    model = PucInstructionalSession
    pk_field = "id"
    default_order_field = "session_date"
    default_order_desc = False

    async def create(self, data: dict[str, Any]) -> PucInstructionalSession:
        return await super().create(
            data,
            resource_type="PucInstructionalSession",
            conflicting_field="offering_id+session_date+period_number",
        )

    async def bulk_create_sessions(
        self,
        items: list[dict[str, Any]],
    ) -> list[PucInstructionalSession]:
        """Batch-create session records. Silently skips duplicates via
        bulk_create which rolls back on IntegrityError — callers must use
        the idempotency pre-check approach instead for large batches.
        """
        return await self.bulk_create(
            items,
            resource_type="PucInstructionalSession",
        )

    async def get_existing_session_keys(
        self,
        school_id: int,
        offering_ids: list[int],
        start_date: dt.date,
        end_date: dt.date,
    ) -> set[tuple[int, dt.date, int | None]]:
        """Return a set of ``(offering_id, session_date, period_number)`` tuples
        for all sessions that already exist within the date range.

        Used for idempotent session generation — callers skip entries whose
        keys are already in the returned set.
        """
        if not offering_ids:
            return set()

        stmt = (
            select(
                PucInstructionalSession.offering_id,
                PucInstructionalSession.session_date,
                PucInstructionalSession.period_number,
            )
            .where(
                PucInstructionalSession.school_id == school_id,
                PucInstructionalSession.offering_id.in_(offering_ids),
                PucInstructionalSession.session_date >= start_date,
                PucInstructionalSession.session_date <= end_date,
            )
        )
        result = await self.session.execute(stmt)
        return {(row[0], row[1], row[2]) for row in result}

    async def get_sessions_for_date(
        self,
        school_id: int,
        offering_ids: list[int],
        session_date: dt.date,
    ) -> list[PucInstructionalSession]:
        """Return all non-cancelled sessions on a given date for the specified
        offerings.  Used by the cascade attendance service.
        """
        if not offering_ids:
            return []

        stmt = (
            select(PucInstructionalSession)
            .where(
                PucInstructionalSession.school_id == school_id,
                PucInstructionalSession.offering_id.in_(offering_ids),
                PucInstructionalSession.session_date == session_date,
                PucInstructionalSession.is_cancelled.is_(False),
            )
            .order_by(
                PucInstructionalSession.offering_id,
                PucInstructionalSession.period_number,
            )
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_sessions_by_offering(
        self,
        school_id: int,
        offering_id: int,
        start_date: dt.date | None = None,
        end_date: dt.date | None = None,
    ) -> list[PucInstructionalSession]:
        """Return sessions for an offering, optionally bounded by date range."""
        stmt = (
            select(PucInstructionalSession)
            .where(
                PucInstructionalSession.school_id == school_id,
                PucInstructionalSession.offering_id == offering_id,
            )
        )
        if start_date is not None:
            stmt = stmt.where(PucInstructionalSession.session_date >= start_date)
        if end_date is not None:
            stmt = stmt.where(PucInstructionalSession.session_date <= end_date)
        stmt = stmt.order_by(
            PucInstructionalSession.session_date,
            PucInstructionalSession.period_number,
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())


    async def cancel_all_on_date(
        self,
        school_id: int,
        target_date: dt.date,
    ) -> int:
        """Set is_cancelled=True for all non-cancelled sessions on target_date.

        Returns the number of rows updated. Does NOT commit — caller owns
        the transaction.
        """
        stmt = (
            update(PucInstructionalSession)
            .where(
                PucInstructionalSession.school_id == school_id,
                PucInstructionalSession.session_date == target_date,
                PucInstructionalSession.is_cancelled.is_(False),
            )
            .values(is_cancelled=True)
        )
        result = await self.session.execute(stmt)
        return result.rowcount


__all__ = ["PucSessionRepository"]
