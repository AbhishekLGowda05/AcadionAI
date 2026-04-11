"""
Communication Module — Announcement Service
============================================

AnnouncementService orchestrates all business logic for announcements.

Responsibilities:
    - Enforce school-scoped access on every operation
    - Delegate all SQL to AnnouncementRepository
    - Own the transaction boundary (commit after successful mutation)
    - Return Pydantic response schemas — never ORM instances
    - Trigger push notifications as a non-critical side effect after creation

Non-responsibilities (handled elsewhere):
    - Audience resolution at read time (frontend filters by JWT context)
    - FCM initialisation and topic construction (NotificationService / FCMClient)
    - File upload (attachments are pre-uploaded R2 URLs on arrival)
"""

from __future__ import annotations

import asyncio

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import (
    DuplicateResourceError,
    ExternalServiceError,
    InvalidDataError,
    ResourceNotFoundError,
)
from app.core.logging import get_logger
from app.modules.communication.repositories.announcement_repository import (
    AnnouncementRepository,
)
from app.modules.communication.schemas.announcement import (
    AnnouncementCreate,
    AnnouncementPage,
    AnnouncementQuery,
    AnnouncementResponse,
)
from app.modules.communication.services.notification_service import (
    NotificationService,
    schedule_fire_and_forget,
)

logger = get_logger(__name__)

_NOTIFICATION_RETRY_DELAY_SEC = 0.25
_NOTIFICATION_MAX_ATTEMPTS = 3


class AnnouncementService:

    def __init__(
        self,
        session: AsyncSession,
        notification_service: NotificationService | None = None,
    ) -> None:
        self.session = session
        self.repo = AnnouncementRepository(session)
        self.notification_service = notification_service

    async def _commit(self) -> None:
        try:
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            logger.exception(
                "Transaction failed",
                extra={"service": self.__class__.__name__},
            )
            raise

    # ------------------------------------------------------------------
    # Create
    # ------------------------------------------------------------------

    async def create_announcement(
        self,
        payload: AnnouncementCreate,
        school_id: int,
        created_by: str,
    ) -> AnnouncementResponse:
        """
        Create a new announcement in draft state.

        school_id and created_by are always sourced from the verified JWT —
        never from the request body.

        Approval state is initialised to 'draft' by the DB server_default.
        The caller does not control approval_status at creation time.

        After a successful commit, a push notification is dispatched as a
        true fire-and-forget side effect via NotificationService.  FCM
        failures are logged but never propagated — the HTTP response is
        returned immediately regardless.
        """
        logger.info(
            "Creating announcement",
            extra={
                "school_id": school_id,
                "created_by": created_by,
                "announcement_title": payload.title,
            },
        )

        if not payload.title.strip():
            logger.warning(
                "Announcement create rejected: blank title",
                extra={"school_id": school_id, "created_by": created_by},
            )
            raise InvalidDataError(message="title must not be blank.")

        data = payload.model_dump(exclude_none=True)
        data["school_id"] = school_id
        data["created_by"] = created_by

        try:
            instance = await self.repo.create_announcement(data)
        except IntegrityError:
            await self.session.rollback()
            logger.warning(
                "Announcement create failed: integrity constraint",
                extra={"school_id": school_id, "created_by": created_by},
            )
            raise DuplicateResourceError(
                resource_type="Announcement",
                conflicting_field="title",
            )

        await self._commit()

        logger.info(
            "Announcement created",
            extra={
                "school_id": school_id,
                "announcement_id": instance.id,
                "created_by": created_by,
            },
        )

        if not settings.ENABLE_NOTIFICATIONS:
            logger.info(
                "notification_skipped",
                extra={
                    "reason": "feature_disabled",
                    "channel": "announcement",
                    "school_id": school_id,
                    "announcement_id": instance.id,
                },
            )
        elif self.notification_service is None:
            logger.info(
                "notification_skipped",
                extra={
                    "reason": "notification_service_missing",
                    "channel": "announcement",
                    "school_id": school_id,
                    "announcement_id": instance.id,
                },
            )
        elif not instance or not instance.id:
            logger.warning(
                "notification_skipped",
                extra={
                    "reason": "invalid_payload",
                    "detail": "missing_announcement_instance_or_id",
                    "channel": "announcement",
                    "school_id": school_id,
                },
            )
        elif not (payload.title or "").strip():
            logger.warning(
                "notification_skipped",
                extra={
                    "reason": "invalid_payload",
                    "detail": "empty_title",
                    "channel": "announcement",
                    "school_id": school_id,
                    "announcement_id": instance.id,
                },
            )
        else:
            title = payload.title.strip()
            body = (payload.content or "").strip()
            if not body:
                logger.warning(
                    "notification_skipped",
                    extra={
                        "reason": "invalid_payload",
                        "detail": "empty_body_after_strip",
                        "channel": "announcement",
                        "school_id": school_id,
                        "announcement_id": instance.id,
                    },
                )
            else:
                schedule_fire_and_forget(
                    lambda: self._send_announcement_notification(
                        school_id=school_id,
                        title=title,
                        body=body,
                        announcement_id=str(instance.id),
                    ),
                    context={
                        "channel": "announcement",
                        "school_id": school_id,
                        "announcement_id": str(instance.id),
                    },
                )

        return AnnouncementResponse.model_validate(instance)

    async def _send_announcement_notification(
        self,
        school_id: int,
        title: str,
        body: str,
        announcement_id: str,
    ) -> None:
        if self.notification_service is None:
            logger.info(
                "notification_skipped",
                extra={
                    "reason": "notification_service_missing",
                    "channel": "announcement",
                    "school_id": school_id,
                    "announcement_id": announcement_id,
                },
            )
            return

        for attempt in range(_NOTIFICATION_MAX_ATTEMPTS):
            try:
                await self.notification_service.send_announcement_notification(
                    school_id=school_id,
                    title=title,
                    body=body,
                    announcement_id=announcement_id,
                )
                return
            except ExternalServiceError:
                if attempt < _NOTIFICATION_MAX_ATTEMPTS - 1:
                    await asyncio.sleep(_NOTIFICATION_RETRY_DELAY_SEC)
                    continue
                logger.exception(
                    "Announcement notification failed after retries",
                    extra={
                        "announcement_id": announcement_id,
                        "school_id": school_id,
                        "attempts": _NOTIFICATION_MAX_ATTEMPTS,
                    },
                )
                return

    # ------------------------------------------------------------------
    # Read — single
    # ------------------------------------------------------------------

    async def get_announcement(
        self,
        announcement_id: int,
        school_id: int,
    ) -> AnnouncementResponse:
        """
        Fetch a single announcement (read-only: no view counter, no commit).

        To record a view, call ``record_announcement_view`` in the same request
        or schedule it without blocking the read response (e.g. asyncio task
        with a valid session scope).
        """
        logger.info(
            "Fetching announcement",
            extra={"school_id": school_id, "announcement_id": announcement_id},
        )

        instance = await self.repo.get_announcement_by_id(
            announcement_id,
            school_id,
            load_reactions=True,
        )

        if instance is None:
            logger.warning(
                "Announcement not found",
                extra={"school_id": school_id, "announcement_id": announcement_id},
            )
            raise ResourceNotFoundError(
                resource_type="Announcement",
                resource_id=str(announcement_id),
            )

        return AnnouncementResponse.model_validate(instance)

    async def record_announcement_view(
        self,
        announcement_id: int,
        school_id: int,
    ) -> None:
        """
        Atomically increment the announcement view counter for this school.

        Separate from ``get_announcement`` so read paths stay free of writes.
        """
        existing = await self.repo.get_announcement_by_id(
            announcement_id,
            school_id,
        )
        if existing is None:
            logger.warning(
                "Announcement not found for view recording",
                extra={"school_id": school_id, "announcement_id": announcement_id},
            )
            raise ResourceNotFoundError(
                resource_type="Announcement",
                resource_id=str(announcement_id),
            )

        await self.repo.increment_view_count(announcement_id, school_id)
        await self._commit()

    # ------------------------------------------------------------------
    # Read — list
    # ------------------------------------------------------------------

    async def list_announcements(
        self,
        filters: AnnouncementQuery,
        school_id: int,
    ) -> AnnouncementPage:
        """
        Return a paginated, filtered list of announcements for a school.

        Filtering and pagination parameters are carried by AnnouncementQuery.
        Reactions are not loaded on list views — only on detail view.
        """
        logger.info(
            "Listing announcements",
            extra={
                "school_id": school_id,
                "filters": filters.model_dump(exclude_none=True),
            },
        )

        instances = await self.repo.list_announcements(filters, school_id)
        items = [AnnouncementResponse.model_validate(a) for a in instances]
        total = filters.offset + len(instances)

        logger.info(
            "Announcements listed",
            extra={
                "school_id": school_id,
                "count": len(instances),
                "limit": filters.limit,
                "offset": filters.offset,
            },
        )

        return AnnouncementPage(
            total=total,
            limit=filters.limit,
            offset=filters.offset,
            items=items,
        )

    # ------------------------------------------------------------------
    # Update
    # ------------------------------------------------------------------

    async def update_announcement(
        self,
        announcement_id: int,
        school_id: int,
        updates: dict,
    ) -> AnnouncementResponse:
        """
        Partial update of an announcement.

        Only fields present in updates are written. updates must be built
        by the caller via model_dump(exclude_none=True) before passing here.

        approval_status transitions are NOT handled by this method —
        they are driven by dedicated action methods (submit, approve, etc.).
        """
        updates.pop("school_id", None)
        updates.pop("id", None)

        existing = await self.repo.get_announcement_by_id(
            announcement_id,
            school_id,
        )

        if existing is None:
            logger.warning(
                "Announcement not found for update",
                extra={"school_id": school_id, "announcement_id": announcement_id},
            )
            raise ResourceNotFoundError(
                resource_type="Announcement",
                resource_id=str(announcement_id),
            )

        if not updates:
            logger.info(
                "No announcement fields to update — returning current state",
                extra={"school_id": school_id, "announcement_id": announcement_id},
            )
            return AnnouncementResponse.model_validate(existing)

        if "title" in updates and not updates["title"].strip():
            logger.warning(
                "Announcement update rejected: blank title",
                extra={"school_id": school_id, "announcement_id": announcement_id},
            )
            raise InvalidDataError(message="title must not be blank.")

        if "content" in updates and isinstance(updates["content"], str) and not updates["content"].strip():
            logger.warning(
                "Announcement update rejected: blank content",
                extra={"school_id": school_id, "announcement_id": announcement_id},
            )
            raise InvalidDataError(message="content must not be blank.")

        logger.info(
            "Updating announcement",
            extra={
                "school_id": school_id,
                "announcement_id": announcement_id,
                "fields": list(updates.keys()),
            },
        )

        instance = await self.repo.update_announcement(
            announcement_id,
            school_id,
            updates,
        )
        await self._commit()

        logger.info(
            "Announcement updated",
            extra={"school_id": school_id, "announcement_id": announcement_id},
        )

        return AnnouncementResponse.model_validate(instance)

    # ------------------------------------------------------------------
    # Delete (soft)
    # ------------------------------------------------------------------

    async def delete_announcement(
        self,
        announcement_id: int,
        school_id: int,
    ) -> None:
        """
        Soft-delete an announcement by setting is_active = False.

        The record is retained in the DB for audit purposes.
        Hard deletes are not supported via the API.
        """
        logger.info(
            "Soft-deleting announcement",
            extra={"school_id": school_id, "announcement_id": announcement_id},
        )

        existing = await self.repo.get_announcement_by_id(
            announcement_id,
            school_id,
        )

        if existing is None:
            logger.warning(
                "Announcement not found for delete",
                extra={"school_id": school_id, "announcement_id": announcement_id},
            )
            raise ResourceNotFoundError(
                resource_type="Announcement",
                resource_id=str(announcement_id),
            )

        await self.repo.update_announcement(
            announcement_id,
            school_id,
            {"is_active": False},
        )
        await self._commit()

        logger.info(
            "Announcement soft-deleted",
            extra={"school_id": school_id, "announcement_id": announcement_id},
        )
