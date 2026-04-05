"""
Finance Module — Balance Carry-Forward Repository & Service (Gap 15)
======================================================================
Gap 15: Outstanding Balance Carry-Forward Between Academic Years

Repository:  BalanceForwardRepository
Service:     BalanceCarryForwardService

Core operations:
    run_year_end_closing()   — compute outstanding balances, create records
    get_carry_forwards()     — list unbilled carry-forwards for a student
    get_school_summary()     — school-level carry-forward report
    bill_carry_forward()     — Mode B: add as invoice line item

Year-end closing sequence:
    1. Query all students with outstanding invoices in from_year
    2. For each: sum balance_due across all non-cancelled invoices
    3. Create StudentBalanceForward record (UPSERT — idempotent re-run)
    4. commit()

Outstanding report integration:
    Reports service can call get_carry_forwards() and include the amounts
    alongside the current year's outstanding invoices when
    include_carry_forward=True is requested.

Invariants:
    - school_id always from JWT
    - All amounts Decimal, never float
    - Records are never hard-deleted (immutable once created)
    - Idempotent: re-running closing for same year pair is safe (UPSERT)
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.core.logging import get_logger
from app.db.base_repository import BaseRepository
from app.modules.finance.models.balance_forward import StudentBalanceForward

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = get_logger(__name__)

_ZERO = Decimal("0.00")


# ─────────────────────────────────────────────────────────────────────────────
# Repository
# ─────────────────────────────────────────────────────────────────────────────

class BalanceForwardRepository(BaseRepository[StudentBalanceForward]):

    model = StudentBalanceForward
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "created_at"
    default_order_desc = True

    async def get_for_student(
        self,
        student_id: int,
        school_id: int,
        to_year_id: int,
        *,
        include_billed: bool = False,
    ) -> list[StudentBalanceForward]:
        """All carry-forwards for a student in the target year."""
        stmt = select(StudentBalanceForward).where(
            StudentBalanceForward.student_id == student_id,
            StudentBalanceForward.school_id == school_id,
            StudentBalanceForward.to_year_id == to_year_id,
        )
        if not include_billed:
            stmt = stmt.where(StudentBalanceForward.is_billed.is_(False))
        stmt = stmt.order_by(StudentBalanceForward.created_at.desc())
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_unbilled_for_school(
        self,
        school_id: int,
        to_year_id: int,
        offset: int = 0,
        limit: int = 200,
    ) -> list[StudentBalanceForward]:
        """All unbilled carry-forwards for a school in a target year."""
        stmt = (
            select(StudentBalanceForward)
            .where(
                StudentBalanceForward.school_id == school_id,
                StudentBalanceForward.to_year_id == to_year_id,
                StudentBalanceForward.is_billed.is_(False),
            )
            .order_by(StudentBalanceForward.outstanding_amount.desc())
        )
        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_outstanding_students_for_year(
        self,
        school_id: int,
        from_year_id: int,
    ) -> list[dict]:
        """
        Compute outstanding balances per student for a given academic year.

        Returns students who have balance_due > 0 across all non-cancelled
        invoices in from_year. Used by run_year_end_closing().

        Real DB columns used:
            invoices: id, school_id, student_id, academic_year_id,
                      status, balance_due
        """
        result = await self.session.execute(
            text(
                """
                SELECT
                    i.student_id,
                    SUM(i.balance_due)          AS total_outstanding,
                    ARRAY_AGG(i.id ORDER BY i.id ASC) AS invoice_ids
                FROM   invoices i
                WHERE  i.school_id        = :school_id
                  AND  i.academic_year_id = :from_year_id
                  AND  i.status           NOT IN ('cancelled', 'draft')
                  AND  i.balance_due      > 0
                GROUP  BY i.student_id
                HAVING SUM(i.balance_due) > 0
                ORDER  BY total_outstanding DESC
                """
            ),
            {"school_id": school_id, "from_year_id": from_year_id},
        )
        return [
            {
                "student_id": row["student_id"],
                "total_outstanding": Decimal(str(row["total_outstanding"])),
                "invoice_ids": list(row["invoice_ids"]),
            }
            for row in result.mappings().all()
        ]

    async def upsert_carry_forward(
        self,
        school_id: int,
        student_id: int,
        from_year_id: int,
        to_year_id: int,
        outstanding_amount: Decimal,
        source_invoice_ids: list[int],
        created_by: str | None,
    ) -> StudentBalanceForward:
        """
        Insert or update a carry-forward record.
        UPSERT on (school_id, student_id, from_year_id, to_year_id).
        Updates outstanding_amount if re-run (idempotent closing).
        Never overwrites is_billed=TRUE records.
        """
        stmt = (
            pg_insert(StudentBalanceForward)
            .values(
                school_id=school_id,
                student_id=student_id,
                from_year_id=from_year_id,
                to_year_id=to_year_id,
                outstanding_amount=outstanding_amount,
                source_invoice_ids=source_invoice_ids,
                is_billed=False,
                created_by=created_by,
            )
            .on_conflict_do_update(
                index_elements=[
                    "school_id", "student_id", "from_year_id", "to_year_id"
                ],
                set_={
                    "outstanding_amount": outstanding_amount,
                    "source_invoice_ids": source_invoice_ids,
                },
                where=(StudentBalanceForward.is_billed.is_(False)),
            )
            .returning(StudentBalanceForward)
        )
        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.scalar_one()

    async def mark_billed(
        self,
        record_id: int,
        school_id: int,
        invoice_id: int,
    ) -> None:
        """Mark a carry-forward as billed (Mode B)."""
        record = await self.get(record_id, school_id=school_id)
        if record is None:
            return
        record.is_billed = True
        record.billed_invoice_id = invoice_id
        record.billed_at = dt.datetime.now(dt.timezone.utc)
        await self.session.flush()

    async def get_school_summary(
        self,
        school_id: int,
        from_year_id: int,
    ) -> dict:
        """
        Aggregate summary of carry-forwards for a school year-end report.
        """
        result = await self.session.execute(
            text(
                """
                SELECT
                    COUNT(*)                          AS total_students,
                    SUM(outstanding_amount)           AS total_outstanding,
                    SUM(CASE WHEN is_billed THEN 1 ELSE 0 END) AS students_billed,
                    SUM(CASE WHEN is_billed THEN outstanding_amount ELSE 0 END)
                                                      AS amount_billed,
                    SUM(CASE WHEN NOT is_billed THEN outstanding_amount ELSE 0 END)
                                                      AS amount_pending
                FROM student_balance_forward
                WHERE school_id    = :school_id
                  AND from_year_id = :from_year_id
                """
            ),
            {"school_id": school_id, "from_year_id": from_year_id},
        )
        row = result.mappings().one_or_none()
        if row is None:
            return {
                "total_students": 0,
                "total_outstanding": _ZERO,
                "students_billed": 0,
                "amount_billed": _ZERO,
                "amount_pending": _ZERO,
            }
        return {
            "total_students": int(row["total_students"] or 0),
            "total_outstanding": Decimal(str(row["total_outstanding"] or "0")),
            "students_billed": int(row["students_billed"] or 0),
            "amount_billed": Decimal(str(row["amount_billed"] or "0")),
            "amount_pending": Decimal(str(row["amount_pending"] or "0")),
        }


# ─────────────────────────────────────────────────────────────────────────────
# Service
# ─────────────────────────────────────────────────────────────────────────────

class BalanceCarryForwardService:
    """
    Manages year-end balance carry-forward computation and consumption.
    Owns session.commit() / session.rollback().
    """

    def __init__(self, session: "AsyncSession") -> None:
        self.session = session
        self.repo = BalanceForwardRepository(session)

    # =========================================================================
    # Year-end closing
    # =========================================================================

    async def run_year_end_closing(
        self,
        school_id: int,
        from_year_id: int,
        to_year_id: int,
        created_by: str,
    ) -> dict:
        """
        Compute all outstanding balances for from_year and create carry-forward
        records pointing to to_year.

        Idempotent: safe to re-run. Existing records are updated with the
        latest outstanding amount (unless already billed).

        Args:
            school_id:    Tenant key.
            from_year_id: The closing academic year.
            to_year_id:   The next academic year balances carry into.
            created_by:   Admin UUID.

        Returns:
            {students_processed, students_with_balance, total_outstanding}
        """
        # Validate years are different
        if from_year_id == to_year_id:
            raise ValueError(
                "from_year_id and to_year_id must be different. "
                "Cannot carry forward within the same year."
            )

        # Get outstanding students
        outstanding = await self.repo.get_outstanding_students_for_year(
            school_id=school_id,
            from_year_id=from_year_id,
        )

        students_processed = 0
        total_outstanding = _ZERO

        for student_row in outstanding:
            student_id = student_row["student_id"]
            amount = student_row["total_outstanding"]
            invoice_ids = student_row["invoice_ids"]

            await self.repo.upsert_carry_forward(
                school_id=school_id,
                student_id=student_id,
                from_year_id=from_year_id,
                to_year_id=to_year_id,
                outstanding_amount=amount,
                source_invoice_ids=invoice_ids,
                created_by=created_by,
            )
            students_processed += 1
            total_outstanding += amount

        await self.session.commit()

        logger.info(
            "Year-end closing: school=%s %s→%s students=%d outstanding=%s",
            school_id, from_year_id, to_year_id, students_processed, total_outstanding,
        )
        return {
            "from_year_id": from_year_id,
            "to_year_id": to_year_id,
            "students_processed": students_processed,
            "students_with_balance": students_processed,
            "total_outstanding": total_outstanding,
        }

    # =========================================================================
    # Report queries
    # =========================================================================

    async def get_student_carry_forwards(
        self,
        student_id: int,
        school_id: int,
        to_year_id: int,
        include_billed: bool = False,
    ) -> list[StudentBalanceForward]:
        """
        Get carry-forward balances for a student in the current year.
        Used by outstanding report when include_carry_forward=True.
        """
        return await self.repo.get_for_student(
            student_id=student_id,
            school_id=school_id,
            to_year_id=to_year_id,
            include_billed=include_billed,
        )

    async def get_school_carry_forwards(
        self,
        school_id: int,
        to_year_id: int,
        offset: int = 0,
        limit: int = 200,
    ) -> tuple[list[StudentBalanceForward], dict]:
        """
        All unbilled carry-forwards for a school + aggregate summary.
        Used by the carry-forward report endpoint.
        """
        # We need from_year_id for summary — find it from the records
        records = await self.repo.get_unbilled_for_school(
            school_id=school_id,
            to_year_id=to_year_id,
            offset=offset,
            limit=limit,
        )
        # Summary: aggregate from the records (from_year_id may vary
        # if multiple years have carry-forwards into this year)
        from_year_id = records[0].from_year_id if records else None
        summary = {}
        if from_year_id:
            summary = await self.repo.get_school_summary(
                school_id=school_id,
                from_year_id=from_year_id,
            )
        return records, summary

    async def get_closing_summary(
        self,
        school_id: int,
        from_year_id: int,
    ) -> dict:
        """Summary of a completed year-end closing."""
        return await self.repo.get_school_summary(
            school_id=school_id,
            from_year_id=from_year_id,
        )

    # =========================================================================
    # Mode B: bill carry-forward as invoice line item
    # =========================================================================

    async def bill_carry_forward(
        self,
        record_id: int,
        school_id: int,
        invoice_id: int,
    ) -> None:
        """
        Mark a carry-forward as billed.
        Called by InvoiceGenerationService (future sprint) when
        include_carry_forward_as_line_item=True is set.
        """
        await self.repo.mark_billed(
            record_id=record_id,
            school_id=school_id,
            invoice_id=invoice_id,
        )
        await self.session.commit()