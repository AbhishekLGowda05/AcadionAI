"""
Finance Module — Student Balance Forward Model (Gap 15)
=======================================================
Table: student_balance_forward

One row per student per year-transition (from_year → to_year).

Lifecycle:
    Created by BalanceCarryForwardService.run_year_end_closing()
    is_billed = FALSE  → balance visible in outstanding report only
    is_billed = TRUE   → balance has been added as invoice line item
                         in billed_invoice_id

Immutability:
    Records are never updated or deleted.
    Corrections: void the carry-forward by applying a credit (Gap 1) and
    creating a new carry-forward record with the corrected amount.

Snapshot design:
    source_invoice_ids (JSONB array) records which invoices contributed
    to this balance at closing time. This allows the carry-forward to
    remain accurate even if the original invoices are subsequently paid
    (the carry-forward is a point-in-time snapshot).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    ForeignKey,
    Integer,
    JSON,
    Numeric,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID

from app.core.mixins import SchoolIsolatedMixin
from app.db.base import Base


class StudentBalanceForward(Base, SchoolIsolatedMixin):
    """
    Outstanding balance carried from from_year into to_year.
    Immutable once created.
    """

    __tablename__ = "student_balance_forward"

    __table_args__ = (
        UniqueConstraint(
            "school_id", "student_id", "from_year_id", "to_year_id",
            name="uq_balance_forward_student_years",
        ),
    )

    id: int = Column(BigInteger, primary_key=True, autoincrement=True)

    student_id: int = Column(
        Integer,
        ForeignKey("students.student_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    from_year_id: int = Column(
        Integer,
        ForeignKey("academic_years.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
        comment="Academic year the outstanding balance is FROM.",
    )
    to_year_id: int = Column(
        Integer,
        ForeignKey("academic_years.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
        comment="Academic year the balance is CARRIED INTO.",
    )
    outstanding_amount: Decimal = Column(
        Numeric(12, 2),
        nullable=False,
        comment="Outstanding amount at year closing. Always > 0.",
    )

    # Billing state (Mode B — add as invoice line item)
    is_billed: bool = Column(
        Boolean,
        nullable=False,
        server_default="false",
        comment="TRUE when added as a line item on an invoice in to_year.",
    )
    billed_invoice_id: int | None = Column(
        BigInteger,
        ForeignKey("invoices.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    billed_at: dt.datetime | None = Column(
        "billed_at",
        __import__("sqlalchemy").DateTime(timezone=True),
        nullable=True,
    )

    # Snapshot of source invoices (JSON array of invoice IDs)
    source_invoice_ids: list[int] = Column(
        JSON,
        nullable=False,
        server_default="[]",
        comment="Invoice IDs that contributed to this balance at closing.",
    )

    created_by: str | None = Column(
        UUID(as_uuid=True),
        ForeignKey("profiles.user_id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: dt.datetime = Column(
        "created_at",
        __import__("sqlalchemy").DateTime(timezone=True),
        nullable=False,
        server_default=__import__("sqlalchemy").func.now(),
    )

    @property
    def is_pending_billing(self) -> bool:
        """True when the carry-forward has not yet been added to an invoice."""
        return not self.is_billed

    def __repr__(self) -> str:
        return (
            f"<StudentBalanceForward id={self.id} "
            f"student={self.student_id} "
            f"from={self.from_year_id}→to={self.to_year_id} "
            f"amount={self.outstanding_amount} "
            f"billed={self.is_billed}>"
        )