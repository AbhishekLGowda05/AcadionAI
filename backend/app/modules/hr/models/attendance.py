"""
Staff Attendance Models

Shift definitions, shift assignments, daily attendance records,
and late-arrival tracking.

Tables
------
- ``staff_shifts`` — shift templates (start / end time, grace period)
- ``staff_shift_assignments`` — one active shift per staff member
- ``staff_attendance`` — daily check-in / check-out log
- ``staff_late_arrivals`` — discrete late-arrival events
"""

from __future__ import annotations
import datetime as dt
import uuid

from sqlalchemy import (
    UUID as SA_UUID,
    BigInteger,
    Boolean,
    Computed,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Time,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.mixins import SchoolIsolatedMixin
from app.db.base import Base


# ======================================================================
# StaffShift
# ======================================================================

class StaffShift(Base, SchoolIsolatedMixin):
    """Shift template defining working hours for staff."""

    __tablename__ = "staff_shifts"

    # PK
    id: Mapped[int] = mapped_column(
        Integer, primary_key=True, autoincrement=True,
    )

    # Columns
    shift_name: Mapped[str] = mapped_column(String, nullable=False)
    start_time: Mapped[dt.time] = mapped_column(Time, nullable=False)
    end_time: Mapped[dt.time] = mapped_column(Time, nullable=False)
    grace_period_minutes: Mapped[int | None] = mapped_column(Integer, default=15)
    half_day_late_minutes: Mapped[int | None] = mapped_column(Integer, default=120)
    is_default: Mapped[bool | None] = mapped_column(Boolean, default=False)
    created_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now(),
    )

    # ── Intra-module relationships ────────────────────────────────────
    assignments: Mapped[list["StaffShiftAssignment"]] = relationship(
        "StaffShiftAssignment",
        back_populates="shift",
        lazy="selectin",
    )

    def __repr__(self) -> str:
        return f"<StaffShift id={self.id} name={self.shift_name!r} school={self.school_id}>"


# ======================================================================
# StaffShiftAssignment
# ======================================================================

class StaffShiftAssignment(Base, SchoolIsolatedMixin):
    """Assigns exactly one shift to a staff member."""

    __tablename__ = "staff_shift_assignments"

    # PK
    id: Mapped[int] = mapped_column(
        Integer, primary_key=True, autoincrement=True,
    )

    # Cross-module FK — string only, no relationship
    user_id: Mapped[uuid.UUID] = mapped_column(
        SA_UUID(as_uuid=True),
        ForeignKey("profiles.user_id"),
        nullable=False,
        unique=True,
    )

    # FK → staff_shifts (intra-module)
    shift_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("staff_shifts.id"),
        nullable=False,
    )

    # Columns
    effective_from: Mapped[dt.date | None] = mapped_column(
        Date, server_default=func.current_date(),
    )

    # ── Intra-module relationship ─────────────────────────────────────
    shift: Mapped["StaffShift"] = relationship(
        "StaffShift",
        back_populates="assignments",
        lazy="joined",
    )

    def __repr__(self) -> str:
        return f"<StaffShiftAssignment id={self.id} user={self.user_id} shift={self.shift_id}>"


# ======================================================================
# StaffAttendance
# ======================================================================

class StaffAttendance(Base, SchoolIsolatedMixin):
    """
    Daily attendance record for a staff member.

    ``work_duration_minutes`` is computed by PostgreSQL from
    ``check_out_time - check_in_time``. Do NOT set it from Python.
    """

    __tablename__ = "staff_attendance"

    __table_args__ = (
        Index("ix_staff_attendance_school_user_date", "school_id", "user_id", "attendance_date"),
        Index("ix_staff_attendance_school_date", "school_id", "attendance_date"),
    )

    # PK
    id: Mapped[int] = mapped_column(
        BigInteger, primary_key=True, autoincrement=True,
    )

    # Cross-module FK — string only, no relationship
    user_id: Mapped[uuid.UUID] = mapped_column(
        SA_UUID(as_uuid=True),
        ForeignKey("profiles.user_id"),
        nullable=False,
    )

    # Columns
    attendance_date: Mapped[dt.date] = mapped_column(
        Date, nullable=False, server_default=func.current_date(),
    )
    check_in_time: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True,
    )
    check_out_time: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True,
    )
    work_duration_minutes: Mapped[int | None] = mapped_column(
        Integer,
        Computed("EXTRACT(epoch FROM (check_out_time - check_in_time)) / 60", persisted=True),
        nullable=True,
    )
    status: Mapped[str | None] = mapped_column(
        String, default="absent",
    )
    is_late: Mapped[bool | None] = mapped_column(Boolean, default=False)
    late_minutes: Mapped[int | None] = mapped_column(Integer, default=0)
    attendance_mode: Mapped[str | None] = mapped_column(
        String, default="manual",
    )
    remarks: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Cross-module FK — nullable, tracks admin overrides
    modified_by: Mapped[uuid.UUID | None] = mapped_column(
        SA_UUID(as_uuid=True),
        ForeignKey("profiles.user_id"),
        nullable=True,
    )

    created_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now(),
    )

    def __repr__(self) -> str:
        return f"<StaffAttendance id={self.id} user={self.user_id} date={self.attendance_date}>"


# ======================================================================
# StaffLateArrival
# ======================================================================

class StaffLateArrival(Base, SchoolIsolatedMixin):
    """Records individual late-arrival events for staff."""

    __tablename__ = "staff_late_arrivals"

    __table_args__ = (
        Index("ix_staff_late_arrivals_school_user", "school_id", "user_id"),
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
    arrival_date: Mapped[dt.date | None] = mapped_column(
        Date, server_default=func.current_date(),
    )
    arrival_time: Mapped[dt.time] = mapped_column(Time, nullable=False)
    late_duration_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_excused: Mapped[bool | None] = mapped_column(Boolean, default=False)
    recorded_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now(),
    )

    def __repr__(self) -> str:
        return f"<StaffLateArrival id={self.id} user={self.user_id} date={self.arrival_date}>"
