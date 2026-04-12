"""
Communication Module — TicketSequence Repository
=================================================

TicketSequenceRepository — safe sequential ticket number generation per school

Critical rules:
    - next_ticket_number uses SELECT ... FOR UPDATE to prevent two concurrent
      ticket creations from receiving the same number (serialised via DB lock)
    - Increment is done via SQL expression update — never read-modify-write
      in Python (which would reintroduce the race condition)
    - No business logic, no permission checks, no external calls
    - Returns ORM instances or scalar values only
    - Flush only — service layer owns commit/rollback
    - Sequence row is assumed to exist (created during school setup);
      this repository does NOT auto-create the row

Concurrency design:
    The FOR UPDATE lock on the sequence row serialises concurrent ticket
    creation within a transaction. This mirrors the ReceiptBookSequenceRepository
    pattern in the finance module.

    Caller pattern (service layer):
        1. Call next_ticket_number(school_id, academic_year_id)
           → acquires FOR UPDATE lock, increments, returns formatted number
        2. Insert ticket row with the returned ticket_number
        3. Commit transaction → lock released
"""

from __future__ import annotations

from sqlalchemy import select, update

from app.modules.communication.models.ticket_sequence import TicketNumberSequence


class TicketSequenceRepository:

    def __init__(self, session) -> None:
        self.session = session

    # ------------------------------------------------------------------
    # High-level convenience — used by TicketService
    # ------------------------------------------------------------------

    async def next_ticket_number(
        self,
        school_id: int,
        academic_year_id: int | None = None,
    ) -> str:
        """
        Generate and return the next ticket number for this school.

        Acquires a FOR UPDATE row lock, atomically increments last_sequence,
        and returns a formatted string like 'TCK-0042'.

        Args:
            school_id:        Tenant key.
            academic_year_id: Optional — used to scope the sequence row.
                              When None, falls back to any sequence for this school.

        Returns:
            Formatted ticket number string, e.g. 'TCK-0001'.

        Raises:
            InvalidDataError: If no sequence row exists for this school/year.
            RuntimeError:     If the sequence row disappears between lock and update
                              (fatal data integrity problem).
        """
        from app.core.exceptions import InvalidDataError

        # ── Step 1: Lock the sequence row ─────────────────────────────
        # with_for_update(of=TicketNumberSequence) scopes the FOR UPDATE lock
        # to only the ticket_number_sequences table. Without `of=`, SQLAlchemy
        # emits a bare FOR UPDATE which PostgreSQL refuses when the query
        # contains a LEFT OUTER JOIN (from the academic_year relationship),
        # raising: "FOR UPDATE cannot be applied to the nullable side of an
        # outer join".
        stmt = select(TicketNumberSequence).where(
            TicketNumberSequence.school_id == school_id
        )
        if academic_year_id is not None:
            stmt = stmt.where(
                TicketNumberSequence.academic_year_id == academic_year_id
            )
        stmt = stmt.with_for_update(of=TicketNumberSequence)

        result = await self.session.execute(stmt)
        seq_row = result.scalar_one_or_none()

        if seq_row is None:
            raise InvalidDataError(
                message=(
                    f"No ticket sequence found for school_id={school_id}"
                    + (
                        f", academic_year_id={academic_year_id}"
                        if academic_year_id is not None
                        else ""
                    )
                    + ". Ensure the sequence row is created during school setup."
                )
            )

        prefix = seq_row.prefix or "TCK"

        # ── Step 2: Atomically increment via SQL expression ───────────
        update_stmt = (
            update(TicketNumberSequence)
            .where(TicketNumberSequence.id == seq_row.id)
            .values(last_sequence=TicketNumberSequence.last_sequence + 1)
            .returning(TicketNumberSequence.last_sequence)
        )
        update_result = await self.session.execute(update_stmt)
        await self.session.flush()

        new_value = update_result.scalar_one_or_none()
        if new_value is None:
            raise RuntimeError(
                f"TicketNumberSequence row id={seq_row.id} (school_id={school_id}) "
                "disappeared between lock acquisition and increment. "
                "This indicates a data integrity problem — investigate immediately."
            )

        return f"{prefix}-{new_value:04d}"

    # ------------------------------------------------------------------
    # Low-level locking read (kept for direct use / diagnostics)
    # ------------------------------------------------------------------

    async def get_sequence_for_update(
        self,
        school_id: int,
        academic_year_id: int | None = None,
    ) -> TicketNumberSequence | None:
        """
        Fetch the sequence row for a school with a FOR UPDATE lock.

        The lock is held until the surrounding transaction commits or
        rolls back. Returns None if no row exists — the caller MUST
        treat that as a fatal configuration error.
        """
        stmt = select(TicketNumberSequence).where(
            TicketNumberSequence.school_id == school_id
        )
        if academic_year_id is not None:
            stmt = stmt.where(
                TicketNumberSequence.academic_year_id == academic_year_id
            )
        # with_for_update(of=TicketNumberSequence) scopes the lock to only the
        # ticket_number_sequences table, avoiding the PostgreSQL error:
        # "FOR UPDATE cannot be applied to the nullable side of an outer join".
        stmt = stmt.with_for_update(of=TicketNumberSequence)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    # ------------------------------------------------------------------
    # Non-locking read (diagnostics / admin)
    # ------------------------------------------------------------------

    async def get_sequence(
        self,
        school_id: int,
        academic_year_id: int | None = None,
    ) -> TicketNumberSequence | None:
        """
        Fetch the current sequence row without acquiring a lock.

        DO NOT use this before increment_sequence — it is unsafe for
        the ticket creation flow. Use next_ticket_number() instead.
        """
        stmt = select(TicketNumberSequence).where(
            TicketNumberSequence.school_id == school_id
        )
        if academic_year_id is not None:
            stmt = stmt.where(
                TicketNumberSequence.academic_year_id == academic_year_id
            )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()