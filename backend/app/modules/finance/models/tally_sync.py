"""
Finance Module — Tally Sync Batch Model (Gap 18)
=================================================
Table: tally_sync_batches
One row per Tally export batch.

payments.tally_sync_batch_id  → NULL = never exported
expense_vouchers.tally_sync_batch_id → NULL = never exported

When tally_only_new=True in /reports/tally-export:
    Filter: WHERE tally_sync_batch_id IS NULL
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Column,
    Date,
    ForeignKey,
    Integer,
    String,
)
from sqlalchemy.dialects.postgresql import UUID

from app.core.mixins import SchoolIsolatedMixin
from app.db.base import Base


class TallySyncBatch(Base, SchoolIsolatedMixin):
    __tablename__ = "tally_sync_batches"

    id: int = Column(BigInteger, primary_key=True, autoincrement=True)
    academic_year_id: int = Column(
        Integer, ForeignKey("academic_years.id", ondelete="RESTRICT"),
        nullable=False, index=True,
    )
    export_from: dt.date = Column(Date, nullable=False)
    export_to: dt.date = Column(Date, nullable=False)
    payment_count: int = Column(Integer, nullable=False, server_default="0")
    voucher_count: int = Column(Integer, nullable=False, server_default="0")
    total_rows: int = Column(Integer, nullable=False, server_default="0")
    export_format: str = Column(String(10), nullable=False, server_default="xlsx")
    exported_by: str | None = Column(
        UUID(as_uuid=True),
        ForeignKey("profiles.user_id", ondelete="SET NULL"), nullable=True,
    )
    exported_at: dt.datetime = Column(
        "exported_at", __import__("sqlalchemy").DateTime(timezone=True),
        nullable=False, server_default=__import__("sqlalchemy").func.now(),
    )
    r2_file_key: str | None = Column(String(500), nullable=True)

    def __repr__(self) -> str:
        return (
            f"<TallySyncBatch id={self.id} "
            f"school={self.school_id} "
            f"{self.export_from}→{self.export_to} "
            f"rows={self.total_rows}>"
        )