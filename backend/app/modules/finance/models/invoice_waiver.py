"""
Finance Module — Invoice Waiver Model (Gap 10)
===============================================
Table: invoice_waivers

One row per waiver application event. Multiple waivers can be applied
to the same invoice (e.g. two partial waivers on different dates).

Design rationale (why not invoice_applied_discounts):
    invoice_applied_discounts.discount_id is NOT NULL in the real DB.
    A waiver has no corresponding Discount entity — it is an emergency
    admin action on an already-issued invoice. Separate table keeps the
    audit trail clean and avoids FK constraint violations.

Invoice effect (applied by FeeWaiverService):
    invoice.discount_total += waiver_amount
    invoice.total_amount   -= waiver_amount
    balance_due recomputed by DB (GENERATED column)

Snapshot columns (invoice_total_before, invoice_balance_before):
    Captured at apply time for the audit trail and report.
    Allows reconstruction of what the invoice looked like before each waiver.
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
    Text,
)
from sqlalchemy.dialects.postgresql import UUID

from app.core.mixins import SchoolIsolatedMixin, TimestampMixin
from app.db.base import Base


class InvoiceWaiver(Base, SchoolIsolatedMixin, TimestampMixin):
    """
    One emergency fee waiver event on an invoice.

    Created by FeeWaiverService.apply_waiver() after:
        1. Validating invoice is not terminal (paid/cancelled)
        2. Validating waiver_amount <= invoice.balance_due
        3. Updating invoice.discount_total and invoice.total_amount
        4. Refreshing invoice.balance_due from DB computed column
        5. Invalidating PDF cache
        6. Updating invoice status if balance_due becomes 0
    """

    __tablename__ = "invoice_waivers"

    id: int = Column(BigInteger, primary_key=True, autoincrement=True)

    invoice_id: int = Column(
        BigInteger,
        ForeignKey("invoices.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    # Waiver details
    waiver_amount: Decimal = Column(
        Numeric(12, 2),
        nullable=False,
        comment="Rupee amount waived. Always > 0.",
    )
    waiver_reason: str = Column(
        Text,
        nullable=False,
        comment="Mandatory reason (min 10 chars). e.g. 'Parent medical hardship — principal approved on 15-Mar-2026'.",
    )

    # Approver (principal or admin who authorised the waiver)
    approved_by: str | None = Column(
        UUID(as_uuid=True),
        ForeignKey("profiles.user_id", ondelete="SET NULL"),
        nullable=True,
        comment="Profile UUID of the principal who approved this waiver.",
    )

    # Snapshot of invoice state at time of waiver (immutable after creation)
    invoice_total_before: Decimal = Column(
        Numeric(12, 2),
        nullable=False,
        comment="invoice.total_amount BEFORE this waiver was applied. Audit snapshot.",
    )
    invoice_balance_before: Decimal = Column(
        Numeric(12, 2),
        nullable=False,
        comment="invoice.balance_due BEFORE this waiver was applied. Audit snapshot.",
    )

    # Who created this waiver record
    created_by: str | None = Column(
        UUID(as_uuid=True),
        ForeignKey("profiles.user_id", ondelete="SET NULL"),
        nullable=True,
    )

    # created_at, updated_at from TimestampMixin

    def __repr__(self) -> str:
        return (
            f"<InvoiceWaiver id={self.id} "
            f"invoice={self.invoice_id} "
            f"amount={self.waiver_amount} "
            f"before_total={self.invoice_total_before}>"
        )