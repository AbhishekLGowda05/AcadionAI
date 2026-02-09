"""
Audit Log & Login Attempt Models — Security & Compliance

``AuditLog`` tracks every significant system change (INSERT, UPDATE, DELETE)
for compliance and forensic analysis.  This is a **partitioned table** —
monthly partitions are managed by PostgreSQL.

``LoginAttempt`` records authentication attempts (successes and failures)
for security monitoring and brute-force detection.
"""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING, Any
from uuid import UUID

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import INET, JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.modules.core.models.school import School


class AuditLog(Base):
    """
    System-wide audit trail.

    **Partitioned table** — composite PK ``(id, created_at)`` enables
    partition pruning by date range.

    Attributes
    ----------
    id : int
        Auto-incrementing (shared sequence).
    school_id : int
        FK → ``schools.school_id``.
    user_id : UUID | None
        FK → ``profiles.user_id`` (NULL for system actions).
    action : str
        Action type (CREATE, UPDATE, DELETE, LOGIN, etc.).
    table_name : str
        Affected database table.
    record_id : str | None
        PK of the affected record (string to support UUIDs and ints).
    old_data : dict | None
        Previous state (for UPDATE/DELETE).
    new_data : dict | None
        New state (for CREATE/UPDATE).
    changes : dict | None
        Diff of changed fields.
    ip_address : str | None
        Caller IP address.
    user_agent : str | None
        HTTP User-Agent header.
    request_id : UUID | None
        Request correlation ID.
    created_at : datetime
        Part of composite PK for partitioning.
    """

    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        primary_key=True,
        server_default=func.now(),
        comment="Part of composite PK — enables partition pruning",
    )
    school_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("schools.school_id"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("profiles.user_id"),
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
    changes: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB, nullable=True,
    )
    ip_address: Mapped[str | None] = mapped_column(INET, nullable=True)
    user_agent: Mapped[str | None] = mapped_column(Text, nullable=True)
    request_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), nullable=True,
    )

    # ------------------------------------------------------------------
    # Relationships
    # ------------------------------------------------------------------
    school: Mapped[School] = relationship(
        "School",
        back_populates="audit_logs",
        lazy="noload",
    )

    def __repr__(self) -> str:
        return (
            f"<AuditLog(id={self.id}, action={self.action!r}, "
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
