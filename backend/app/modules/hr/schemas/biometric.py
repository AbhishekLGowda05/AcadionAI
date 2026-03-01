"""
Biometric Device & Log Schemas

Pydantic v2 API contracts for biometric hardware registry,
raw log ingestion, and processing triggers.
"""

from __future__ import annotations

import datetime
import uuid
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, field_validator


def _parse_datetime(v: object) -> datetime.datetime | object:
    if isinstance(v, str):
        # Python 3.10 fromisoformat() doesn't support 'Z' suffix
        return datetime.datetime.fromisoformat(v.replace("Z", "+00:00"))
    return v


FlexibleDatetime = Annotated[datetime.datetime, BeforeValidator(_parse_datetime)]


# ── Shared pagination wrapper ─────────────────────────────────────────

class PaginatedResponse(BaseModel):
    """Wrapper for paginated list responses."""

    total: int = Field(..., description="Total matching records")
    limit: int = Field(..., description="Records per page")
    offset: int = Field(..., description="Pagination offset")
    items: list  # Override with specific type in each usage


# ======================================================================
# BiometricDevice
# ======================================================================


class BiometricDeviceCreate(BaseModel):
    """Register a new biometric device."""

    model_config = ConfigDict(strict=True, extra="forbid")

    device_name: str = Field(..., description="Human-readable device name")
    device_ip: str | None = Field(None, description="IP address of the device on the network")
    device_serial: str = Field(
        ..., min_length=1, description="Unique hardware serial number",
    )
    location: str | None = Field(None, description="Physical location of the device")
    status: str = Field(
        "active", description="Device status: active, offline, maintenance",
    )

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: str) -> str:
        allowed = {"active", "offline", "maintenance"}
        if v not in allowed:
            raise ValueError(f"status must be one of {sorted(allowed)}")
        return v


class BiometricDeviceUpdate(BaseModel):
    """Partially update a biometric device."""

    model_config = ConfigDict(strict=True, extra="forbid")

    device_name: str | None = Field(None, description="Human-readable device name")
    device_ip: str | None = Field(None, description="IP address of the device")
    device_serial: str | None = Field(None, description="Unique hardware serial number")
    location: str | None = Field(None, description="Physical location of the device")
    status: str | None = Field(
        None, description="Device status: active, offline, maintenance",
    )

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: str | None) -> str | None:
        if v is not None:
            allowed = {"active", "offline", "maintenance"}
            if v not in allowed:
                raise ValueError(f"status must be one of {sorted(allowed)}")
        return v


class BiometricDeviceResponse(BaseModel):
    """Full biometric device detail."""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(..., description="Primary key")
    school_id: int = Field(..., description="Owning school")
    device_name: str = Field(..., description="Device name")
    device_ip: str | None = Field(None, description="IP address")
    device_serial: str = Field(..., description="Hardware serial number")
    location: str | None = Field(None, description="Physical location")
    status: str = Field(..., description="Device status")
    last_sync_at: datetime.datetime | None = Field(
        None, description="Last successful sync timestamp",
    )
    created_at: datetime.datetime = Field(..., description="Record creation timestamp")


# ======================================================================
# BiometricLog Ingest
# ======================================================================


class BiometricLogEntry(BaseModel):
    """Single punch event in a bulk ingest payload."""

    model_config = ConfigDict(strict=True, extra="forbid")

    biometric_user_id: str = Field(
        ..., description="User ID in the device's internal database",
    )
    log_timestamp: FlexibleDatetime = Field(
        ..., description="Timestamp of the punch event",
    )
    direction: str | None = Field(
        None, description="Punch direction: in, out, auto",
    )

    @field_validator("direction")
    @classmethod
    def validate_direction(cls, v: str | None) -> str | None:
        if v is not None:
            allowed = {"in", "out", "auto"}
            if v not in allowed:
                raise ValueError(f"direction must be one of {sorted(allowed)}")
        return v


class BiometricLogIngestRequest(BaseModel):
    """Bulk ingest of biometric punch logs from a device."""

    model_config = ConfigDict(strict=True, extra="forbid")

    device_id: int = Field(..., description="FK to biometric_devices — source device")
    logs: list[BiometricLogEntry] = Field(
        ..., min_length=1, description="List of punch events to ingest",
    )


class BiometricLogResponse(BaseModel):
    """Full biometric log entry detail."""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(..., description="Primary key")
    school_id: int = Field(..., description="Owning school")
    device_id: int | None = Field(None, description="Source device FK")
    user_id: uuid.UUID | None = Field(
        None, description="Resolved user profile ID (may be null if unmatched)",
    )
    biometric_user_id: str | None = Field(
        None, description="User ID in the device's internal database",
    )
    log_timestamp: datetime.datetime = Field(..., description="Punch timestamp")
    direction: str | None = Field(None, description="Punch direction")
    processed: bool = Field(..., description="Whether this log has been reconciled")
    created_at: datetime.datetime = Field(..., description="Record creation timestamp")


# ======================================================================
# Processing Trigger
# ======================================================================


class BiometricProcessTriggerRequest(BaseModel):
    """Trigger manual processing of unprocessed biometric logs."""

    model_config = ConfigDict(strict=True, extra="forbid")

    device_id: int = Field(
        ..., description="Process unprocessed logs for this device",
    )


class BiometricProcessResult(BaseModel):
    """Result summary from biometric log processing."""

    device_id: int = Field(..., description="Device that was processed")
    logs_processed: int = Field(..., description="Number of logs processed")
    attendance_records_created: int = Field(
        ..., description="New attendance records created",
    )
    attendance_records_updated: int = Field(
        ..., description="Existing attendance records updated",
    )
    errors: list[str] = Field(
        default_factory=list, description="Error messages encountered during processing",
    )
