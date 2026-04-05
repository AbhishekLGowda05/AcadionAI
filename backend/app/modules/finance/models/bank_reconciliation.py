"""
Finance Module — Bank Reconciliation Models (Gap 17)
=====================================================
Tables:
    bank_reconciliation_uploads  — one upload batch
    bank_credit_entries          — individual credit lines from statement

Match lifecycle:
    pending      → auto_matched  (service found a likely match)
    auto_matched → matched       (accountant confirmed, payment created)
    pending      → ignored       (duplicate / already recorded)
    auto_matched → ignored       (accountant rejected the suggestion)
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    Date,
    ForeignKey,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import UUID

from app.core.mixins import SchoolIsolatedMixin
from app.db.base import Base


class BankReconciliationUpload(Base, SchoolIsolatedMixin):
    __tablename__ = "bank_reconciliation_uploads"

    id: int = Column(BigInteger, primary_key=True, autoincrement=True)
    academic_year_id: int = Column(
        Integer, ForeignKey("academic_years.id", ondelete="RESTRICT"),
        nullable=False, index=True,
    )
    uploaded_by: str | None = Column(UUID(as_uuid=True),
        ForeignKey("profiles.user_id", ondelete="SET NULL"), nullable=True)
    filename: str | None = Column(String(255), nullable=True)
    source_format: str = Column(String(20), nullable=False, server_default="csv")
    total_entries: int = Column(Integer, nullable=False, server_default="0")
    auto_matched: int = Column(Integer, nullable=False, server_default="0")
    pending_review: int = Column(Integer, nullable=False, server_default="0")
    ignored: int = Column(Integer, nullable=False, server_default="0")
    total_amount: Decimal = Column(Numeric(12, 2), nullable=False, server_default="0")
    status: str = Column(String(20), nullable=False, server_default="processing")
    created_at: dt.datetime = Column(
        "created_at", __import__("sqlalchemy").DateTime(timezone=True),
        nullable=False, server_default=__import__("sqlalchemy").func.now(),
    )
    updated_at: dt.datetime = Column(
        "updated_at", __import__("sqlalchemy").DateTime(timezone=True),
        nullable=False, server_default=__import__("sqlalchemy").func.now(),
        onupdate=__import__("sqlalchemy").func.now(),
    )

    def __repr__(self) -> str:
        return f"<BankReconciliationUpload id={self.id} entries={self.total_entries} status={self.status!r}>"


class BankCreditEntry(Base, SchoolIsolatedMixin):
    __tablename__ = "bank_credit_entries"

    id: int = Column(BigInteger, primary_key=True, autoincrement=True)
    upload_id: int = Column(BigInteger,
        ForeignKey("bank_reconciliation_uploads.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    transaction_date: dt.date = Column(Date, nullable=False)
    amount: Decimal = Column(Numeric(12, 2), nullable=False)
    reference_number: str | None = Column(String(100), nullable=True, index=True)
    depositor_name: str | None = Column(String(200), nullable=True)
    narration: str | None = Column(Text, nullable=True)

    match_status: str = Column(String(20), nullable=False, server_default="pending")

    # Suggestions from auto-match
    suggest_student_id: int | None = Column(Integer,
        ForeignKey("students.student_id", ondelete="SET NULL"), nullable=True)
    suggest_invoice_id: int | None = Column(BigInteger,
        ForeignKey("invoices.id", ondelete="SET NULL"), nullable=True)
    match_confidence: int | None = Column(SmallInteger, nullable=True)

    # Confirmed match
    matched_student_id: int | None = Column(Integer,
        ForeignKey("students.student_id", ondelete="SET NULL"), nullable=True)
    matched_invoice_id: int | None = Column(BigInteger,
        ForeignKey("invoices.id", ondelete="SET NULL"), nullable=True)
    matched_payment_id: int | None = Column(BigInteger,
        ForeignKey("payments.id", ondelete="SET NULL"), nullable=True)
    matched_by: str | None = Column(UUID(as_uuid=True),
        ForeignKey("profiles.user_id", ondelete="SET NULL"), nullable=True)
    matched_at: dt.datetime | None = Column(
        "matched_at", __import__("sqlalchemy").DateTime(timezone=True), nullable=True)
    ignore_reason: str | None = Column(String(200), nullable=True)

    created_at: dt.datetime = Column(
        "created_at", __import__("sqlalchemy").DateTime(timezone=True),
        nullable=False, server_default=__import__("sqlalchemy").func.now(),
    )

    @property
    def is_pending(self) -> bool:
        return self.match_status in ("pending", "auto_matched")

    @property
    def is_reconciled(self) -> bool:
        return self.match_status == "matched"

    def __repr__(self) -> str:
        return (
            f"<BankCreditEntry id={self.id} amount={self.amount} "
            f"status={self.match_status!r} ref={self.reference_number!r}>"
        )