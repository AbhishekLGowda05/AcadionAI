"""
Communication Module — TicketMessageService
============================================

Business logic for support ticket message threads.

    send_message      — Append a message to a ticket thread (append-only)
    list_messages     — Fetch the chronological thread for a ticket

Architecture rules enforced here:
    - NEVER write SQL — all DB access via repositories
    - school_id and sender_id ALWAYS sourced from JWT parameters
    - Messages are strictly append-only — no update or delete methods
    - is_internal is derived from the caller's JWT role here in the service,
      never accepted from the request body
    - Internal notes (message_type='internal_note') are excluded from
      thread results for non-staff callers — the service decides this
      from verified ``caller_role``, not router-supplied flags
    - ORM objects NEVER leave this layer — always return Response schemas
    - Services own commit(); repositories only flush()
    - Trigger push notifications as a non-critical side effect after message creation

Message type mapping:
    The ORM model stores 'message_type' enum ('user_message',
    'internal_note', 'system_event').  The response schema exposes
    'is_internal: bool' for frontend simplicity.  This service is
    the single translation point between those two representations.
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.constants import ALLOWED_ROLES
from app.core.exceptions import ExternalServiceError, InsufficientPermissionsError, InvalidDataError, ResourceNotFoundError
from app.core.logging import get_logger
from app.core.service_patterns import audit_write, log_before_raise
from app.modules.communication.constants import ROLES_CAN_INTERNAL_TICKET_MESSAGE
from app.modules.communication.repositories.ticket_message_repository import (
    TicketMessageRepository,
)
from app.modules.communication.repositories.ticket_repository import (
    TicketRepository,
)
from app.modules.communication.schemas.ticket_message import (
    TicketMessageCreate,
    TicketMessageResponse,
)
from app.modules.communication.services.notification_service import (
    NotificationService,
    schedule_fire_and_forget,
)

logger = get_logger(__name__)

# ORM message_type values
_MESSAGE_TYPE_USER = "user_message"
_MESSAGE_TYPE_INTERNAL = "internal_note"


def _normalize_and_assert_role(caller_role: str) -> str:
    role = (caller_role or "").strip()
    if not role or role not in ALLOWED_ROLES:
        exc = InsufficientPermissionsError(
            user_role=role or None,
            details={"reason": "unknown_or_missing_role"},
        )
        log_before_raise(
            logger,
            exc,
            "Caller role not allowed for ticket message operation",
            extra={"user_role": role or None},
        )
    return role


def _message_type_for_role(role: str) -> str:
    return _MESSAGE_TYPE_INTERNAL if role in ROLES_CAN_INTERNAL_TICKET_MESSAGE else _MESSAGE_TYPE_USER


class TicketMessageService:
    """
    Orchestrates all ticket message operations for a single school.

    All public methods accept school_id and sender_id as explicit parameters
    sourced from the verified JWT — they are never read from any schema body.
    """

    def __init__(
        self,
        session: AsyncSession,
        notification_service: NotificationService | None = None,
    ) -> None:
        self.session = session
        self.repo = TicketMessageRepository(session)
        self.ticket_repo = TicketRepository(session)
        self.notification_service = notification_service

    async def send_message(
        self,
        data: TicketMessageCreate,
        *,
        school_id: int,
        sender_id: str,
        caller_role: str,
    ) -> TicketMessageResponse:
        """
        Append a new message to a ticket thread.

        Messages are immutable once inserted.  This method intentionally
        has no 'update' counterpart — the append-only invariant preserves
        the integrity of the ticket audit trail.

        Internal vs user message type is derived only from ``caller_role``
        (JWT ``role``), validated against ``ALLOWED_ROLES`` and
        ``ROLES_CAN_INTERNAL_TICKET_MESSAGE``.  A client-controlled
        ``is_staff`` boolean is not accepted.

        Args:
            data:         Validated TicketMessageCreate schema.
            school_id:    Tenant key — ALWAYS from JWT.
            sender_id:    user_id UUID string — ALWAYS from JWT.
            caller_role:  JWT role string — ALWAYS from JWT.

        Returns:
            TicketMessageResponse schema.

        Raises:
            ResourceNotFoundError: If the ticket does not exist for this school.
            InvalidDataError:      If the ticket is locked or closed.
            InsufficientPermissionsError: If ``caller_role`` is missing or unknown.
        """
        role = _normalize_and_assert_role(caller_role)
        message_type = _message_type_for_role(role)

        logger.info(
            "Sending message: ticket_id=%s sender_id=%s school_id=%s caller_role=%s message_type=%s",
            data.ticket_id,
            sender_id,
            school_id,
            role,
            message_type,
        )

        ticket = await self.ticket_repo.get_ticket_by_id(data.ticket_id, school_id)
        if ticket is None:
            exc = ResourceNotFoundError(
                resource_type="Ticket",
                resource_id=str(data.ticket_id),
            )
            log_before_raise(
                logger,
                exc,
                "Ticket not found when sending message",
                extra={
                    "ticket_id": data.ticket_id,
                    "school_id": school_id,
                    "actor_id": sender_id,
                },
            )

        if ticket.is_locked:
            exc = InvalidDataError(
                message="This ticket is locked and is not accepting new messages.",
            )
            log_before_raise(
                logger,
                exc,
                "Attempt to message a locked ticket",
                extra={
                    "ticket_id": data.ticket_id,
                    "school_id": school_id,
                    "actor_id": sender_id,
                },
            )

        if ticket.status == "closed":
            exc = InvalidDataError(
                message="This ticket is closed. Reopen it before sending new messages.",
            )
            log_before_raise(
                logger,
                exc,
                "Attempt to message a closed ticket",
                extra={
                    "ticket_id": data.ticket_id,
                    "school_id": school_id,
                    "actor_id": sender_id,
                },
            )

        payload = {
            "school_id": school_id,
            "ticket_id": data.ticket_id,
            "sender_id": sender_id,
            "message": data.message,
            "attachment_urls": data.attachment_urls or None,
            "message_type": message_type,
            "is_read": False,
        }

        message = await self.repo.create_message(payload)

        await self.session.commit()

        audit_write(
            logger,
            action_type="ticket_message_created",
            actor_id=sender_id,
            resource_id=str(message.id),
            school_id=school_id,
            ticket_id=str(data.ticket_id),
            message_type=message_type,
        )

        logger.info(
            "Message sent: message_id=%s ticket_id=%s school_id=%s message_type=%s",
            message.id,
            data.ticket_id,
            school_id,
            message_type,
        )

        if not settings.is_feature_enabled("notifications"):
            logger.info(
                "notification_skipped",
                extra={
                    "reason": "feature_disabled",
                    "channel": "ticket_message",
                    "school_id": school_id,
                    "ticket_id": data.ticket_id,
                    "message_id": message.id,
                },
            )
        elif self.notification_service is None:
            logger.info(
                "notification_skipped",
                extra={
                    "reason": "notification_service_missing",
                    "channel": "ticket_message",
                    "school_id": school_id,
                    "ticket_id": data.ticket_id,
                    "message_id": message.id,
                },
            )
        elif not message or not message.id:
            logger.warning(
                "notification_skipped",
                extra={
                    "reason": "invalid_payload",
                    "detail": "missing_message_instance_or_id",
                    "channel": "ticket_message",
                    "ticket_id": str(data.ticket_id),
                    "school_id": school_id,
                },
            )
        elif not data.message or not str(data.message).strip():
            logger.warning(
                "notification_skipped",
                extra={
                    "reason": "invalid_payload",
                    "detail": "empty_message_body",
                    "channel": "ticket_message",
                    "ticket_id": str(data.ticket_id),
                    "school_id": school_id,
                },
            )
        elif not (sender_id or "").strip():
            logger.warning(
                "notification_skipped",
                extra={
                    "reason": "invalid_payload",
                    "detail": "empty_sender_id",
                    "channel": "ticket_message",
                    "ticket_id": str(data.ticket_id),
                    "school_id": school_id,
                    "message_id": message.id,
                },
            )
        else:
            preview = str(data.message).strip()[:200]
            schedule_fire_and_forget(
                lambda: self._send_ticket_message_notification(
                    school_id=school_id,
                    ticket_id=str(data.ticket_id),
                    message=preview,
                    message_id=str(message.id),
                    sender_id=str(sender_id).strip(),
                ),
                context={
                    "channel": "ticket_message",
                    "school_id": school_id,
                    "ticket_id": str(data.ticket_id),
                    "message_id": str(message.id),
                    "sender_id": str(sender_id).strip(),
                },
            )

        return self._to_response(message)

    async def _send_ticket_message_notification(
        self,
        school_id: int,
        ticket_id: str,
        message: str,
        message_id: str,
        sender_id: str,
    ) -> None:
        if self.notification_service is None:
            logger.info(
                "notification_skipped",
                extra={
                    "reason": "notification_service_missing",
                    "channel": "ticket_message",
                    "school_id": school_id,
                    "ticket_id": ticket_id,
                    "message_id": message_id,
                    "sender_id": sender_id,
                },
            )
            return

        try:
            await self.notification_service.send_ticket_message_notification(
                school_id=school_id,
                ticket_id=ticket_id,
                message=message,
                message_id=message_id,
                sender_id=sender_id,
            )
        except ExternalServiceError:
            return

    async def list_messages(
        self,
        ticket_id: int,
        *,
        school_id: int,
        caller_role: str,
        viewer_id: str,
    ) -> list[TicketMessageResponse]:
        """
        Fetch the chronological message thread for a ticket.

        Internal notes are included only when ``caller_role`` is in
        ``ROLES_CAN_INTERNAL_TICKET_MESSAGE``.  This is derived in the
        service from the JWT role — not from a client-controlled flag.

        Args:
            ticket_id:     Primary key of the ticket.
            school_id:     Tenant key — ALWAYS from JWT.
            caller_role:   JWT role — ALWAYS from JWT.
            viewer_id:     JWT user_id — ALWAYS from JWT.

        Returns:
            Chronologically ordered list of TicketMessageResponse schemas.

        Raises:
            ResourceNotFoundError: If the ticket does not exist for this school.
            InsufficientPermissionsError: If ``caller_role`` is missing or unknown.
        """
        role = _normalize_and_assert_role(caller_role)
        include_internal = role in ROLES_CAN_INTERNAL_TICKET_MESSAGE

        logger.info(
            "Listing messages: ticket_id=%s school_id=%s caller_role=%s include_internal=%s",
            ticket_id,
            school_id,
            role,
            include_internal,
        )

        ticket = await self.ticket_repo.get_ticket_by_id(ticket_id, school_id)
        if ticket is None:
            exc = ResourceNotFoundError(
                resource_type="Ticket",
                resource_id=str(ticket_id),
            )
            log_before_raise(
                logger,
                exc,
                "Ticket not found when listing messages",
                extra={
                    "ticket_id": ticket_id,
                    "school_id": school_id,
                    "actor_id": viewer_id,
                },
            )

        messages = await self.repo.get_messages_for_ticket(
            ticket_id,
            school_id,
            include_internal=include_internal,
        )

        logger.info(
            "Messages listed: ticket_id=%s count=%d school_id=%s",
            ticket_id,
            len(messages),
            school_id,
        )
        return [self._to_response(m) for m in messages]

    @staticmethod
    def _to_response(message) -> TicketMessageResponse:
        is_internal = message.message_type == _MESSAGE_TYPE_INTERNAL

        return TicketMessageResponse(
            id=message.id,
            ticket_id=message.ticket_id,
            sender_id=str(message.sender_id) if message.sender_id is not None else None,
            message=message.message,
            attachment_urls=message.attachment_urls,
            is_internal=is_internal,
            is_read=message.is_read,
            created_at=message.created_at,
            edited_at=None,
        )
