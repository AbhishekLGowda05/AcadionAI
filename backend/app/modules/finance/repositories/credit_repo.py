"""
Finance Module — Student Credit Ledger Repository

Atomic balance reads (SELECT FOR UPDATE via advisory lock),
insert-only ledger entry creation, and balance report queries.

Critical design rules
---------------------
1. get_balance_for_update() MUST be called inside the invoice-generation
   transaction before inserting a debit entry. It acquires a
   pg_advisory_xact_lock scoped to (student_id × 1_000_000 + academic_year_id).
   The lock is automatically released when the outer transaction ends.

2. Entries are immutable. No update/delete methods are provided.
   Corrections = a new offsetting entry with a clear reason.

3. All arithmetic is Decimal. Never float.

4. Balance is always max(sum_credits - sum_debits, 0). Cannot go negative
   because the service validates balance >= credit_to_apply before inserting
   a debit entry (advisory lock prevents concurrent bypass).
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from sqlalchemy import func, select, text

from app.core.logging import get_logger
from app.db.base_repository import BaseRepository
from app.modules.finance.models.credit import StudentCreditLedger

logger = get_logger(__name__)

_ZERO = Decimal("0.00")
_CREDIT = "credit"
_DEBIT = "debit"


class StudentCreditLedgerRepository(BaseRepository[StudentCreditLedger]):
    """
    Data-access layer for :class:`StudentCreditLedger`.

    All writes go through ``create_credit_entry()`` / ``create_debit_entry()``.
    No generic ``update`` or ``delete`` is exposed — entries are immutable.
    """

    model = StudentCreditLedger
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "created_at"
    default_order_desc = True

    # ─────────────────────────────────────────────────────────────────────────
    # Balance queries
    # ─────────────────────────────────────────────────────────────────────────

    async def get_balance(
        self,
        student_id: int,
        school_id: int,
        academic_year_id: int,
    ) -> Decimal:
        """
        Compute current credit balance WITHOUT locking.

        Safe for read-only display. For operations that will consume credit,
        always use ``get_balance_for_update()`` instead.

        Formula:
            balance = COALESCE(SUM(credits), 0) - COALESCE(SUM(debits), 0)

        Returns:
            Decimal balance, floored at 0.00 (can never be negative).
        """
        stmt = text(
            """
            SELECT COALESCE(
                SUM(CASE WHEN entry_type = 'credit' THEN amount
                         WHEN entry_type = 'debit'  THEN -amount
                         ELSE 0 END),
                0
            ) AS balance
            FROM student_credit_ledger
            WHERE student_id      = :student_id
              AND school_id       = :school_id
              AND academic_year_id = :academic_year_id
            """
        )
        result = await self.session.execute(
            stmt,
            {
                "student_id": student_id,
                "school_id": school_id,
                "academic_year_id": academic_year_id,
            },
        )
        raw = result.scalar_one()
        return max(Decimal(str(raw)), _ZERO)

    async def get_balance_for_update(
        self,
        student_id: int,
        school_id: int,
        academic_year_id: int,
    ) -> Decimal:
        """
        Compute credit balance AND acquire a transaction-scoped advisory lock.

        The lock key = student_id * 1_000_000 + academic_year_id.
        PostgreSQL's ``pg_advisory_xact_lock`` is automatically released
        when the surrounding transaction commits or rolls back.

        WHY THIS IS NECESSARY
        ---------------------
        Two concurrent bulk-generation runs for the same student (rare but
        possible on parallel API requests) could both call ``get_balance()``
        before either inserts a debit entry, see the same positive balance,
        and apply the same credit twice — resulting in double-application.

        The advisory lock serialises concurrent credit applications for a
        given student+year to a single-at-a-time sequence without adding
        heavy row-level locks on the ledger table itself.

        MUST be called inside the invoice-generation transaction.
        """
        lock_key = student_id * 1_000_000 + academic_year_id
        await self.session.execute(
            text("SELECT pg_advisory_xact_lock(:key)"),
            {"key": lock_key},
        )
        logger.debug(
            "Advisory lock acquired for student_id=%s academic_year_id=%s (key=%s)",
            student_id,
            academic_year_id,
            lock_key,
        )
        return await self.get_balance(student_id, school_id, academic_year_id)

    # ─────────────────────────────────────────────────────────────────────────
    # Insert helpers (insert-only, no update/delete)
    # ─────────────────────────────────────────────────────────────────────────

    async def create_credit_entry(
        self,
        school_id: int,
        student_id: int,
        academic_year_id: int,
        amount: Decimal,
        reason: str,
        created_by: str | None = None,
        reference_payment_id: int | None = None,
    ) -> StudentCreditLedger:
        """
        Insert a CREDIT entry — money being ADDED to the student's balance.

        Called when:
          - Admin manually records an advance payment.
          - An overpayment surplus is transferred to credit (future Sprint 9).

        Args:
            school_id:           Tenant key (from JWT, never from request body).
            student_id:          The student receiving the credit.
            academic_year_id:    Year the credit belongs to.
            amount:              Positive rupee amount (Decimal).
            reason:              Mandatory human-readable description.
            created_by:          Admin/accountant user UUID.
            reference_payment_id: Payment that generated this credit (if applicable).

        Returns:
            The newly created :class:`StudentCreditLedger` instance.
        """
        return await self.create(
            {
                "school_id": school_id,
                "student_id": student_id,
                "academic_year_id": academic_year_id,
                "entry_type": _CREDIT,
                "amount": amount,
                "reason": reason,
                "created_by": created_by,
                "reference_payment_id": reference_payment_id,
                "reference_invoice_id": None,
            },
            resource_type="StudentCreditLedger",
        )

    async def create_debit_entry(
        self,
        school_id: int,
        student_id: int,
        academic_year_id: int,
        amount: Decimal,
        reference_invoice_id: int,
        reason: str,
        created_by: str | None = None,
    ) -> StudentCreditLedger:
        """
        Insert a DEBIT entry — credit being CONSUMED against an invoice.

        Called by ``CreditLedgerService._apply_credit_internal()`` after:
          1. The advisory lock has been acquired.
          2. The balance has been confirmed >= amount.
          3. The system Payment + PaymentAllocation have been created.
          4. ``invoice.amount_paid`` has been incremented.

        Args:
            reference_invoice_id: The invoice this credit was applied to.
                                  Required for debit entries.
        """
        return await self.create(
            {
                "school_id": school_id,
                "student_id": student_id,
                "academic_year_id": academic_year_id,
                "entry_type": _DEBIT,
                "amount": amount,
                "reason": reason,
                "created_by": created_by,
                "reference_invoice_id": reference_invoice_id,
                "reference_payment_id": None,
            },
            resource_type="StudentCreditLedger",
        )

    # ─────────────────────────────────────────────────────────────────────────
    # List / count for display and pagination
    # ─────────────────────────────────────────────────────────────────────────

    async def list_for_student(
        self,
        student_id: int,
        school_id: int,
        academic_year_id: int,
        *,
        entry_type: str | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> list[StudentCreditLedger]:
        """
        List all ledger entries for a student in an academic year.

        Args:
            entry_type: Optional filter — 'credit' or 'debit'.
        """
        stmt = (
            select(StudentCreditLedger)
            .where(
                StudentCreditLedger.student_id == student_id,
                StudentCreditLedger.school_id == school_id,
                StudentCreditLedger.academic_year_id == academic_year_id,
            )
            .order_by(StudentCreditLedger.created_at.desc())
        )
        if entry_type is not None:
            stmt = stmt.where(StudentCreditLedger.entry_type == entry_type)
        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def count_for_student(
        self,
        student_id: int,
        school_id: int,
        academic_year_id: int,
    ) -> int:
        """
        Total ledger entry count for a student+year.
        Used for paginated history views.
        """
        return await self.count(
            school_id=school_id,
            filters={
                "student_id": student_id,
                "academic_year_id": academic_year_id,
            },
        )

    # ─────────────────────────────────────────────────────────────────────────
    # School-level report query
    # ─────────────────────────────────────────────────────────────────────────

    async def get_students_with_positive_balance(
        self,
        school_id: int,
        academic_year_id: int,
        offset: int = 0,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """
        Return all students who have a positive credit balance in this
        school+year combination.

        Used by the Credit Balance Report endpoint.

        Returns:
            List of dicts with keys:
                student_id, credit_total, debit_total, balance
            Sorted by balance descending.
        """
        stmt = text(
            """
            SELECT
                student_id,
                SUM(CASE WHEN entry_type = 'credit' THEN amount ELSE 0 END)
                    AS credit_total,
                SUM(CASE WHEN entry_type = 'debit'  THEN amount ELSE 0 END)
                    AS debit_total,
                SUM(CASE WHEN entry_type = 'credit' THEN  amount
                         WHEN entry_type = 'debit'  THEN -amount
                         ELSE 0 END)
                    AS balance
            FROM student_credit_ledger
            WHERE school_id        = :school_id
              AND academic_year_id = :academic_year_id
            GROUP BY student_id
            HAVING
                SUM(CASE WHEN entry_type = 'credit' THEN  amount
                         WHEN entry_type = 'debit'  THEN -amount
                         ELSE 0 END) > 0
            ORDER BY balance DESC
            LIMIT  :limit
            OFFSET :offset
            """
        )
        result = await self.session.execute(
            stmt,
            {
                "school_id": school_id,
                "academic_year_id": academic_year_id,
                "limit": limit,
                "offset": offset,
            },
        )
        rows = result.mappings().all()
        return [
            {
                "student_id": row["student_id"],
                "credit_total": Decimal(str(row["credit_total"])),
                "debit_total": Decimal(str(row["debit_total"])),
                "balance": Decimal(str(row["balance"])),
            }
            for row in rows
        ]