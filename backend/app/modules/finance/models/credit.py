"""
Finance Module — Student Credit Ledger Model

Table:
    student_credit_ledger — Double-entry ledger for student credit balances.

Purpose:
    Tracks advance payments and their consumption against invoices.

    Indian schools commonly receive lump-sum advance payments at the start
    of the year. If a parent pays Rs70,000 against a Rs60,000 annual fee,
    the Rs10,000 surplus is stored here as a credit entry and auto-applied
    to future invoices when they are generated.

Ledger design (double-entry):
    entry_type = 'credit'  → money ADDED to the balance
    entry_type = 'debit'   → credit CONSUMED against an invoice

    Balance = SUM(amount WHERE entry_type='credit')
             - SUM(amount WHERE entry_type='debit')
    for (school_id, student_id, academic_year_id).

Immutability:
    Once created, entries are never updated or deleted.
    Corrections are made by adding an offsetting entry with a reason.

Race-condition safety:
    CreditLedgerRepository.get_balance_for_update() uses
    pg_advisory_xact_lock(student_id * 1_000_000 + academic_year_id)
    to prevent two concurrent invoice-generation jobs from both seeing a
    positive balance and applying the same credit twice.

Year scope:
    Credit is scoped to academic_year_id. No automatic carry-forward.
    (Balance carry-forward across years is Gap 10 — Sprint 12.)
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Column,
    ForeignKey,
    Integer,
    Numeric,
    String,
)
from sqlalchemy.dialects.postgresql import UUID

from app.core.mixins import SchoolIsolatedMixin, TimestampMixin
from app.db.base import Base


class StudentCreditLedger(Base, SchoolIsolatedMixin, TimestampMixin):
    """
    One row per credit/debit event in the student's credit account.

    Columns
    -------
    entry_type          'credit' or 'debit'.
    amount              Always positive (> 0). Direction = entry_type.
    reference_invoice_id  Set for debit entries — which invoice was settled.
    reference_payment_id  Set for credit entries — the system payment record.
    reason              Free-text description required for every entry.
    created_by          Admin/accountant UUID. NULL for system-generated debits.
    """

    __tablename__ = "student_credit_ledger"

    id: int = Column(BigInteger, primary_key=True, autoincrement=True)

    student_id: int = Column(
        Integer,
        ForeignKey("students.student_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    academic_year_id: int = Column(
        Integer,
        ForeignKey("academic_years.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    # Ledger direction
    entry_type: str = Column(
        String(20),
        nullable=False,
        comment="'credit' = money added. 'debit' = consumed against invoice.",
    )

    # Amount — always positive; direction determined by entry_type
    amount: Decimal = Column(
        Numeric(12, 2),
        nullable=False,
        comment="Always > 0. Direction determined by entry_type.",
    )

    # Optional back-references for audit trail
    reference_invoice_id: int | None = Column(
        BigInteger,
        ForeignKey("invoices.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="Populated for debit entries — the invoice this credit was applied to.",
    )
    reference_payment_id: int | None = Column(
        BigInteger,
        ForeignKey("payments.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="Populated for credit entries — the system Payment created for the adjustment.",
    )

    # Description (required for every entry — no silent automated entries)
    reason: str = Column(
        String(500),
        nullable=False,
        comment="Human-readable reason for this entry. Always required.",
    )

    # Who created it (NULL for system-generated debit entries)
    created_by: str | None = Column(
        UUID(as_uuid=True),
        ForeignKey("profiles.user_id", ondelete="SET NULL"),
        nullable=True,
        comment="NULL for system-generated debit entries (auto-apply on invoice gen).",
    )

    # created_at, updated_at from TimestampMixin

    # ── Convenience properties ─────────────────────────────────────────────────

    @property
    def is_credit(self) -> bool:
        """True when this entry ADDS money to the balance."""
        return self.entry_type == "credit"

    @property
    def is_debit(self) -> bool:
        """True when this entry CONSUMES credit from the balance."""
        return self.entry_type == "debit"

    def __repr__(self) -> str:
        return (
            f"<StudentCreditLedger id={self.id} "
            f"type={self.entry_type!r} "
            f"amount={self.amount} "
            f"student={self.student_id} "
            f"year={self.academic_year_id}>"
        )