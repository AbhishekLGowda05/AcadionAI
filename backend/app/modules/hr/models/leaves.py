"""
Staff Leave Model

Leave applications and approval workflow.

Tables
------
- ``staff_leaves`` — leave requests with approval tracking
"""

from __future__ import annotations

import datetime as dt
import uuid

from sqlalchemy import (
    UUID as SA_UUID,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.mixins import SchoolIsolatedMixin
from app.db.base import Base


# ======================================================================
# StaffLeave
# ======================================================================

class StaffLeave(Base, SchoolIsolatedMixin):
    """
    Leave request submitted by a staff member.

    ``approved_by`` and ``approved_at`` remain NULL until
    a supervisor makes a decision.
    """

    __tablename__ = "staff_leaves"

    __table_args__ = (
        Index("ix_staff_leaves_school_user_status", "school_id", "user_id", "status"),
    )

    # PK
    id: Mapped[int] = mapped_column(
        Integer, primary_key=True, autoincrement=True,
    )

    # Cross-module FK — string only, no relationship
    user_id: Mapped[uuid.UUID] = mapped_column(
        SA_UUID(as_uuid=True),
        ForeignKey("profiles.user_id"),
        nullable=False,
    )

    # Columns
    leave_type: Mapped[str] = mapped_column(String, nullable=False)
    start_date: Mapped[dt.date] = mapped_column(Date, nullable=False)
    end_date: Mapped[dt.date] = mapped_column(Date, nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str | None] = mapped_column(
        String, default="pending",
    )

    # Cross-module FK — nullable, set when a decision is made
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        SA_UUID(as_uuid=True),
        ForeignKey("profiles.user_id"),
        nullable=True,
    )

    approved_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True,
    )

    created_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now(),
    )

    def __repr__(self) -> str:
        return f"<StaffLeave id={self.id} user={self.user_id} status={self.status!r}>"
