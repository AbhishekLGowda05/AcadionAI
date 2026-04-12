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
from uuid import UUID

from sqlalchemy import select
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
from app.modules.academic.models.classes import Class
from app.modules.academic.models.subjects import Subject
from app.modules.core.models.academic_year import AcademicYear
from app.modules.core.models.profile import Profile

logger = get_logger(__name__)

_NOTIFICATION_RETRY_DELAY_SEC = 0.25
_NOTIFICATION_MAX_ATTEMPTS = 3


def _pg_integrity_violation_type(exc: IntegrityError) -> str | None:
    """Return ``'unique'``, ``'foreign_key'``, or None (asyncpg/psycopg2)."""
    orig = getattr(exc, "orig", None)
    if orig is None:
        return None
    code = getattr(orig, "sqlstate", None) or getattr(orig, "pgcode", None)
    if code == "23505":
        return "unique"
    if code == "23503":
        return "foreign_key"
    name = type(orig).__name__
    if "UniqueViolation" in name:
        return "unique"
    if "ForeignKeyViolation" in name:
        return "foreign_key"
    return None


async def _validate_creator_in_school(
    session: AsyncSession,
    school_id: int,
    created_by: UUID,
) -> None:
    row = await session.execute(
        select(Profile.user_id).where(
            Profile.user_id == created_by,
            Profile.school_id == school_id,
        ).limit(1)
    )
    if row.scalar_one_or_none() is None:
        raise InvalidDataError(
            message="No profile for this user in this school.",
            field_errors={"created_by": "User profile not found for this school."},
        )


async def _validate_scope_reference_ids(
    session: AsyncSession,
    school_id: int,
    *,
    academic_year_id: int | None,
    class_id: int | None,
    subject_id: int | None,
) -> None:
    """Validate optional FKs only when non-None; all must belong to ``school_id``."""
    if academic_year_id is not None:
        r = await session.execute(
            select(AcademicYear.id).where(
                AcademicYear.id == academic_year_id,
                AcademicYear.school_id == school_id,
            ).limit(1)
        )
        if r.scalar_one_or_none() is None:
            raise InvalidDataError(
                message=(
                    f"academic_year_id {academic_year_id} not found for this school."
                ),
                field_errors={
                    "academic_year_id": "Omit this field or use an academic year id that belongs to your school.",
                },
            )
    if class_id is not None:
        r = await session.execute(
            select(Class.class_id).where(
                Class.class_id == class_id,
                Class.school_id == school_id,
            ).limit(1)
        )
        if r.scalar_one_or_none() is None:
            raise InvalidDataError(
                message=f"class_id {class_id} not found for this school.",
                field_errors={
                    "class_id": "Omit this field or use a class id that belongs to your school.",
                },
            )
    if subject_id is not None:
        r = await session.execute(
            select(Subject.subject_id).where(
                Subject.subject_id == subject_id,
                Subject.school_id == school_id,
            ).limit(1)
        )
        if r.scalar_one_or_none() is None:
            raise InvalidDataError(
                message=f"subject_id {subject_id} not found for this school.",
                field_errors={
                    "subject_id": "Omit this field or use a subject id that belongs to your school.",
                },
            )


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

        sid = int(school_id)
        cid = UUID(created_by) if isinstance(created_by, str) else created_by

        await _validate_creator_in_school(self.session, sid, cid)
        await _validate_scope_reference_ids(
            self.session,
            sid,
            academic_year_id=payload.academic_year_id,
            class_id=payload.class_id,
            subject_id=payload.subject_id,
        )

        data = payload.model_dump(exclude_none=True)
        data["school_id"] = sid
        data["created_by"] = cid

        try:
            instance = await self.repo.create_announcement(data)
        except IntegrityError as exc:
            await self.session.rollback()
            vtype = _pg_integrity_violation_type(exc)
            logger.warning(
                "Announcement create failed: integrity constraint",
                extra={
                    "school_id": school_id,
                    "created_by": created_by,
                    "violation_type": vtype,
                    "detail": str(getattr(exc, "orig", None) or exc),
                },
            )
            if vtype == "unique":
                raise DuplicateResourceError(
                    resource_type="Announcement",
                    conflicting_field="title",
                ) from exc
            if vtype == "foreign_key":
                raise InvalidDataError(
                    message=(
                        "Database rejected a foreign key. If optional ids were omitted, "
                        "contact support; otherwise verify references belong to this school."
                    ),
                    details={"original_error": str(getattr(exc, "orig", None) or exc)},
                ) from exc
            raise InvalidDataError(
                message="Could not create announcement due to a database constraint.",
                details={"original_error": str(getattr(exc, "orig", None) or exc)},
            ) from exc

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
        increment_view: bool = True,
    ) -> AnnouncementResponse:
        """
        Fetch a single announcement. Increments view_count by default.

        Pass increment_view=False to suppress the counter (admin reads).
        """
        sid = int(school_id)
        logger.info(
            "Fetching announcement",
            extra={"school_id": sid, "announcement_id": announcement_id},
        )

        instance = await self.repo.get_announcement_by_id(
            announcement_id,
            sid,
            load_reactions=True,
        )

        if instance is None:
            logger.warning(
                "Announcement not found",
                extra={"school_id": sid, "announcement_id": announcement_id},
            )
            raise ResourceNotFoundError(
                resource_type="Announcement",
                resource_id=str(announcement_id),
            )

        if increment_view:
            await self.repo.increment_view_count(announcement_id, sid)
            await self._commit()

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
        sid = int(school_id)
        existing = await self.repo.get_announcement_by_id(
            announcement_id,
            sid,
        )
        if existing is None:
            logger.warning(
                "Announcement not found for view recording",
                extra={"school_id": sid, "announcement_id": announcement_id},
            )
            raise ResourceNotFoundError(
                resource_type="Announcement",
                resource_id=str(announcement_id),
            )

        await self.repo.increment_view_count(announcement_id, sid)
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

        sid = int(school_id)
        instances = await self.repo.list_announcements(filters, sid)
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

        sid = int(school_id)
        existing = await self.repo.get_announcement_by_id(
            announcement_id,
            sid,
        )

        if existing is None:
            logger.warning(
                "Announcement not found for update",
                extra={"school_id": sid, "announcement_id": announcement_id},
            )
            raise ResourceNotFoundError(
                resource_type="Announcement",
                resource_id=str(announcement_id),
            )

        if not updates:
            logger.info(
                "No announcement fields to update — returning current state",
                extra={"school_id": sid, "announcement_id": announcement_id},
            )
            return AnnouncementResponse.model_validate(existing)

        if "title" in updates and not updates["title"].strip():
            logger.warning(
                "Announcement update rejected: blank title",
                extra={"school_id": sid, "announcement_id": announcement_id},
            )
            raise InvalidDataError(message="title must not be blank.")

        if "content" in updates and isinstance(updates["content"], str) and not updates["content"].strip():
            logger.warning(
                "Announcement update rejected: blank content",
                extra={"school_id": sid, "announcement_id": announcement_id},
            )
            raise InvalidDataError(message="content must not be blank.")

        if any(k in updates for k in ("academic_year_id", "class_id", "subject_id")):
            new_ay = updates.get("academic_year_id", existing.academic_year_id)
            new_c = updates.get("class_id", existing.class_id)
            new_s = updates.get("subject_id", existing.subject_id)
            await _validate_scope_reference_ids(
                self.session,
                sid,
                academic_year_id=new_ay,
                class_id=new_c,
                subject_id=new_s,
            )

        logger.info(
            "Updating announcement",
            extra={
                "school_id": sid,
                "announcement_id": announcement_id,
                "fields": list(updates.keys()),
            },
        )

        instance = await self.repo.update_announcement(
            announcement_id,
            sid,
            updates,
        )
        await self._commit()

        logger.info(
            "Announcement updated",
            extra={"school_id": sid, "announcement_id": announcement_id},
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
        sid = int(school_id)
        logger.info(
            "Soft-deleting announcement",
            extra={"school_id": sid, "announcement_id": announcement_id},
        )

        existing = await self.repo.get_announcement_by_id(
            announcement_id,
            sid,
        )

        if existing is None:
            logger.warning(
                "Announcement not found for delete",
                extra={"school_id": sid, "announcement_id": announcement_id},
            )
            raise ResourceNotFoundError(
                resource_type="Announcement",
                resource_id=str(announcement_id),
            )

        await self.repo.update_announcement(
            announcement_id,
            sid,
            {"is_active": False},
        )
        await self._commit()

        logger.info(
            "Announcement soft-deleted",
            extra={"school_id": sid, "announcement_id": announcement_id},
        )