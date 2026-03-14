"""
Audit Log & Login Attempt Models — Security & Compliance

``AuditLog`` tracks every significant system change (INSERT, UPDATE, DELETE)
for compliance and forensic analysis.  Maps to the ``audits`` table.

``LoginAttempt`` records authentication attempts (successes and failures)
for security monitoring and brute-force detection.
"""

from __future__ import annotations

import datetime as dt
from typing import Any
from uuid import UUID

from sqlalchemy import Boolean, DateTime, Integer, String, Text, func, BigInteger
from sqlalchemy.dialects.postgresql import INET, JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class AuditLog(Base):
    """
    System-wide audit trail.

    Maps to the ``audits`` table.

    Attributes
    ----------
    audit_id : int
        Auto-incrementing primary key.
    user_id : UUID | None
        FK → ``profiles.user_id`` (NULL for system actions).
    action_type : str
        Action type (CREATE, UPDATE, DELETE, LOGIN, etc.).
    table_name : str
        Affected database table.
    record_id : str | None
        PK of the affected record (string to support UUIDs and ints).
    old_data : dict | None
        Previous state (for UPDATE/DELETE).
    new_data : dict | None
        New state (for CREATE/UPDATE).
    action_timestamp : datetime
        When the action occurred.
    ip_address : str | None
        Caller IP address.
    """

    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True,
    )
    school_id: Mapped[int] = mapped_column(Integer, nullable=False)
    user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        nullable=True,
    )
    action: Mapped[str] = mapped_column(
        String,
        nullable=False,
        comment="CREATE | UPDATE | DELETE | LOGIN | EXPORT | etc.",
    )
    table_name: Mapped[str] = mapped_column(
        String,
        nullable=False,
        comment="Affected database table",
    )
    record_id: Mapped[str | None] = mapped_column(
        String, nullable=True,
        comment="PK of affected record (string to support UUIDs and ints)",
    )
    old_data: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB, nullable=True,
    )
    new_data: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB, nullable=True,
    )
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        comment="When the action occurred",
    )
    ip_address: Mapped[str | None] = mapped_column(INET, nullable=True)

    def __repr__(self) -> str:
        return (
            f"<AuditLog(audit_id={self.id}, action_type={self.action!r}, "
            f"table={self.table_name!r})>"
        )


class LoginAttempt(Base):
    """
    Records authentication attempts for security monitoring.

    NOT school-scoped — login attempts happen before school context is
    established.

    Attributes
    ----------
    id : int
        Auto-incrementing primary key.
    email : str
        Email address used for the login attempt.
    ip_address : str
        Source IP address.
    attempt_time : datetime
        When the attempt occurred.
    success : bool
        Whether the attempt succeeded.
    user_agent : str | None
        Browser / client user agent.
    """

    __tablename__ = "login_attempts"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )
    email: Mapped[str] = mapped_column(
        String,
        nullable=False,
        index=True,
    )
    ip_address: Mapped[str] = mapped_column(
        INET,
        nullable=False,
        index=True,
    )
    attempt_time: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    success: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default="false",
    )
    user_agent: Mapped[str | None] = mapped_column(Text, nullable=True)

    def __repr__(self) -> str:
        return (
            f"<LoginAttempt(id={self.id}, email={self.email!r}, "
            f"success={self.success})>"
        )
