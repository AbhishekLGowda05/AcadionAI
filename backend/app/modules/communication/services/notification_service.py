"""
Communication Module — NotificationService
==========================================

NotificationService acts as the bridge between business logic
(announcements, tickets, etc.) and the FCM infrastructure layer.

Responsibilities:
    - Build FCM topic names via build_school_fcm_topic (school-scoped)
    - Dispatch push notifications via FCMClient
    - Provide reusable notification methods for other services

Non-responsibilities (handled elsewhere):
    - Firebase initialisation (FCMClient handles this lazily)
    - DB access or repository calls
    - HTTP request/response handling
    - Audience resolution (handled at topic subscription level)
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import Depends

from app.core.config import settings
from app.core.logging import get_logger
from app.core.service_patterns import (
    allow_notification_external,
    audit_write,
    retry_external_async,
)
from app.infrastructure.fcm_client import FCMClient, get_fcm_client

logger = get_logger(__name__)

FCM_TOPIC_SEGMENT_ANNOUNCEMENTS = "announcements"
FCM_TOPIC_SEGMENT_TICKETS = "tickets"
DEFAULT_TICKET_MESSAGE_NOTIFICATION_TITLE = "New message on your ticket"

_TICKET_NOTIF_WINDOW_SEC = 1.0
_TICKET_NOTIF_BURST_THRESHOLD = 18
_TICKET_NOTIF_DEBOUNCE_SEC = 0.2
_ticket_notif_lock = asyncio.Lock()
_ticket_notif_times: list[float] = []

_FCM_RETRY_DELAY_SEC = 0.25


def build_school_fcm_topic(*, school_id: int, topic_segment: str) -> str:
    seg = (topic_segment or "").strip()
    if not seg:
        raise ValueError("topic_segment must be a non-empty string")
    return f"school-{school_id}-{seg}"


def _normalize_notification_data(data: dict[str, Any] | None) -> dict[str, str]:
    out: dict[str, str] = {}
    for k, v in (data or {}).items():
        key = str(k).strip()
        if not key:
            continue
        out[key] = "" if v is None else str(v)
    return out


def _validate_non_empty_id(name: str, value: str) -> str | None:
    s = (value or "").strip()
    if not s:
        return f"{name} must be a non-empty string"
    return None


def _validate_title_body(title: str, body: str) -> str | None:
    if not (title or "").strip():
        return "title must not be empty"
    if not (body or "").strip():
        return "body must not be empty"
    return None


async def _maybe_debounce_ticket_notification_burst() -> None:
    async with _ticket_notif_lock:
        now = time.monotonic()
        cutoff = now - _TICKET_NOTIF_WINDOW_SEC
        global _ticket_notif_times
        _ticket_notif_times = [t for t in _ticket_notif_times if t >= cutoff]
        if len(_ticket_notif_times) >= _TICKET_NOTIF_BURST_THRESHOLD:
            await asyncio.sleep(_TICKET_NOTIF_DEBOUNCE_SEC)
        _ticket_notif_times.append(time.monotonic())


def schedule_fire_and_forget(
    factory: Callable[[], Awaitable[None]],
    *,
    context: dict[str, Any],
) -> None:
    async def _runner() -> None:
        try:
            await factory()
        except Exception as exc:
            logger.exception(
                "notification_background_task_failed",
                extra={**context, "exc_type": type(exc).__name__},
            )

    asyncio.create_task(_runner())


class NotificationService:

    def __init__(self, fcm_client: FCMClient) -> None:
        self.fcm = fcm_client

    async def send_announcement_notification(
        self,
        school_id: int,
        title: str,
        body: str,
        announcement_id: str,
    ) -> str | None:
        if not settings.is_feature_enabled("notifications"):
            logger.info(
                "notification_skipped",
                extra={
                    "reason": "feature_disabled",
                    "channel": "announcement",
                    "school_id": school_id,
                },
            )
            return None

        err = _validate_title_body(title, body)
        if err:
            logger.warning(
                "notification_skipped",
                extra={
                    "reason": "invalid_payload",
                    "detail": err,
                    "channel": "announcement",
                    "school_id": school_id,
                },
            )
            return None

        id_err = _validate_non_empty_id("announcement_id", announcement_id)
        if id_err:
            logger.warning(
                "notification_skipped",
                extra={
                    "reason": "invalid_payload",
                    "detail": id_err,
                    "channel": "announcement",
                    "school_id": school_id,
                },
            )
            return None

        if not await allow_notification_external(school_id):
            logger.warning(
                "notification_skipped",
                extra={
                    "reason": "rate_limited",
                    "channel": "announcement",
                    "school_id": school_id,
                },
            )
            return None

        topic = build_school_fcm_topic(
            school_id=school_id,
            topic_segment=FCM_TOPIC_SEGMENT_ANNOUNCEMENTS,
        )
        data = _normalize_notification_data(
            {
                "type": "announcement",
                "announcement_id": announcement_id,
            }
        )

        logger.info(
            "Sending announcement notification",
            extra={
                "school_id": school_id,
                "topic": topic,
                "announcement_id": announcement_id,
            },
        )

        async def _send() -> str | None:
            return await self.fcm.send_to_topic(
                topic=topic,
                title=title.strip(),
                body=body.strip(),
                data=data,
            )

        message_id = await retry_external_async(
            _send,
            op_name="fcm_announcement",
            lg=logger,
            max_attempts=settings.HTTP_MAX_RETRIES,
            delay_sec=_FCM_RETRY_DELAY_SEC,
        )

        audit_write(
            logger,
            action_type="push_notification_sent",
            actor_id="system",
            resource_id=str(announcement_id),
            school_id=school_id,
            channel="announcement",
            message_id=str(message_id) if message_id else None,
        )

        logger.info(
            "Announcement notification sent",
            extra={
                "school_id": school_id,
                "topic": topic,
                "message_id": message_id,
            },
        )
        return message_id

    async def send_ticket_message_notification(
        self,
        school_id: int,
        ticket_id: str,
        message: str,
        *,
        message_id: str,
        sender_id: str,
        title: str | None = None,
    ) -> str | None:
        if not settings.is_feature_enabled("notifications"):
            logger.info(
                "notification_skipped",
                extra={
                    "reason": "feature_disabled",
                    "channel": "ticket_message",
                    "school_id": school_id,
                    "ticket_id": ticket_id,
                },
            )
            return None

        resolved_title = (title if title is not None else DEFAULT_TICKET_MESSAGE_NOTIFICATION_TITLE).strip()
        err = _validate_title_body(resolved_title, message)
        if err:
            logger.warning(
                "notification_skipped",
                extra={
                    "reason": "invalid_payload",
                    "detail": err,
                    "channel": "ticket_message",
                    "school_id": school_id,
                    "ticket_id": ticket_id,
                },
            )
            return None

        id_err = _validate_non_empty_id("ticket_id", ticket_id)
        if id_err:
            logger.warning(
                "notification_skipped",
                extra={
                    "reason": "invalid_payload",
                    "detail": id_err,
                    "channel": "ticket_message",
                    "school_id": school_id,
                    "ticket_id": ticket_id,
                },
            )
            return None

        mid_err = _validate_non_empty_id("message_id", message_id)
        if mid_err:
            logger.warning(
                "notification_skipped",
                extra={
                    "reason": "invalid_payload",
                    "detail": mid_err,
                    "channel": "ticket_message",
                    "school_id": school_id,
                    "ticket_id": ticket_id,
                },
            )
            return None

        sid_err = _validate_non_empty_id("sender_id", sender_id)
        if sid_err:
            logger.warning(
                "notification_skipped",
                extra={
                    "reason": "invalid_payload",
                    "detail": sid_err,
                    "channel": "ticket_message",
                    "school_id": school_id,
                    "ticket_id": ticket_id,
                },
            )
            return None

        if not await allow_notification_external(school_id):
            logger.warning(
                "notification_skipped",
                extra={
                    "reason": "rate_limited",
                    "channel": "ticket_message",
                    "school_id": school_id,
                    "ticket_id": ticket_id,
                },
            )
            return None

        await _maybe_debounce_ticket_notification_burst()

        topic = build_school_fcm_topic(
            school_id=school_id,
            topic_segment=FCM_TOPIC_SEGMENT_TICKETS,
        )
        data = _normalize_notification_data(
            {
                "type": "ticket_message",
                "ticket_id": ticket_id.strip(),
                "message_id": message_id.strip(),
                "sender_id": sender_id.strip(),
            }
        )

        logger.info(
            "Sending ticket message notification",
            extra={
                "school_id": school_id,
                "topic": topic,
                "ticket_id": ticket_id,
                "message_id": message_id,
                "sender_id": sender_id,
            },
        )

        async def _send() -> str | None:
            return await self.fcm.send_to_topic(
                topic=topic,
                title=resolved_title,
                body=message.strip(),
                data=data,
            )

        fcm_message_id = await retry_external_async(
            _send,
            op_name="fcm_ticket_message",
            lg=logger,
            max_attempts=settings.HTTP_MAX_RETRIES,
            delay_sec=_FCM_RETRY_DELAY_SEC,
        )

        audit_write(
            logger,
            action_type="push_notification_sent",
            actor_id=sender_id.strip(),
            resource_id=message_id.strip(),
            school_id=school_id,
            channel="ticket_message",
            ticket_id=ticket_id.strip(),
            fcm_message_id=str(fcm_message_id) if fcm_message_id else None,
        )

        logger.info(
            "Ticket message notification sent",
            extra={
                "school_id": school_id,
                "topic": topic,
                "message_id": fcm_message_id,
            },
        )
        return fcm_message_id


def get_notification_service(
    fcm: FCMClient = Depends(get_fcm_client),
) -> NotificationService:
    return NotificationService(fcm)
