"""
Biometric Device & Log Models

Hardware device registry and raw punch-log ingestion
before attendance reconciliation.

Tables
------
- ``biometric_devices`` — registered biometric hardware per school
- ``biometric_logs`` — raw clock-in/out punches from devices
"""

from __future__ import annotations

import datetime as dt
import uuid

from sqlalchemy import (
    UUID as SA_UUID,
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.mixins import SchoolIsolatedMixin
from app.db.base import Base


# ======================================================================
# BiometricDevice
# ======================================================================

class BiometricDevice(Base, SchoolIsolatedMixin):
    """Registered biometric hardware (fingerprint scanner, face reader, etc.)."""

    __tablename__ = "biometric_devices"

    # PK
    id: Mapped[int] = mapped_column(
        Integer, primary_key=True, autoincrement=True,
    )

    # Columns
    device_name: Mapped[str] = mapped_column(String, nullable=False)
    device_ip: Mapped[str | None] = mapped_column(String, nullable=True)
    device_serial: Mapped[str] = mapped_column(String, nullable=False)
    location: Mapped[str | None] = mapped_column(String, nullable=True)
    status: Mapped[str | None] = mapped_column(
        String, default="active",
    )
    last_sync_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True,
    )
    created_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now(),
    )

    # ── Intra-module relationships ────────────────────────────────────
    logs: Mapped[list["BiometricLog"]] = relationship(
        "BiometricLog",
        back_populates="device",
        lazy="selectin",
    )

    def __repr__(self) -> str:
        return f"<BiometricDevice id={self.id} serial={self.device_serial!r} school={self.school_id}>"


# ======================================================================
# BiometricLog
# ======================================================================

class BiometricLog(Base, SchoolIsolatedMixin):
    """
    Raw clock-in / clock-out punch from a biometric device.

    ``processed`` indicates whether this log has been reconciled
    into a ``staff_attendance`` record.
    """

    __tablename__ = "biometric_logs"

    __table_args__ = (
        Index("ix_biometric_logs_school_device_processed", "school_id", "device_id", "processed"),
        Index("ix_biometric_logs_device_ts", "school_id", "device_id", "processed", "log_timestamp"),
    )

    # PK
    id: Mapped[int] = mapped_column(
        BigInteger, primary_key=True, autoincrement=True,
    )

    # FK → biometric_devices (intra-module, nullable)
    device_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("biometric_devices.id"),
        nullable=True,
    )

    # Cross-module FK — string only, no relationship
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        SA_UUID(as_uuid=True),
        ForeignKey("profiles.user_id"),
        nullable=True,
    )

    # Columns
    biometric_user_id: Mapped[str | None] = mapped_column(String, nullable=True)
    log_timestamp: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False,
    )
    direction: Mapped[str | None] = mapped_column(
        String, nullable=True,
    )
    processed: Mapped[bool | None] = mapped_column(Boolean, default=False)
    created_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now(),
    )

    # ── Intra-module relationship ─────────────────────────────────────
    device: Mapped["BiometricDevice | None"] = relationship(
        "BiometricDevice",
        back_populates="logs",
        lazy="joined",
    )

    def __repr__(self) -> str:
        return f"<BiometricLog id={self.id} device={self.device_id} ts={self.log_timestamp}>"
