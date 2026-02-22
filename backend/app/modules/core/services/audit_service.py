"""
Audit Service — Audit Trail & Login Attempt Tracking

Provides **read-only** queries for audit logs and login attempts,
plus an internal ``write_audit_log`` helper used by other services.

Business rules
--------------
- ``audit_logs`` is a **partitioned table**.  Every query MUST include
  a date-range filter so PostgreSQL can prune partitions.
- ``login_attempts`` is a **global** table (pre-authentication — no
  ``school_id``).
- Audit log queries are tenant-isolated by ``school_id``.
- Sensitive fields (encrypted columns) are redacted from
  ``old_data`` / ``new_data`` before storage.

Transaction ownership
---------------------
Read methods do **not** commit — they only SELECT.
``write_audit_log`` and ``log_login_attempt`` **flush** only;
the calling service is responsible for committing.
"""

from __future__ import annotations

import datetime as dt
import logging
from typing import TYPE_CHECKING, Any
from uuid import UUID

from app.core.exceptions import InvalidDataError, ResourceNotFoundError
from app.modules.core.repositories import AuditRepository
from app.modules.core.schemas import (
    AuditLogFilter,
    AuditLogResponse,
    LoginAttemptResponse,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

# Fields that must never appear in audit data payloads
_REDACTED_FIELDS = frozenset({
    "api_key_encrypted",
    "api_secret_encrypted",
    "webhook_secret_encrypted",
    "active_key",
    "previous_key",
    "aadhaar_encrypted",
    "razorpay_key_encrypted",
    "razorpay_secret_encrypted",
    "password_hash",
})


class AuditService:
    """Read-only audit log queries and internal audit-write helper."""

    __slots__ = ("session", "audit_repo")

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.audit_repo = AuditRepository(session)

    # ==================================================================
    # Audit Log Queries (read-only, school-scoped)
    # ==================================================================

    async def list_audit_logs(
        self,
        filters: AuditLogFilter,
        current_user: dict[str, Any],
    ) -> list[AuditLogResponse]:
        """
        List audit logs for the caller's school.

        A date-range filter is required so PostgreSQL can prune
        partitions.  If not supplied, defaults to the last 30 days.
        """
        school_id: int = current_user["school_id"]

        start_date = filters.start_date
        end_date = filters.end_date

        # Default: last 30 days for partition pruning
        if start_date is None and end_date is None:
            end_date = dt.datetime.now(dt.timezone.utc)
            start_date = end_date - dt.timedelta(days=30)

        logs = await self.audit_repo.list_audit_logs(
            school_id=school_id,
            limit=filters.limit,
            offset=filters.offset,
            user_id=filters.user_id,
            table_name=filters.table_name,
            action=filters.action,
            start_date=start_date,
            end_date=end_date,
        )
        return [AuditLogResponse.model_validate(log) for log in logs]

    async def count_audit_logs(
        self,
        filters: AuditLogFilter,
        current_user: dict[str, Any],
    ) -> int:
        """Count audit log entries matching the given filters."""
        school_id: int = current_user["school_id"]

        start_date = filters.start_date
        end_date = filters.end_date
        if start_date is None and end_date is None:
            end_date = dt.datetime.now(dt.timezone.utc)
            start_date = end_date - dt.timedelta(days=30)

        return await self.audit_repo.count_audit_logs(
            school_id=school_id,
            user_id=filters.user_id,
            table_name=filters.table_name,
            action=filters.action,
            start_date=start_date,
            end_date=end_date,
        )

    async def get_record_history(
        self,
        table_name: str,
        record_id: str,
        current_user: dict[str, Any],
    ) -> list[AuditLogResponse]:
        """Get the full change history for a specific record."""
        school_id: int = current_user["school_id"]
        logs = await self.audit_repo.get_record_history(
            school_id, table_name, record_id,
        )
        if not logs:
            raise ResourceNotFoundError(
                resource_type="AuditLog",
                resource_id=f"{table_name}:{record_id}",
            )
        return [AuditLogResponse.model_validate(log) for log in logs]

    async def list_user_actions(
        self,
        user_id: UUID,
        current_user: dict[str, Any],
        limit: int = 50,
    ) -> list[AuditLogResponse]:
        """Get recent audit log entries for a specific user."""
        school_id: int = current_user["school_id"]
        logs = await self.audit_repo.list_user_actions(
            school_id, user_id, limit=limit,
        )
        return [AuditLogResponse.model_validate(log) for log in logs]

    # ==================================================================
    # Login Attempt Tracking (global — no school_id)
    # ==================================================================

    async def log_login_attempt(
        self,
        email: str,
        ip_address: str,
        success: bool,
        user_agent: str | None = None,
    ) -> LoginAttemptResponse:
        """
        Record a login attempt (successful or failed).

        This is pre-authentication — no ``current_user`` context.
        The calling auth service must commit the transaction.
        """
        try:
            attempt = await self.audit_repo.log_login_attempt({
                "email": email,
                "ip_address": ip_address,
                "success": success,
                "user_agent": user_agent,
                "attempt_time": dt.datetime.now(dt.timezone.utc),
            })
            await self.session.commit()
            logger.debug(
                "Login attempt logged: email=%s success=%s ip=%s",
                email, success, ip_address,
            )
            return LoginAttemptResponse.model_validate(attempt)
        except Exception:
            await self.session.rollback()
            logger.exception("Failed to log login attempt for %s", email)
            raise

    async def list_recent_login_attempts(
        self,
        email: str,
        hours: int = 24,
        current_user: dict[str, Any] | None = None,
    ) -> list[LoginAttemptResponse]:
        """Get recent login attempts for an email address.

        Args:
            email: Email to filter by.
            hours: Lookback window.
            current_user: If supplied, the caller's ``user_id`` is
                forwarded as ``owner_id`` so the repository can apply
                super-admin ownership scoping in the future.
        """
        owner_id: UUID | None = None
        if current_user is not None:
            owner_id = UUID(current_user["user_id"])

        attempts = await self.audit_repo.list_recent_login_attempts(
            email, hours=hours, owner_id=owner_id,
        )
        return [LoginAttemptResponse.model_validate(a) for a in attempts]

    async def count_failed_attempts(
        self,
        email: str,
        ip_address: str,
        minutes: int = 15,
    ) -> int:
        """Count recent failed login attempts for brute-force detection."""
        return await self.audit_repo.count_failed_attempts(
            email, ip_address, minutes=minutes,
        )

    # ==================================================================
    # Internal Audit Writer (used by other services)
    # ==================================================================

    async def write_audit_log(
        self,
        school_id: int,
        user_id: UUID,
        action: str,
        table_name: str,
        record_id: str | None = None,
        old_data: dict[str, Any] | None = None,
        new_data: dict[str, Any] | None = None,
        changes: dict[str, Any] | None = None,
        ip_address: str | None = None,
        user_agent: str | None = None,
        request_id: UUID | None = None,
    ) -> None:
        """
        Write an audit log entry.

        This method only **flushes** — the calling service owns the
        transaction and must commit.

        Sensitive fields are automatically redacted from data payloads.
        """
        if not action:
            raise InvalidDataError(message="Audit action must not be empty")

        # Redact sensitive fields
        clean_old = _redact(old_data) if old_data else None
        clean_new = _redact(new_data) if new_data else None
        clean_changes = _redact(changes) if changes else None

        await self.audit_repo.log_action({
            "school_id": school_id,
            "user_id": user_id,
            "action": action,
            "table_name": table_name,
            "record_id": record_id,
            "old_data": clean_old,
            "new_data": clean_new,
            "changes": clean_changes,
            "ip_address": ip_address,
            "user_agent": user_agent,
            "request_id": request_id,
            "created_at": dt.datetime.now(dt.timezone.utc),
        })


def _redact(data: dict[str, Any]) -> dict[str, Any]:
    """Remove sensitive fields from an audit data payload."""
    return {
        k: ("***REDACTED***" if k in _REDACTED_FIELDS else v)
        for k, v in data.items()
    }
