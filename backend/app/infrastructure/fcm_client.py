"""
Firebase Cloud Messaging (FCM) Client — Push Notification Infrastructure

Async-safe wrapper around firebase-admin (synchronous SDK).
All blocking calls offloaded via asyncio.to_thread.

Provides:
    - send_to_topic  — Broadcast notification to a subscribed topic
    - send_to_token  — Unicast notification to a specific device token

Configuration:
    FCM_PROJECT_ID        — Firebase project identifier
    FCM_CREDENTIALS_PATH  — Path to service account JSON file

Usage::

    from app.infrastructure.fcm_client import FCMClient

    client = FCMClient()
    message_id = await client.send_to_topic(
        topic="school-42-announcements",
        title="New Announcement",
        body="Please check the notice board.",
        data={"announcement_id": "123"},
    )
"""

from __future__ import annotations

import asyncio
import threading
from typing import Any

import firebase_admin
from firebase_admin import credentials, messaging
from firebase_admin.exceptions import FirebaseError

from app.core.config import settings
from app.core.exceptions import ExternalServiceError
from app.core.logging import get_logger

logger = get_logger(__name__)

_FCM_SEND_TIMEOUT_SEC: float = 30.0
_FCM_MAX_RETRIES: int = 2
_INIT_LOCK = threading.Lock()


def _normalize_fcm_data_payload(raw: dict[str, Any] | None) -> dict[str, str]:
    out: dict[str, str] = {}
    for k, v in (raw or {}).items():
        key = str(k).strip()
        if not key:
            continue
        out[key] = "" if v is None else str(v)
    return out


class FCMClient:
    """
    Async-safe Firebase Cloud Messaging client.

    Wraps firebase-admin (synchronous) using asyncio.to_thread.
    Firebase app initialisation is process-wide, concurrency-safe, and
    occurs at most once (double-checked locking + firebase_admin singleton).
    """

    _firebase_app: firebase_admin.App | None = None

    def __init__(self) -> None:
        path = (settings.FCM_CREDENTIALS_PATH or "").strip()
        project = (settings.FCM_PROJECT_ID or "").strip()
        if not path:
            raise ExternalServiceError(
                service_name="Firebase FCM",
                details={"reason": "FCM_CREDENTIALS_PATH is not configured"},
            )
        if not project:
            raise ExternalServiceError(
                service_name="Firebase FCM",
                details={"reason": "FCM_PROJECT_ID is not configured"},
            )

    def _get_app(self) -> firebase_admin.App:
        if FCMClient._firebase_app is not None:
            return FCMClient._firebase_app

        path = (settings.FCM_CREDENTIALS_PATH or "").strip()
        project = (settings.FCM_PROJECT_ID or "").strip()

        with _INIT_LOCK:
            if FCMClient._firebase_app is not None:
                return FCMClient._firebase_app

            try:
                FCMClient._firebase_app = firebase_admin.get_app()
                logger.info("Firebase app reused (existing default app)")
                return FCMClient._firebase_app
            except ValueError:
                pass

            try:
                cred = credentials.Certificate(path)
                FCMClient._firebase_app = firebase_admin.initialize_app(
                    cred,
                    options={"projectId": project},
                )
                logger.info(
                    "Firebase app initialised (project_id=%s)",
                    project,
                )
            except (ValueError, FileNotFoundError) as exc:
                raise ExternalServiceError(
                    service_name="Firebase FCM",
                    details={
                        "reason": "Firebase app initialisation failed",
                        "error": str(exc),
                        "credentials_path": path,
                    },
                ) from exc
            except Exception as exc:
                raise ExternalServiceError(
                    service_name="Firebase FCM",
                    details={
                        "reason": "Unexpected error during Firebase initialisation",
                        "error": str(exc),
                    },
                ) from exc

            return FCMClient._firebase_app

    def _send_sync(self, message: messaging.Message) -> str:
        """
        Execute messaging.send() synchronously.

        Intended to be called via asyncio.to_thread — never call directly
        from async code.
        """
        self._get_app()
        try:
            message_id: str = messaging.send(message)
            return message_id
        except FirebaseError as exc:
            raise ExternalServiceError(
                service_name="Firebase FCM",
                details={
                    "reason": "FCM send failed",
                    "firebase_code": exc.code,
                    "error": str(exc),
                },
            ) from exc
        except Exception as exc:
            raise ExternalServiceError(
                service_name="Firebase FCM",
                details={
                    "reason": "Unexpected error during FCM send",
                    "error": str(exc),
                },
            ) from exc

    async def _send_with_timeout_and_retries(self, message: messaging.Message) -> str:
        attempts = 1 + _FCM_MAX_RETRIES
        for attempt in range(attempts):
            try:
                return await asyncio.wait_for(
                    asyncio.to_thread(self._send_sync, message),
                    timeout=_FCM_SEND_TIMEOUT_SEC,
                )
            except asyncio.TimeoutError as exc:
                last_exc = ExternalServiceError(
                    service_name="Firebase FCM",
                    details={
                        "reason": "FCM send timed out",
                        "timeout_sec": _FCM_SEND_TIMEOUT_SEC,
                        "attempt": attempt + 1,
                    },
                )
                last_exc.__cause__ = exc
                if attempt + 1 < attempts:
                    await asyncio.sleep(0.2 * (2**attempt))
                    continue
                raise last_exc
            except ExternalServiceError:
                if attempt + 1 < attempts:
                    await asyncio.sleep(0.2 * (2**attempt))
                    continue
                logger.error(
                    "FCM send failed after retries: attempts=%s",
                    attempt + 1,
                )
                raise

    async def send_to_topic(
        self,
        topic: str,
        title: str,
        body: str,
        data: dict[str, Any] | None = None,
    ) -> str:
        """
        Send a push notification to all devices subscribed to *topic*.

        *data* is normalised to dict[str, str]; all values are stringified.
        """
        payload_data = _normalize_fcm_data_payload(data)
        message = messaging.Message(
            notification=messaging.Notification(title=title, body=body),
            data=payload_data,
            topic=topic,
        )

        message_id: str = await self._send_with_timeout_and_retries(message)
        logger.info(
            "FCM topic notification sent: topic=%s message_id=%s",
            topic,
            message_id,
        )
        return message_id

    async def send_to_token(
        self,
        token: str,
        title: str,
        body: str,
        data: dict[str, Any] | None = None,
    ) -> str:
        """
        Send a push notification to a specific device registration token.

        *data* is normalised to dict[str, str]; all values are stringified.
        """
        masked_token = f"...{token[-8:]}" if len(token) > 8 else "***"

        payload_data = _normalize_fcm_data_payload(data)
        message = messaging.Message(
            notification=messaging.Notification(title=title, body=body),
            data=payload_data,
            token=token,
        )

        message_id: str = await self._send_with_timeout_and_retries(message)
        logger.info(
            "FCM token notification sent: token=%s message_id=%s",
            masked_token,
            message_id,
        )
        return message_id


_fcm_client_instance: FCMClient | None = None


def get_fcm_client() -> FCMClient:
    """
    FastAPI dependency that returns a singleton ``FCMClient`` instance.

    Usage::

        @router.post("/notify")
        async def notify(
            fcm: Annotated[FCMClient, Depends(get_fcm_client)],
        ):
            await fcm.send_to_topic(topic=..., title=..., body=...)
    """
    global _fcm_client_instance
    if _fcm_client_instance is None:
        _fcm_client_instance = FCMClient()
    return _fcm_client_instance
