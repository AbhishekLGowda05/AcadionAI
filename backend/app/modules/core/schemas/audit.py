"""
Audit Log & Login Attempt Schemas — Security & Compliance API Contracts

Both schemas are **read-only** — audit records and login attempts are
created by the system, never by client requests.

Schema inventory:
    - ``AuditLogResponse``     — single audit trail entry
    - ``AuditLogFilter``       — query filter parameters
    - ``LoginAttemptResponse``  — single authentication attempt record
"""

import datetime as dt
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

# ======================================================================
# Audit Log — Response (read-only)
# ======================================================================

class AuditLogResponse(BaseModel):
    """
    Single audit log entry.

    Exposes the audit trail for compliance and forensic analysis.
    ``old_data`` and ``new_data`` are included because admins need to
    see what changed, but the service layer should redact sensitive
    fields (e.g. encrypted columns) before populating these.
    """

    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: int
    user_id: UUID | None = None
    action: str
    table_name: str
    record_id: str | None = None
    old_data: dict[str, Any] | None = None
    new_data: dict[str, Any] | None = None
    changes: dict[str, Any] | None = None
    ip_address: str | None = None
    user_agent: str | None = None
    request_id: UUID | None = None
    created_at: dt.datetime

    @field_validator("ip_address", mode="before")
    @classmethod
    def coerce_ip_address(cls, v: Any) -> str | None:
        """Convert PostgreSQL INET (IPv4Address/IPv6Address) to string."""
        if v is None:
            return v
        return str(v)


# ======================================================================
# Audit Log — Query Filters
# ======================================================================

class AuditLogFilter(BaseModel):
    """
    Query parameters for filtering audit logs.

    ``school_id`` is injected from JWT — never from the client.
    """

    model_config = ConfigDict(extra="forbid")

    user_id: UUID | None = None
    table_name: str | None = None
    action: str | None = None
    start_date: dt.datetime | None = None
    end_date: dt.datetime | None = None
    limit: int = Field(default=100, ge=1, le=1000)
    offset: int = Field(default=0, ge=0)


# ======================================================================
# Login Attempt — Response (read-only)
# ======================================================================

class LoginAttemptResponse(BaseModel):
    """
    Single authentication attempt record.

    Used for security monitoring dashboards and brute-force detection.
    """

    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    ip_address: str
    attempt_time: dt.datetime
    success: bool
    user_agent: str | None = None

    @field_validator("ip_address", mode="before")
    @classmethod
    def coerce_ip_address(cls, v: Any) -> str:
        """Convert PostgreSQL INET (IPv4Address/IPv6Address) to string."""
        return str(v)

    @field_validator("email", mode="after")
    @classmethod
    def mask_internal_email(cls, v: str) -> str:
        """Replace @acadion.internal emails with masked version."""
        if v and "@acadion.internal" in v:
            local = v.split("@")[0]
            parts = local.rsplit(".", 1)
            if len(parts) == 2:
                username, school_id = parts
                masked_user = username[:2] + "***" if len(username) > 2 else "***"
                return f"{masked_user}.{school_id}@[internal]"
        return v
