"""
Communication Module — Centralised Dependencies
================================================

Single source of truth for ALL shared FastAPI dependencies in the
Communication module.  Every router must import from here — no local
redefinitions allowed.

Auth / context helpers:

    get_comm_user         — Any authenticated user with module access.
    get_comm_staff_user   — Staff, teacher, admin or super_admin.
    get_comm_admin_user   — Admin or super_admin only.

Service providers (dependency-injected factories):

    get_announcement_service      — AnnouncementService (no push notifications)
    get_ticket_service             — TicketService
    get_message_reaction_service   — MessageReactionService
    get_ticket_message_service     — TicketMessageService (with NotificationService)
    get_ticket_participant_service — TicketParticipantService

Design rules:
    - ALL helpers are defined ONCE here and imported by routers.
    - Service factories follow the pattern established in the project:
        def get_<name>_service(db: AsyncSession = Depends(get_db)) -> <Type>
    - TicketMessageService is the only service that requires an additional
      dependency (NotificationService / FCMClient); this is composed here.
    - AnnouncementService accepts an optional notification_service; the router
      layer does NOT wire push notifications — fire-and-forget notification
      dispatch is left to the service's internal caller path only.
"""

from __future__ import annotations

from typing import Any

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.dependencies.auth import require_role
from app.dependencies.module_guard import require_module
from app.modules.communication.services.announcement_service import AnnouncementService
from app.modules.communication.services.message_reaction_service import (
    MessageReactionService,
)
from app.modules.communication.services.notification_service import (
    NotificationService,
    get_notification_service,
)
from app.modules.communication.services.ticket_message_service import (
    TicketMessageService,
)
from app.modules.communication.services.ticket_participant_service import (
    TicketParticipantService,
)
from app.modules.communication.services.ticket_service import TicketService


# ── Auth / context helpers ────────────────────────────────────────────────────


async def get_comm_user(
    ctx: dict[str, Any] = Depends(require_module("communication")),
) -> dict[str, Any]:
    """Any authenticated user with the communication module enabled."""
    return ctx["user"]


async def get_comm_staff_user(
    _: dict[str, Any] = Depends(require_module("communication")),
    user: dict[str, Any] = Depends(
        require_role(["admin", "super_admin", "teacher", "staff"])
    ),
) -> dict[str, Any]:
    """Staff-level user (admin, super_admin, teacher, staff) with communication module enabled."""
    return user


async def get_comm_admin_user(
    _: dict[str, Any] = Depends(require_module("communication")),
    user: dict[str, Any] = Depends(require_role(["admin", "super_admin"])),
) -> dict[str, Any]:
    """Admin or super_admin with the communication module enabled."""
    return user


# ── Service providers ─────────────────────────────────────────────────────────


def get_announcement_service(
    db: AsyncSession = Depends(get_db),
) -> AnnouncementService:
    """
    AnnouncementService without push notification wiring.

    Notification dispatch is handled inside the service via an optional
    notification_service argument.  The router layer does not wire FCM —
    the service degrades gracefully when notification_service is None.
    """
    return AnnouncementService(session=db)


def get_ticket_service(
    db: AsyncSession = Depends(get_db),
) -> TicketService:
    """TicketService — no auxiliary dependencies required."""
    return TicketService(session=db)


def get_message_reaction_service(
    db: AsyncSession = Depends(get_db),
) -> MessageReactionService:
    """MessageReactionService — no auxiliary dependencies required."""
    return MessageReactionService(session=db)


def get_ticket_message_service(
    db: AsyncSession = Depends(get_db),
    notification_svc: NotificationService = Depends(get_notification_service),
) -> TicketMessageService:
    """
    TicketMessageService wired with NotificationService.

    FCM is resolved via get_notification_service (which in turn resolves
    get_fcm_client) — a single dependency chain, no manual construction.
    """
    return TicketMessageService(session=db, notification_service=notification_svc)


def get_ticket_participant_service(
    db: AsyncSession = Depends(get_db),
) -> TicketParticipantService:
    """TicketParticipantService — no auxiliary dependencies required."""
    return TicketParticipantService(session=db)
