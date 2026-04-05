"""
Finance Module — Ad-Hoc Charge Model (Gap 7)
=============================================
Table: student_adhoc_charges

One row per per-student one-off charge entry.

Lifecycle:
    Created   → is_billed=FALSE, is_active=TRUE
    Billed    → is_billed=TRUE, invoice_id set (same transaction as invoice INSERT)
    Cancelled → is_active=FALSE (soft-delete, never billed again)

Billing rule enforced by InvoiceGenerationService Step 3.5:
    Include when: is_active=TRUE AND is_billed=FALSE
                  AND (fee_term_id = current_term OR fee_term_id IS NULL)

invoice_items appearance:
    component_id = NULL         (no reusable component)
    description  = charge.description
    amount       = charge.amount
    component_name_snapshot = charge.description
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    ForeignKey,
    Integer,
    Numeric,
    String,
)
from sqlalchemy.dialects.postgresql import UUID

from app.core.mixins import SchoolIsolatedMixin, TimestampMixin
from app.db.base import Base


class StudentAdhocCharge(Base, SchoolIsolatedMixin, TimestampMixin):
    """Per-student one-off charge (library fine, lab damage, re-test fee, etc.)."""

    __tablename__ = "student_adhoc_charges"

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
    fee_term_id: int | None = Column(
        Integer,
        ForeignKey("fee_terms.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="NULL = apply to next invoice regardless of term.",
    )

    description: str = Column(
        String(255),
        nullable=False,
        comment="Label on invoice line item. e.g. 'Library fine — overdue book'.",
    )
    amount: Decimal = Column(
        Numeric(12, 2),
        nullable=False,
        comment="Charge amount in rupees. Always > 0.",
    )
    charge_type: str = Column(
        String(50),
        nullable=False,
        server_default="other",
        comment=(
            "library_fine | lab_damage | retest_fee | transport_fine | "
            "uniform_damage | sports_damage | lost_id_card | other"
        ),
    )

    is_billed: bool = Column(
        Boolean,
        nullable=False,
        server_default="false",
        comment=(
            "TRUE when included in an invoice. Set atomically with the invoice INSERT. "
            "Prevents double-billing on re-generation."
        ),
    )
    invoice_id: int | None = Column(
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

    is_active: bool = Column(
        Boolean,
        nullable=False,
        server_default="true",
        comment="FALSE = soft-deleted. Inactive charges are never billed.",
    )

    created_by: str | None = Column(
        UUID(as_uuid=True),
        ForeignKey("profiles.user_id", ondelete="SET NULL"),
        nullable=True,
    )

    @property
    def is_pending_billing(self) -> bool:
        return self.is_active and not self.is_billed

    def mark_billed(self, invoice_id: int) -> None:
        """Mark billed atomically — call within invoice INSERT transaction."""
        self.is_billed = True
        self.invoice_id = invoice_id
        self.billed_at = dt.datetime.now(dt.timezone.utc)

    def __repr__(self) -> str:
        return (
            f"<StudentAdhocCharge id={self.id} "
            f"student={self.student_id} "
            f"type={self.charge_type!r} "
            f"amount={self.amount} "
            f"billed={self.is_billed}>"
        )